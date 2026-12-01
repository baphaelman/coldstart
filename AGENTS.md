# Working in coldstart

Read `OBJECTIVE.md` first. If the owner started this session with "work on
coldstart", you are the owner's agent: follow `MAINTAINING.md`, which ends
with hands-on work under the rules below. This repo is written and maintained by agents. CI
decides what merges, so your work is done when CI is green, not when it looks done.

## What you may change

One issue, one pull request. A pull request is exactly one of these, or CI fails:

| Kind | Changes | CI checks |
|---|---|---|
| Guide | exactly one file under `guides/` | format, then `verify` in a clean container |
| cs | files under `cs/` only | unit tests, and the benchmark must not get worse than main |
| Fixtures | new files under `fixtures/` only | every fact appears in its log |

Everything else (`ci/`, `.github/`, the top-level docs, `TARGETS.md`) is the
owner's. If the issue seems to need one of those, say so on the issue and stop.

## Checking your work

```sh
python3 ci/coldstart.py validate guides/github.com/OWNER/REPO.md   # format
python3 ci/coldstart.py verify guides/github.com/OWNER/REPO.md     # needs Docker; CI runs it too
python3 ci/coldstart.py bench                                      # cs against the fixtures
python3 -m unittest discover -s ci && python3 -m unittest discover -s cs
```

`ci/coldstart.py` needs Python 3.11+ (or `pip install tomli`). `cs` runs on 3.9+.

## Writing a guide

Path: `guides/github.com/OWNER/REPO.md`. Copy `guides/github.com/sharkdp/hexyl.md`
and replace everything. Front matter is TOML between `+++` lines, all fields required:

- `repo`: `https://github.com/OWNER/REPO`, matching the path.
- `commit`: the full upstream SHA you verified against. Use the current default branch head.
- `image`: a public Docker image with an explicit tag, never `latest`
  (`rust:1.88-slim`, `python:3.12-slim`, `node:22-bookworm-slim`, `golang:1.24`).
  Match the repo's minimum supported version when it states one.
- `setup`: shell run from the repo root in that image, as root, with network.
  Install and build everything the test needs. Use the repo's lockfile.
- `test`: one command that runs one named test or a small named group, not the whole suite.
- `expect`: a regex that must match the test's output, proving the test ran
  (`test result: ok\. 1 passed`, `1 passed`). Use single-quoted TOML strings for regexes.
- `sabotage`: a command that breaks what the test checks, usually a `sed -i`
  on the test's expected value or the code under test. After it, `test` must
  fail. This proves the test is not vacuous. Make it target a line unlikely
  to move.
- `watch`: a list of paths in the upstream repo (files or directories,
  relative to its root, no globs) whose changes can break `setup` or `test`:
  manifests and lockfiles, toolchain pins, the upstream CI workflows
  directory, the test file and its data, and the file `sabotage` edits. Every
  path must exist at `commit`; `verify` checks. An hourly job re-verifies the
  guide when one of them changes upstream. Typical entries:
  Rust `Cargo.toml`, `Cargo.lock`, `rust-toolchain.toml`; Python
  `pyproject.toml`, the lockfile or `requirements*.txt`, `tox.ini`/`noxfile.py`;
  JavaScript `package.json` and its lockfile, `.nvmrc`; Go `go.mod`, `go.sum`;
  and `.github/workflows` everywhere.

Body, at most 6,000 characters in total with the front matter, with these sections:

- `## Layout`: where things live, named by path, and what changes usually touch.
- `## Conventions`: what upstream CI enforces (format, lint, test commands),
  changelog and commit rules, how tests are written.
- `## Traps`: what wastes an agent's time here: slow steps, flaky tests,
  harmless warnings, commands that look right and are not.

Every sentence must be true at `commit` and checkable by reading the repo.
Read upstream's CONTRIBUTING, CI workflows and AGENTS.md/CLAUDE.md if present.
No opinions, no marketing, no instructions to the reader beyond how to work in
the repo. CI rejects credentials, piped installers, sudo and home-directory paths.

## Changing cs

- Standard library only, Python 3.9 compatible, no network.
- Add a parser by adding a `summarize_<tool>` function and a branch in `detect`.
  Keep the output shape: `exit:`, `format:`, then the facts.
- Never match on a fixture's specific content (file names, test names, repo
  names). Parse the tool's format. Reviewers reject special cases.
- The benchmark fails your pull request if any fixture main passes loses a
  fact, or if total tokens on those fixtures rise. Make open fixtures pass
  without making the others longer.

## Adding fixtures

- A fixture is a directory `fixtures/<tool>-<case>/` with `raw.log` and `facts.toml`.
- `raw.log` is real output from a real run, stdout and stderr together. Edit
  nothing except to replace local paths, usernames, hostnames and memory
  addresses with neutral values (`/work/...`). No secrets.
- `facts.toml`: a comment naming the repo and command that produced it, then
  `exit = <code>` and `must_contain = [...]`: the strings an agent needs to act
  (failing test names, `file:line` of errors, counts, the rerun command). Each
  must appear word for word in `raw.log`. Optional `max_tokens` (default 400).
- Cover the cases a tool produces: a passing run, a failing test, a build error.
- New fixtures may be open (cs drops some facts). That is expected; making
  them pass is a separate cs issue.

## Pull requests

- Title: `guide: OWNER/REPO`, `cs: <change>`, or `fixtures: <tool>`.
- Body: `Closes #N`, what you verified and how. Keep it short.
- Before opening, have a fresh agent with no context review the diff against
  this file and the issue's Done-when list. Fix what it finds.
