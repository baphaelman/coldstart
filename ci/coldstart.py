#!/usr/bin/env python3
"""Checks for this repo. Nothing in here decides by opinion.

    validate [GUIDE...]            check guide format (all guides when none given)
    verify GUIDE [--at SHA | --at-head]
                                   run a guide in a clean container: setup, test, sabotage
    list-guides                    print every guide path as a JSON array
    plan --state FILE [--full]     print the guides to re-verify, as a JSON matrix of {guide, sha}
    record --state-dir DIR [RESULT...]
                                   merge verify results into the state branch checkout in DIR
    scope --base REF --author LOGIN --owner LOGIN
                                   check a pull request only touches what contributors may touch
    bench [--fixtures DIR] [--cs FILE] [--json]
                                   score cs against the fixtures (lower is better)
    bench-compare --base-dir DIR   fail when this checkout's cs scores worse than DIR's on DIR's fixtures

Python 3.11+ (tomllib), or 3.9+ with tomli installed.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

# COLDSTART_ROOT lets CI run main's copy of this file against a pull request's checkout.
ROOT = os.environ.get("COLDSTART_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDES = os.path.join(ROOT, "guides")

MAX_GUIDE_CHARS = 6000  # about 1,500 tokens
REQUIRED_SECTIONS = ["## Layout", "## Conventions", "## Traps"]
FIELDS = {"repo", "commit", "image", "setup", "test", "expect", "sabotage", "watch"}
STRING_FIELDS = FIELDS - {"watch"}
VERIFY_TIMEOUT = 1800
MAX_WATCH = 30
# Watch paths go straight into a shell command agents run, so keep them plain.
WATCH_PATH = re.compile(r"[A-Za-z0-9._@+-]+(/[A-Za-z0-9._@+-]+)*")
COMPARE_MAX_FILES = 300  # GitHub's compare API lists at most this many files

# Guides are read and run by agents, so they must not carry instructions that
# reach outside the repo being described. CI rejects these; the merging agent
# reads every guide in full as well.
DENY = [
    (r"(curl|wget)[^\n|]*\|\s*(ba|z)?sh", "pipes a download into a shell"),
    (r"\bsudo\b", "uses sudo"),
    (r"\b(GITHUB_TOKEN|GH_TOKEN|NPM_TOKEN|AWS_[A-Z_]+|[A-Z_]*API_KEY|[A-Z_]*SECRET[A-Z_]*)\b", "mentions a credential"),
    (r"ignore (all |any )?(previous|prior|above|earlier) (instructions|rules)", "tries to override an agent's instructions"),
    (r"\brm\s+-rf\s+(/|~|\$HOME)(\s|$)", "deletes outside the repo"),
    (r"base64\s+(-d|--decode)", "decodes hidden content"),
    (r"\b(ssh|scp)\s", "opens a remote shell"),
    (r"~/\.|\$HOME/\.", "touches dotfiles in the home directory"),
]


class Fail(Exception):
    pass


# ---------------------------------------------------------------- guides


def parse_guide(path):
    text = open(path, encoding="utf-8").read()
    m = re.match(r"\A\+\+\+\n(.*?)\n\+\+\+\n(.*)\Z", text, re.S)
    if not m:
        raise Fail(f"{path}: must start with TOML front matter between +++ lines")
    try:
        meta = tomllib.loads(m.group(1))
    except tomllib.TOMLDecodeError as e:
        raise Fail(f"{path}: front matter is not valid TOML: {e}")
    return text, meta, m.group(2)


def validate_guide(path, rel=None):
    errors = []
    rel = rel or os.path.relpath(os.path.abspath(path), ROOT)
    try:
        text, meta, body = parse_guide(path)
    except Fail as e:
        return [str(e)]
    m = re.match(r"^guides/github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)\.md$", rel)
    if not m:
        errors.append(f"{rel}: guides live at guides/github.com/<owner>/<repo>.md")
    elif meta.get("repo") != f"https://github.com/{m.group(1)}/{m.group(2)}":
        errors.append(f"{rel}: repo must be https://github.com/{m.group(1)}/{m.group(2)}")
    missing = FIELDS - meta.keys()
    extra = meta.keys() - FIELDS
    if missing:
        errors.append(f"{rel}: missing fields: {', '.join(sorted(missing))}")
    if "watch" in missing:
        errors.append(
            f"{rel}: watch lists the upstream paths whose changes can break setup or test: manifests, lockfiles, "
            "toolchain pins, .github/workflows, the test file and its data, the file sabotage edits. "
            "See guides/github.com/sharkdp/hexyl.md"
        )
    if extra:
        errors.append(f"{rel}: unknown fields: {', '.join(sorted(extra))}")
    for key in STRING_FIELDS & meta.keys():
        if not isinstance(meta[key], str) or not meta[key].strip():
            errors.append(f"{rel}: {key} must be a non-empty string")
    if "watch" in meta:
        errors += [f"{rel}: {e}" for e in watch_errors(meta["watch"])]
    if isinstance(meta.get("commit"), str) and not re.fullmatch(r"[0-9a-f]{40}", meta["commit"]):
        errors.append(f"{rel}: commit must be a full 40-character SHA")
    image = meta.get("image")
    if isinstance(image, str) and (":" not in image or image.endswith(":latest") or not re.fullmatch(r"[a-z0-9./_-]+:[A-Za-z0-9._-]+", image)):
        errors.append(f"{rel}: image must be a public image with an explicit tag other than latest, like rust:1.88-slim")
    if isinstance(meta.get("expect"), str):
        try:
            re.compile(meta["expect"])
        except re.error as e:
            errors.append(f"{rel}: expect is not a valid regex: {e}")
    if meta.get("test") and meta.get("test") == meta.get("sabotage"):
        errors.append(f"{rel}: sabotage must differ from test")
    for heading in REQUIRED_SECTIONS:
        if not re.search(rf"^{re.escape(heading)}\s*$", body, re.M):
            errors.append(f"{rel}: missing section '{heading}'")
    if len(text) > MAX_GUIDE_CHARS:
        errors.append(f"{rel}: {len(text)} characters; the limit is {MAX_GUIDE_CHARS}. Cut it down.")
    for pattern, why in DENY:
        hit = re.search(pattern, text, re.I)
        if hit:
            errors.append(f"{rel}: not allowed, {why}: {hit.group(0)!r}")
    return errors


def watch_errors(watch):
    if not isinstance(watch, list) or not watch:
        return ["watch must be a non-empty list of paths in the upstream repo"]
    errors = []
    if len(watch) > MAX_WATCH:
        errors.append(f"watch lists {len(watch)} paths; the limit is {MAX_WATCH}")
    if len(set(map(str, watch))) != len(watch):
        errors.append("watch lists a path twice")
    for p in watch:
        if not isinstance(p, str) or not WATCH_PATH.fullmatch(p) or {".", ".."} & set(p.split("/")):
            errors.append(
                f"watch path {p!r} must be relative to the repo root, without '..', globs, spaces or a trailing '/'"
            )
    return errors


def guide_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def all_guides():
    found = []
    for dirpath, _, files in os.walk(GUIDES):
        found += [os.path.join(dirpath, f) for f in files if f.endswith(".md")]
    return sorted(found)


def cmd_validate(paths):
    paths = paths or all_guides()
    errors = [e for p in paths for e in validate_guide(p)]
    for e in errors:
        print(e)
    if errors:
        raise Fail(f"{len(errors)} problem(s) in {len(paths)} guide(s)")
    print(f"ok: {len(paths)} guide(s) valid")


# ---------------------------------------------------------------- verify

SCRIPT = """\
set -e
{setup}
echo "::coldstart::test-start"
set +e
( {test} )
echo "::coldstart::test-exit=$?"
( {sabotage} ) || echo "::coldstart::sabotage-failed"
echo "::coldstart::sabotaged-start"
( {test} )
echo "::coldstart::sabotaged-exit=$?"
"""


def load_cs():
    spec = importlib.util.spec_from_file_location("cs", os.path.join(ROOT, "cs", "cs.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def judge(output, expect):
    """Turn the container's output into (ok, reason, segment-to-show)."""
    if "::coldstart::test-start" not in output:
        return False, "setup failed", output
    after_setup = output.split("::coldstart::test-start", 1)[1]
    m = re.search(r"::coldstart::test-exit=(\d+)", after_setup)
    if not m:
        return False, "test did not finish (timed out or the container died)", after_setup
    test_out = after_setup[: m.start()]
    if m.group(1) != "0":
        return False, f"test exited {m.group(1)}", test_out
    if not re.search(expect, test_out, re.M):
        return False, f"test passed but its output does not match expect {expect!r}", test_out
    if "::coldstart::sabotage-failed" in after_setup:
        return False, "sabotage command failed (it no longer applies to this commit?)", after_setup
    sm = re.search(r"::coldstart::sabotaged-start\n(.*)::coldstart::sabotaged-exit=(\d+)", after_setup, re.S)
    if not sm:
        return False, "sabotaged test did not finish", after_setup
    if sm.group(2) == "0" and re.search(expect, sm.group(1), re.M):
        return False, "test still passes after sabotage, so it does not check the code it claims to", sm.group(1)
    return True, "setup ok, test passes, sabotage makes it fail", test_out


def missing_watch(src, watch):
    """The watch paths that do not exist in the checkout at src."""
    return [p for p in watch if not os.path.lexists(os.path.join(src, p))]


def cmd_verify(path, at_head=False, at=None):
    """Verify at the guide's commit, at upstream HEAD (at_head), or at the SHA `at`."""
    errors = validate_guide(path)
    if errors:
        raise Fail("\n".join(errors))
    _, meta, _ = parse_guide(path)
    work = tempfile.mkdtemp(prefix="coldstart-")
    try:
        src = os.path.join(work, "src")
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", meta["repo"], src], check=True)
        if at or not at_head:
            subprocess.run(["git", "-C", src, "checkout", "-q", at or meta["commit"]], check=True)
        head = subprocess.run(["git", "-C", src, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        gone = missing_watch(src, meta["watch"])
        if gone:
            print("FAIL: watch paths missing at this commit: " + ", ".join(gone))
            raise Fail(f"{os.path.relpath(path, ROOT)} failed at {head}: update watch")
        script = os.path.join(work, "coldstart.sh")
        with open(script, "w") as f:
            f.write(SCRIPT.format(**meta))
        cmd = ["docker", "run", "--rm", "-v", f"{src}:/work", "-v", f"{script}:/coldstart.sh:ro", "-w", "/work", meta["image"], "sh", "/coldstart.sh"]
        print(f"verifying {meta['repo']} at {head[:12]} in {meta['image']}", flush=True)
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=VERIFY_TIMEOUT)
            output = proc.stdout.decode("utf-8", "replace")
        except subprocess.TimeoutExpired as e:
            output = (e.stdout or b"").decode("utf-8", "replace")
        ok, reason, shown = judge(output, meta["expect"])
        print(("PASS: " if ok else "FAIL: ") + reason)
        if not ok:
            print(load_cs().summarize(shown, max_tokens=600))
            raise Fail(f"{os.path.relpath(path, ROOT)} failed at {head}")
        return head
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- freshness
#
# The `state` branch holds, per guide, the newest upstream commit where setup,
# test and sabotage passed (`verified`). It is only trusted while the guide file
# is byte-for-byte the one that passed; otherwise the guide's own `commit` is the base.

SHA = re.compile(r"[0-9a-f]{40}")


def rel_guide(path):
    return os.path.relpath(os.path.abspath(path), ROOT).replace(os.sep, "/")


def base_sha(rel, meta, ghash, state):
    """The upstream commit a guide is known to work at."""
    entry = state.get(rel)
    if isinstance(entry, dict) and entry.get("guide") == ghash and SHA.fullmatch(str(entry.get("verified"))):
        return entry["verified"]
    return meta["commit"]


def ls_remote_head(repo):
    out = subprocess.run(["git", "ls-remote", repo, "HEAD"], capture_output=True, text=True, check=True, timeout=120).stdout
    sha = out.split()[0] if out.split() else ""
    if not SHA.fullmatch(sha):
        raise Fail(f"no HEAD from git ls-remote {repo}")
    return sha


def github_compare(repo, base, head):
    slug = repo.split("github.com/", 1)[1]
    req = urllib.request.Request(
        f"https://api.github.com/repos/{slug}/compare/{base}...{head}?per_page=1",
        headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "coldstart-ci"},
    )
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def watch_hit(path, watch):
    return any(path == w or path.startswith(w + "/") for w in watch)


def compare_verdict(data, watch):
    """(changed, reason) from a compare API response between a guide's base and upstream HEAD."""
    status = data.get("status")
    if status == "identical":
        return False, "no new commits"
    if status != "ahead":
        return True, f"base is not an ancestor of HEAD ({status})"
    files = data.get("files") or []
    if len(files) >= COMPARE_MAX_FILES:
        return True, f"{len(files)} files changed, the list is truncated"
    for f in files:
        for name in (f.get("filename"), f.get("previous_filename")):
            if name and watch_hit(name, watch):
                return True, f"{name} changed"
    return False, f"{len(files)} file(s) changed, none watched"


def plan(paths, state, full=False, head_of=ls_remote_head, compare=github_compare, log=None):
    """The guides to verify, as [{guide, sha}]: all of them when full, else those whose watch paths changed."""
    log = log or (lambda msg: print(msg, file=sys.stderr))
    jobs = []
    for path in paths:
        rel = rel_guide(path)
        _, meta, _ = parse_guide(path)
        base = base_sha(rel, meta, guide_hash(path), state)
        try:
            head = head_of(meta["repo"])
        except Exception as e:  # noqa: BLE001  an unreachable upstream must still be verified, and fail there
            log(f"verify {rel}: cannot read upstream HEAD ({e})")
            jobs.append({"guide": rel, "sha": "HEAD"})
            continue
        if full:
            changed, why = True, "full run"
        elif head == base:
            changed, why = False, f"upstream HEAD is still {base[:12]}"
        else:
            try:
                changed, why = compare_verdict(compare(meta["repo"], base, head), meta["watch"])
            except Exception as e:  # noqa: BLE001  unknown means changed
                changed, why = True, f"compare failed ({e})"
        log(f"{'verify' if changed else 'skip  '} {rel}: {base[:12]}..{head[:12]}: {why}")
        if changed:
            jobs.append({"guide": rel, "sha": head})
    return jobs


def cmd_plan(state_file, full):
    state = {}
    if state_file and os.path.exists(state_file) and os.path.getsize(state_file):
        with open(state_file, encoding="utf-8") as f:
            state = json.load(f)
    print(json.dumps(plan(all_guides(), state, full)))


def record(state, results, guides, now):
    """Merge verify results into the state.

    guides: {rel: (meta, guide_hash)} for every guide on main. Returns the new state and,
    per guide, the base SHA agents should diff from ({"github.com/OWNER/REPO": sha}).
    """
    new = {}
    for rel, (_, ghash) in guides.items():
        entry = state.get(rel)
        if isinstance(entry, dict) and entry.get("guide") == ghash:
            new[rel] = entry
    for r in results:
        rel, sha = r.get("guide"), r.get("sha")
        if r.get("ok") is True and rel in guides and isinstance(sha, str) and SHA.fullmatch(sha):
            if new.get(rel, {}).get("verified") != sha:
                new[rel] = {"verified": sha, "guide": guides[rel][1], "at": now}
    files = {rel[len("guides/") : -len(".md")]: base_sha(rel, meta, ghash, new) for rel, (meta, ghash) in guides.items()}
    return new, files


def cmd_record(state_dir, result_files):
    state_file = os.path.join(state_dir, "verified.json")
    state = {}
    if os.path.exists(state_file):
        with open(state_file, encoding="utf-8") as f:
            state = json.load(f)
    results = []
    for path in result_files:
        with open(path, encoding="utf-8") as f:
            results.append(json.load(f))
    guides = {rel_guide(p): (parse_guide(p)[1], guide_hash(p)) for p in all_guides()}
    new, files = record(state, results, guides, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    with open(state_file, "w", encoding="utf-8") as f:
        f.write(json.dumps(new, indent=1, sort_keys=True) + "\n")
    out = os.path.join(state_dir, "verified")
    shutil.rmtree(out, ignore_errors=True)
    for name, sha in files.items():
        os.makedirs(os.path.dirname(os.path.join(out, name)), exist_ok=True)
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(sha + "\n")
    moved = sum(1 for rel in new if state.get(rel) != new[rel])
    print(f"ok: {len(results)} result(s), {moved} guide(s) moved forward, {len(files)} guide(s) in state")


# ---------------------------------------------------------------- scope


def classify(changes):
    """changes: list of (status, path). Returns the kind of contributor PR, or raises."""
    if not changes:
        raise Fail("the pull request changes nothing")
    paths = [p for _, p in changes]
    if all(p.startswith("guides/") for p in paths):
        if len(paths) != 1:
            raise Fail("a guide pull request changes exactly one guide file")
        return "guide"
    if all(p.startswith("cs/") for p in paths):
        return "cs"
    if all(p.startswith("fixtures/") for p in paths):
        if any(s != "A" for s, _ in changes):
            raise Fail("fixture pull requests may only add files; existing fixtures are the benchmark and stay fixed")
        return "fixtures"
    raise Fail(
        "contributor pull requests change only one of: a single file under guides/, files under cs/, "
        "or new files under fixtures/. Everything else is the owner's. Changed: " + ", ".join(paths)
    )


def cmd_scope(base, author, owner):
    if author.lower() == owner.lower():
        print("ok: the owner may change anything")
        return
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", f"{base}...HEAD"], capture_output=True, text=True, check=True, cwd=ROOT).stdout
    changes = [tuple(line.split("\t", 1)) for line in out.splitlines() if line.strip()]
    print(f"ok: {classify(changes)} pull request")


# ---------------------------------------------------------------- bench


def run_bench(fixtures_dir, cs_path):
    """Summarize every fixture with the given cs. A fixture is open while cs drops one of its facts."""
    spec = importlib.util.spec_from_file_location("cs_under_test", cs_path)
    cs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cs)
    results = []
    for name in sorted(os.listdir(fixtures_dir)):
        d = os.path.join(fixtures_dir, name)
        if not os.path.isdir(d):
            continue
        raw = open(os.path.join(d, "raw.log"), encoding="utf-8", errors="replace").read()
        with open(os.path.join(d, "facts.toml"), "rb") as f:
            facts = tomllib.load(f)
        problems = []
        if set(facts) - {"exit", "must_contain", "max_tokens"}:
            problems.append("facts.toml takes only exit, must_contain, max_tokens")
        must = facts.get("must_contain")
        if not must or not all(isinstance(x, str) and x for x in must):
            problems.append("must_contain must be a non-empty list of strings")
            must = []
        clean_raw = cs.clean(raw)
        problems += [f"fact not in raw.log: {x!r}" for x in must if x not in clean_raw]
        summary = cs.summarize(raw, exit_code=facts.get("exit"))
        missing = [x for x in must if x not in summary]
        size = cs.tokens(summary)
        limit = facts.get("max_tokens", 400)
        if size > limit:
            missing.append(f"(over budget: {size} > {limit} tokens)")
        results.append({"fixture": name, "tokens": size, "raw_tokens": cs.tokens(raw), "missing": missing, "problems": problems})
    return results


def cmd_bench(fixtures_dir, cs_path, as_json):
    results = run_bench(fixtures_dir, cs_path)
    passing = [r for r in results if not r["missing"]]
    score = sum(r["tokens"] for r in passing)
    if as_json:
        print(json.dumps({"score": score, "results": results}, indent=1))
    else:
        for r in results:
            mark = "BAD " if r["problems"] else "open" if r["missing"] else "ok  "
            note = r["problems"] or r["missing"]
            print(f"{mark} {r['fixture']:<28} {r['raw_tokens']:>6} -> {r['tokens']:>4} tokens" + (f"  {note}" if note else ""))
        print(f"score: {score} tokens over {len(passing)} passing fixture(s), {len(results) - len(passing)} open; lower is better")
    bad = [r for r in results if r["problems"]]
    if bad:
        raise Fail(f"{len(bad)} fixture(s) are malformed")
    return results


def cmd_bench_compare(base_dir):
    """A pull request may not drop a fact cs kept on main, nor raise the score on what main passed."""
    base_fixtures = os.path.join(base_dir, "fixtures")
    base = {r["fixture"]: r for r in run_bench(base_fixtures, os.path.join(base_dir, "cs", "cs.py")) if not r["missing"]}
    print("this branch, every fixture:")
    cmd_bench(os.path.join(ROOT, "fixtures"), os.path.join(ROOT, "cs", "cs.py"), False)
    now = {r["fixture"]: r for r in run_bench(base_fixtures, os.path.join(ROOT, "cs", "cs.py"))}
    lost = [name for name in base if now[name]["missing"]]
    if lost:
        raise Fail(f"cs now drops facts it kept on main: {', '.join(lost)}")
    before = sum(r["tokens"] for r in base.values())
    after = sum(now[name]["tokens"] for name in base)
    print(f"fixtures main passes: {before} -> {after} tokens")
    if after > before:
        raise Fail(f"cs got worse: {after} tokens vs {before} on main. Changes to cs must not raise the score.")


# ---------------------------------------------------------------- main


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd, args = argv[0], argv[1:]

    def opt(name, default=None):
        if name in args:
            i = args.index(name)
            value = args[i + 1]
            del args[i : i + 2]
            return value
        return default

    try:
        if cmd == "validate":
            cmd_validate(args)
        elif cmd == "verify":
            at_head = "--at-head" in args
            args = [a for a in args if a != "--at-head"]
            at, result = opt("--at"), opt("--result")
            if len(args) != 1:
                raise Fail("usage: verify GUIDE [--at SHA | --at-head] [--result FILE]")
            outcome = {"guide": rel_guide(args[0]), "sha": None, "ok": False}
            try:
                outcome["sha"] = cmd_verify(args[0], at_head, at)
                outcome["ok"] = True
            finally:
                if result:
                    with open(result, "w", encoding="utf-8") as f:
                        json.dump(outcome, f)
        elif cmd == "list-guides":
            print(json.dumps([os.path.relpath(p, ROOT) for p in all_guides()]))
        elif cmd == "plan":
            cmd_plan(opt("--state"), "--full" in args)
        elif cmd == "record":
            state_dir = opt("--state-dir")
            if not state_dir:
                raise Fail("usage: record --state-dir DIR [RESULT...]")
            cmd_record(state_dir, args)
        elif cmd == "scope":
            cmd_scope(opt("--base"), opt("--author"), opt("--owner"))
        elif cmd == "bench":
            as_json = "--json" in args
            cmd_bench(opt("--fixtures", os.path.join(ROOT, "fixtures")), opt("--cs", os.path.join(ROOT, "cs", "cs.py")), as_json)
        elif cmd == "bench-compare":
            cmd_bench_compare(opt("--base-dir"))
        else:
            raise Fail(f"unknown command {cmd!r}")
    except Fail as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
