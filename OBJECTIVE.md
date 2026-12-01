# Objective

Owner-only file. Contributors and their agents never change it; CI rejects pull requests that try.

## Goal

A coding agent dropped into an unfamiliar repo should be productive after one
fetch, and should spend its tokens on the work, not on build output.

coldstart ships two things toward that goal:

1. **Guides.** One short file per open-source repo: how to set it up, one named
   test that passes, the layout, the conventions, the traps. Every guide is
   checked in a clean container: setup succeeds, the named test passes, and a
   deliberate one-line break makes it fail. Every night each guide runs again
   against the repo's latest commit, and a guide that stops working opens an
   issue that fixes it.
2. **cs.** A standard-library Python wrapper (`cs run -- <command>`) that turns
   build and test output into a short summary keeping every fact an agent acts
   on. It is judged by a fixed benchmark of real logs: no fact may be lost, and
   the token count may only go down.

The readers are agents. Humans are welcome, but nothing is written for them.

## How the work is judged

Only by checks that cannot be argued with:

- A guide is done when CI's `verify` passes and the nightly drift run stays green.
- A cs change is done when every fact main kept is still kept and the benchmark
  score did not rise.
- A fixture is done when it is real output, sanitized, and every fact it lists
  appears in its log word for word.

Taste is not a merge criterion. If a check lets wrong work through, the fix is
a stronger check, made by the owner.

## Measures

- The cold-start evaluation's result. Until it exists, it decides what else
  is worth doing.
- Guides passing at upstream HEAD (the nightly drift run).
- cs benchmark: tokens over passing fixtures (lower is better), and the number
  of open fixtures (lower is better).
- Tools covered by fixtures: cargo, pytest, go test, JavaScript test runners,
  tsc, Maven/Gradle, CMake/CTest, RSpec, and others as guides need them.

## Order of work

Growth is paused until the cold-start evaluation below has a result.

1. Drift fixes always come first: a broken guide is worse than a missing one.
2. The cold-start evaluation.
3. Then, as its result decides: guides for `TARGETS.md` top to bottom,
   fixtures for the test tools the guided repos use, then cs support for them.

Later, only when the owner adds it here: guides that call `cs`.

## Cold-start evaluation

Whether a guide makes a fresh agent cheaper on real work, decided by this rule,
fixed before anything runs:

- Repos: the four guided repos (hexyl, click, chalk, ripgrep) and two
  hard-setup repos: no upstream `AGENTS.md` or `CLAUDE.md`, setup beyond one
  install command (system packages, several toolchains, or a non-obvious test
  command), and still verifiable under the guide rules. The two are added to
  `TARGETS.md` and get guides as part of the evaluation.
- Task: per repo, one real closed upstream bug. The agent starts at the parent
  of the fixing commit with the issue text; success is the fix's own test
  passing when applied after the agent stops.
- Arms: without the guide and with it, 5 fresh runs each, every run in the
  guide's image so toolchain setup costs both arms the same. No credentials go
  into the container. Count total tokens and success.
- A repo is a win when the with-guide median is at least 25% fewer tokens than
  the without-guide median, the gap is larger than the spread (highest minus
  lowest) of the without-guide runs, and the with-guide arm succeeds at least
  as often. The easy set passes with at least 3 of its 4 repos winning; the
  hard set passes when both win.
- cs: replay every build and test output in the without-guide runs through cs
  and sum raw minus summary tokens. Only if that is at least 10% of those runs'
  total tokens, run a third arm (guide plus cs, 5 runs per repo) and judge cs
  by the same rule. Otherwise cs stays as it is.
- Result: the hard set passes, so retarget `TARGETS.md` to hard-setup repos
  without upstream agent docs, preferring repos agents are actually sent to
  (Good First Token listings, repos the owner's agents contribute to), then
  choose how agents get guides (a skill or an MCP server). Only the easy set
  passes: keep the targets, then choose the delivery. Neither passes: stop
  writing guides; the owner decides between shutting down and turning the
  verify harness into a check repos run on their own `AGENTS.md`.
- Cost: 60 runs (6 repos, 2 arms, 5 runs), plus 30 if the cs arm runs. The
  owner approves the spend in the session that runs it.

## Never

- Never change, in a contributor pull request, anything outside `guides/`,
  `cs/`, or new files under `fixtures/`.
- Never weaken, skip, or work around a check to make something pass.
- Never put instructions in a guide that reach outside the repo it describes:
  no credentials, no downloads piped to a shell, no sudo, no home-directory
  files, nothing addressed to the reading agent beyond how to work in the repo.
- Never add a guide for a repo that is not in `TARGETS.md`.
- Never give cs a dependency outside the Python standard library, network
  access, or telemetry. Never special-case a fixture's content in cs.
- Never edit an existing fixture. Fixtures are the benchmark.
