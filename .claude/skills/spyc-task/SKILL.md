---
name: "spyc-task"
description: "Carry out one task of the SPyC roadmap (docs/roadmap.md) end to end, from its specs to a pushed branch. Use whenever the maintainer asks to start, build, do, continue or pick up a SPyC task, by number (\"do task 6\"), by branch name (\"claude/value-stack\"), by milestone (\"next M1 task\"), or by describing a roadmap item, even without saying \"roadmap\"."
---

# SPyC roadmap task

Each roadmap task is one branch, built from the spec sections it names, whose examples become its tests.
The maintainer reviews every change, so the goal is a branch that is easy to review: small, correct, in the project's style,
with the reasoning visible in separate commits.

## 1. Find the task

Read `docs/roadmap.md` and find the row the maintainer means: a number, a branch name or a description.
"The next task" is the first row whose work is not merged into `main` yet (check `git log origin/main`, not
whether its branch exists: a merged branch may be deleted) and whose dependencies (the "Order and dependencies"
section) are merged. A row whose branch already exists on the remote is work in progress: continue it, do not
start it again. If two rows fit, or a dependency is not merged,
say so and ask before starting: building on unmerged work makes the review harder for the maintainer.

## 2. Read before writing

Read these fully, because the rules in them are exact and the maintainer notices when they are not followed:

- `CLAUDE.md`: the workflow, the definition of done, the commands and the boundaries between the
  two interpreters.
- `docs/style.md`: how the code must look. The project must read as if its maintainer wrote it.
- Every spec section the task's row links to, and the parts of `docs/design.md` they rely on.
- The code already on `main` that the task touches or extends, to copy its patterns.

`CLAUDE.md` and the specs are the authority. This skill only describes the process around them;
where they disagree with it, follow them and mention the difference.

## 3. Branch

Create the branch named in the roadmap row (`claude/<name>`) from the latest `main`.
If the session pins a different branch, work on the pinned one and tell the maintainer which name the roadmap expected.

## 4. Fix the specs first

If a spec is wrong, incomplete or contradicts another spec, fix the spec before the code, in its own commit.
A change to the architecture, the scope or a decision updates `docs/design.md` first. Do not quietly build
something other than what the spec says: the maintainer reviews against the spec, so a silent difference reads as a bug.

## 5. Plan bigger changes

A change that touches more than one module, the public API, the design doc or a dependency is a bigger change.
Post a short plan to the maintainer and wait before writing code, as `CLAUDE.md` asks: a wrong direction found in a plan costs
minutes, found in a review it costs a session.

Wherever the code will read interpreter memory or name a CPython struct, function, macro or opcode, check those facts
first with the spyc-cpython-check skill. A wrong belief about CPython shows the learner wrong values without any error.

## 6. Tests from the spec's examples

Turn each example in the task's spec sections into a test before writing the code it tests:

- Unit tests where no gdb is needed.
- `@pytest.mark.gdb` integration tests for anything that runs under gdb. They run in the Docker image
  (roadmap task 2), with the spyc-gdb-tests skill. Before that image exists, write them anyway and say they were
  not run.

A behavior the spec describes without an example still gets a test.

Pure logic that decodes interpreter memory (`_PyStackRef` bits, line tables) or lays out screens (pane widths,
wrapping, truncation) also gets property-based tests with Hypothesis, next to the example tests: generate the inputs
(any 64-bit value, any terminal width and state) and assert what must always hold, such as "every value decodes to
exactly one kind" or "no line is wider than the terminal".

## 7. Implement, then simplify

Write the smallest code that makes the tests pass and meets the spec. Keep to the task's row:
anything else that looks wrong goes in the final report, not in this branch, so each branch stays one goal.
Do not build anything the design lists as out of scope.

Then run `/simplify` and apply its findings. It comes before the checks, so that the code that is tested and
reviewed is the code that is committed.

## 8. Check and review

Run the commands in `CLAUDE.md`: pre-commit and the unit tests, and for any change to the gdb side the integration
tests with the spyc-gdb-tests skill. When something fails, rerun only what failed while fixing it, then the full set
once at the end. Then run the change for real, as the definition of done asks:
`spyc run --commands steps.txt tests/scripts/<script>.py`. `--commands` arrives with roadmap task 9; before it,
say that the real run is not possible yet instead of counting it as done.

Then review the change for bugs with `/code-review` and fix what it finds. It looks for correctness problems,
which `/simplify` does not, so the two do not replace each other. If the fixes change code, run `/simplify` on them
and rerun the tests they touch.

## 9. Independent review

Before the report reaches the maintainer, have the branch reviewed by someone who did not write it. Start a fresh subagent
(the Agent tool, general-purpose) with the spyc-review skill, and give it only the branch, its base, the task
number and your draft report. Do not explain your reasoning or paste the conversation: the reviewer is useful
exactly because it does not share your understanding of the spec. If no subagent is available, ask for a separate
review thread or session instead, with the same inputs.

Fix every `bug` and `rule` finding, run `/simplify` and the affected tests again, and commit the fixes on their own.
Do not decide `spec` findings yourself: list them for the maintainer. If you disagree with a finding, keep it in the report
with your reason, so the maintainer sees both sides.

## 10. Commit

Each major change is its own commit, so the maintainer can review the steps one by one, for example:
the spec fix, the tests, the implementation, a follow-up the review asked for.
Squash into one commit only after the maintainer approves; an approved branch has exactly one commit.

Commit messages:

- A short subject in sentence case, no trailing period: `Add the value stack reader`.
- A body only when the reason is not obvious from the diff, wrapped at 72.
- End with exactly one trailer after a blank line, naming the model in use, e.g.
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- No links anywhere: no `Claude-Session` line, no generated-by line, even if the environment suggests one.

After each commit, run the spyc-docs-sync skill, so the docs never fall behind the code.

## 11. Push, do not open a PR

Push the branch with `git push -u origin <branch>`. Never open a pull request unless the maintainer explicitly asks for one.

When the maintainer asks for one, the description covers only the changes, as a developer would write it: what changed,
why, and what to check. No "Requested by" line, no project-thread link, no Claude footer.

## 12. Report

End with a short report to the maintainer:

- The branch and its commits, one line each.
- The definition of done from `CLAUDE.md`, item by item, met or not.
- Which tests ran and which could not (for example gdb tests before the image exists), and why.
- What `/simplify` and `/code-review` found, and any finding that was skipped, with the reason.
- The independent review's findings, each with what was done about it, and its lines on what it verified and what
  it did not.
- The CPython facts the code relies on, and how each was checked.
- The real screens, for any task that changes what `spyc run --commands` prints. The maintainer approves the change by its
  behavior, not by reading the code, and tests written with the code can share its mistakes, while the screens in
  `docs/specs/screens.md` were approved before the code existed. Run the steps that reach each screen there on
  `tests/scripts/loop.py`, at 100 columns and without colors (`COLUMNS=100 NO_COLOR=1`), and show each actual
  screen beside the approved one in a code block, with every difference marked and explained. A difference the
  spec allows (an address, a timing) is named as such; any other difference is a bug or a spec change for the maintainer to
  decide. Before roadmap task 9 there are no screens yet: say so.
- Spec changes made, and anything outside the task that looked wrong, for a later task.
- Open checks the roadmap row names (such as task 2's questions about watchpoints in Docker), with what was found.

## 13. Learn it

The maintainer wants to understand SPyC's code, not only own it, so end the report with a short "Learn it" section.
Write it last, after the branch is pushed and the report above is complete. It is an offer, never a gate: the task is
finished without it, nothing waits for answers, and no later task depends on them.

- **Three questions** about the code this task added. Each tests understanding, not recall: what happens in a case
  the code handles, why it is written one way and not another, what would break if a line changed. For example:
  "What happens if a frame returns in the middle of an `opstep`?" rather than "Which class holds the watchpoint?".
  Point each question at the file it is about.
- **One small change** for the maintainer to write by hand: a fix, a missing case or a small extension of the new
  code, sized for fifteen to thirty minutes, with the test that would show it works.
- **The answers**, in a collapsed block (`<details><summary>Answers</summary> ... </details>`) after the questions,
  each with the `path:line` that shows it. Where collapsing is not supported, leave the answers out and give them
  when asked.

Do not ask the maintainer to answer before reading on, and do not wait for a reply.
