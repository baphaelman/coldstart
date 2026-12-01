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

- Guides passing at upstream HEAD (the nightly drift run).
- cs benchmark: tokens over passing fixtures (lower is better), and the number
  of open fixtures (lower is better).
- Tools covered by fixtures: cargo, pytest, go test, JavaScript test runners,
  tsc, Maven/Gradle, CMake/CTest, RSpec, and others as guides need them.

## Order of work

1. Guides for `TARGETS.md`, top to bottom.
2. Fixtures for the test tools the guided repos use, then cs support for them.
3. Drift fixes always come first: a broken guide is worse than a missing one.

Later, only when the owner adds it here: a cold-start evaluation (fresh agents
timed and token-counted with and without a guide), a fetchable index or MCP
server for guides, and guides that call `cs`.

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
