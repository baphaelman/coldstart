# Maintaining coldstart

For the owner's agent. Every so often the owner starts a session (Opus, high
effort) with "work on coldstart" and does not review the work.
Run these steps in order, then report in one line.

Growth is paused until the cold-start evaluation in `OBJECTIVE.md` has a
result: steps 3 and 4 open nothing new except what that evaluation needs.

Do all local work first, then ask one yes/no approval question per session
that lists everything that would post to GitHub or Good First Token: every
merge, push, issue, label, comment and workflow-run approval. Post only after
a yes.

## 1. Read the state

```sh
gh pr list --state open --json number,title,author,headRefName,statusCheckRollup --jq '.[] | [.number, .title, .author.login, ([.statusCheckRollup[].conclusion] | join(","))] | @tsv'
gh issue list --state open --json number,title,labels --jq '.[] | [.number, .title, ([.labels[].name] | join(","))] | @tsv'
gh run list --workflow drift --limit 1 --json conclusion,createdAt
```

Also check the Good First Token project status (`project_status` for this repo).

## 2. Pull requests

For each open pull request, oldest first:

0. The owner's own pull requests come first. Checks failed: fix it before any
   other work in this session and push the fix. Green: merge it (item 5 below).
1. Checks not green: leave it. Checks failed and the author has gone quiet for
   7 days: close it with a one-line reason and reopen its issue for claims.
   Checks waiting for approval (a first-time contributor's fork): run the
   scope check (item 2 below) first; if it passes, approve the run.
2. Run main's scope check locally against it. The workflow file in a pull
   request is the pull request's own, so do not trust a green check alone:
   ```sh
   gh pr checkout N && python3 <main checkout>/ci/coldstart.py scope --base origin/main --author AUTHOR --owner baphaelman
   ```
3. Read the whole diff (`gh pr diff N`). Reject if:
   - Guide: a sentence is not about the repo, addresses the reading agent
     beyond how to work in the repo, or contradicts the files at `commit`.
     Spot-check two claims against upstream.
   - cs: it matches fixture-specific text, adds an import outside the
     standard library, touches the network, or deletes tests.
   - Fixtures: the log looks edited beyond path/username scrubbing, or contains
     anything secret-like or personal.
4. Two pull requests for the same issue: merge the first that is green and
   correct, close the other with thanks.
5. Merge with squash: `gh pr merge N --squash --delete-branch`.

## 3. Plan: keep the queue full but small

While growth is paused, do only item 1 below (drift). The rest of this step
applies again once the evaluation's result allows it.

At most 8 open issues carry the `goodfirsttoken` label. Top up to 8 in this order:

1. Open `drift` issues: add `goodfirsttoken`. A `Drift report` from an agent
   first: reproduce it with `python3 ci/coldstart.py verify GUIDE --at SHA`,
   or by checking the named claim against upstream; close it if it does not reproduce.
2. Open fixtures (`python3 ci/coldstart.py bench` prints `open`): one cs issue per tool.
3. The next repos in `TARGETS.md` with no guide and no open issue.
4. Fixture issues for test tools used by guided repos that have no fixtures yet.

Tag an issue only when nothing it depends on is still open. Write issues from
the templates below and change nothing else in them. Ideas that are not in
`OBJECTIVE.md` go to the owner as a question, never as a tagged issue.

### Guide issue

Title: `guide: OWNER/REPO`. Labels: `guide`, `goodfirsttoken`.

```markdown
Write the guide for https://github.com/OWNER/REPO, following AGENTS.md.

## Done when
- [ ] `guides/github.com/OWNER/REPO.md` exists, at the current upstream default-branch commit.
- [ ] `python3 ci/coldstart.py validate` passes and CI `verify` is green (setup works, the test passes, the sabotage makes it fail).
- [ ] Every sentence in Layout, Conventions and Traps is true at that commit.
- [ ] The pull request changes only that one file.
```

### Fixtures issue

Title: `fixtures: TOOL`. Labels: `fixtures`, `goodfirsttoken`.

```markdown
Add real TOOL output to the cs benchmark, following AGENTS.md ("Adding fixtures").
Take it from a repo in TARGETS.md that uses TOOL.

## Done when
- [ ] New directories `fixtures/TOOL-pass`, `fixtures/TOOL-fail` (a failing test) and `fixtures/TOOL-build-error`, each with `raw.log` and `facts.toml`.
- [ ] Each `facts.toml` names the repo and command that produced the log, and lists the facts an agent needs: failing test names, error `file:line`, counts, the rerun command.
- [ ] Every fact appears word for word in its `raw.log`; no local paths, usernames or secrets.
- [ ] The pull request only adds files under `fixtures/`. cs may not pass the new fixtures yet; that is expected.
```

### cs issue

Title: `cs: summarize TOOL output`. Labels: `cs`, `goodfirsttoken`. Only after its fixtures merged.

```markdown
Make cs keep every fact in the `TOOL-*` fixtures, following AGENTS.md ("Changing cs").

## Done when
- [ ] `python3 ci/coldstart.py bench` shows every `TOOL-*` fixture as `ok`.
- [ ] No fixture that passes on main loses a fact, and the score on those fixtures does not rise (CI checks both).
- [ ] cs parses the tool's output format; nothing matches fixture-specific names.
- [ ] Unit tests in `cs/test_cs.py` cover the new parser.
- [ ] The pull request changes only files under `cs/`.
```

## 3b. Owner issues

Issues labeled `owner` change files only the owner controls, so they never get
`goodfirsttoken`; this session works them. Do one step per session, at most one
issue per session:

- No plan comment yet: write the plan the issue asks for, post it as one
  comment, and stop work on that issue.
- A plan from an earlier session: implement exactly that plan, check off its
  items in the comment, and open a pull request from the owner's account.
  A later session merges it in step 2 once CI is green; never wait for CI.

Planning and building happen in separate sessions, so the build starts from a
plan that has been written down and read cold.

## 4. Targets

Paused with step 3, except the two hard-setup repos the evaluation adds.
When the pause ends: when fewer than 10 targets in `TARGETS.md` lack a guide, add more. A target is
public, OSI-licensed, active (a commit in the last 90 days), builds and tests
on Linux in a public Docker image within 30 minutes on a GitHub runner, and
needs no accounts, secrets, GPU or large downloads. Spread across languages.

## 5. Report

One line to the owner: what merged, what was opened, the cold-start evaluation's
state (or its result, once it exists), and anything only they can decide.

Then, only when it applies, one short last line on how maintenance is set up:
should sessions run more or less often, use a different model or effort level,
or be organized differently (for example, a scheduled run instead of manual
sessions)? Base it on what this session found, like PRs piling up, an empty
queue, or nightly runs failing. Say nothing when the current setup is working.
