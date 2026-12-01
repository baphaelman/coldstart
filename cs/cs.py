#!/usr/bin/env python3
"""cs: build and test output, shrunk for coding agents.

    cs run -- cargo test          run a command, print a short summary, keep the full log
    cs summarize build.log        summarize a saved log (or stdin)

The summary keeps what an agent acts on (exit code, pass/fail counts, failing
test names, error locations, the first failure) and drops the rest. The full
log path is printed so nothing is lost. Standard library only, Python 3.9+.
"""
import os
import re
import subprocess
import sys
import tempfile

DEFAULT_MAX_TOKENS = 400
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def tokens(text):
    """Rough token count (4 characters per token). The benchmark uses this too."""
    return (len(text) + 3) // 4


def clean(text):
    return ANSI.sub("", text).replace("\r\n", "\n")


# ---------------------------------------------------------------- cargo


def summarize_cargo(lines):
    out = []
    passed = failed = ignored = 0
    saw_result = False
    for line in lines:
        m = re.match(r"test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored", line)
        if m:
            saw_result = True
            passed += int(m.group(1))
            failed += int(m.group(2))
            ignored += int(m.group(3))
    if saw_result:
        status = "FAILED" if failed else "ok"
        out.append(f"tests: {status}, {passed} passed, {failed} failed, {ignored} ignored")

    failing = []
    in_list = False
    for line in lines:
        if line.strip() == "failures:":
            in_list = True
            continue
        if in_list:
            m = re.match(r"^    (\S+)$", line)
            if m:
                failing.append(m.group(1))
            elif line.strip():
                in_list = False
    failing = list(dict.fromkeys(failing))
    if failing:
        out.append("failed: " + ", ".join(failing[:20]) + (" ..." if len(failing) > 20 else ""))

    errors = []
    for i, line in enumerate(lines):
        m = re.match(r"^(error(\[E\d+\])?): (.*)", line)
        if m and not m.group(3).startswith(("test failed", "could not compile", "aborting")):
            loc = ""
            for nxt in lines[i + 1 : i + 3]:
                lm = re.match(r"^\s*--> (\S+)", nxt)
                if lm:
                    loc = lm.group(1) + " "
                    break
            errors.append(f"{loc}{m.group(1)}: {m.group(3)}")
    for line in lines:
        if line.startswith("error: could not compile"):
            errors.append(line)
    if errors:
        out.append("errors:")
        out.extend("  " + e for e in dict.fromkeys(errors))

    for i, line in enumerate(lines):
        if re.match(r"^---- \S+ stdout ----$", line):
            body = [l for l in lines[i + 1 : i + 40] if l.strip()]
            body = [l for l in body if not l.startswith("note: run with `RUST_BACKTRACE")]
            out.append("first failure:")
            out.extend("  " + l for l in body[:12])
            break

    m = [l for l in lines if l.startswith("error: test failed, to rerun pass")]
    if m:
        out.append(m[0])
    return out


# ---------------------------------------------------------------- pytest


def summarize_pytest(lines):
    out = []
    for line in reversed(lines):
        m = re.match(r"^=+ (.*\b(passed|failed|error|errors|skipped)\b.*) =+$", line)
        if m:
            out.append("tests: " + m.group(1))
            break
    failed = [l for l in lines if l.startswith(("FAILED ", "ERROR "))]
    if failed:
        out.append("failed:")
        out.extend("  " + l for l in failed[:20])
    locs = []
    for line in lines:
        m = re.match(r"^(\S+\.py):(\d+): (\w+(Error|Exception|Exit)?)$", line)
        if m:
            locs.append(line)
    if locs:
        out.append("raised at:")
        out.extend("  " + l for l in dict.fromkeys(locs))
    return out


# ---------------------------------------------------------------- fallback

INTERESTING = re.compile(r"(error|fail|panic|exception|traceback|fatal|undefined|cannot|not found)", re.I)


def summarize_generic(lines):
    hits = [l for l in lines if INTERESTING.search(l)]
    out = []
    if hits:
        out.append("matching lines:")
        out.extend("  " + l for l in list(dict.fromkeys(hits))[:15])
    out.append("last lines:")
    out.extend("  " + l for l in [l for l in lines if l.strip()][-10:])
    return out


def detect(text):
    if re.search(r"^test result: |^error\[E\d+\]|^\s+Compiling \S+ v", text, re.M):
        return "cargo"
    if re.search(r"^=+ (test session starts|short test summary info)", text, re.M):
        return "pytest"
    return "generic"


def summarize(text, exit_code=None, max_tokens=DEFAULT_MAX_TOKENS, log_path=None):
    text = clean(text)
    lines = text.split("\n")
    kind = detect(text)
    body = {"cargo": summarize_cargo, "pytest": summarize_pytest}.get(kind, summarize_generic)(lines)
    if not body:
        body = summarize_generic(lines)
    head = []
    if exit_code is not None:
        head.append(f"exit: {exit_code}")
    head.append(f"format: {kind}, {len(lines)} lines")
    tail = [f"full log: {log_path}"] if log_path else []
    result = head + body + tail
    while tokens("\n".join(result)) > max_tokens and body:
        body.pop()
        result = head + body + ["(summary cut to fit the token budget)"] + tail
    return "\n".join(result)


# ---------------------------------------------------------------- cli


def main(argv):
    max_tokens = DEFAULT_MAX_TOKENS
    if len(argv) >= 2 and argv[0] == "--max-tokens":
        max_tokens = int(argv[1])
        argv = argv[2:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if argv[0] == "summarize":
        text = open(argv[1], errors="replace").read() if len(argv) > 1 else sys.stdin.read()
        print(summarize(text, max_tokens=max_tokens))
        return 0
    if argv[0] == "run":
        cmd = argv[1:]
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            print("usage: cs run -- <command> [args...]", file=sys.stderr)
            return 2
        fd, log_path = tempfile.mkstemp(prefix="cs-", suffix=".log")
        with os.fdopen(fd, "w") as log:
            proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
        text = open(log_path, errors="replace").read()
        print(summarize(text, exit_code=proc.returncode, max_tokens=max_tokens, log_path=log_path))
        return proc.returncode
    print(f"cs: unknown command {argv[0]!r}; try cs --help", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
