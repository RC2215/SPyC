---
name: "spyc-review"
description: "Review a SPyC roadmap task branch as an independent reviewer, with fresh eyes, against its specs, the approved screens, CLAUDE.md and style.md, and return findings without changing the code. Use when spyc-task hands a finished branch to a fresh reviewer, or when the maintainer asks to review, check or audit a SPyC branch or PR."
---

# Review a SPyC task branch

The maintainer builds SPyC by vibe coding and does not read every line, so this review stands in for a careful human reviewer.
The writer of the code cannot do it: they remember what they meant to write and read it into the code, and the
tests they wrote share their understanding of the spec, mistakes included. The value of this review comes from
not sharing that understanding. Work only from the sources below, never from the writer's reasoning.

## Inputs

You get a branch, its base (`main`, or the branch it builds on) and the roadmap task number, and the writer's
report if there is one. If you were given the writer's explanations or conversation, ignore them.

## 1. Read the sources of truth

- The task's row in `docs/roadmap.md` and every spec section it links to, in full.
- `CLAUDE.md` and `docs/style.md`.
- `docs/specs/screens.md`, if the task changes what is printed.

Form your own view of what the code must do before reading it.

## 2. Read the change

`git diff <base>...<branch>` and the touched files in full, not just the hunks. Then check, in this order, because
the first ones cost a learner the most:

1. **Spec coverage.** Every `Example` block in the task's sections has a test, and the test asserts the exact
   result the example states, not whatever the code returns. A test whose expected value could only have come from
   running the code is a finding. A spec behavior without any test is a finding.
2. **CPython facts.** Every struct field, offset, tag, macro, function, opcode or line number the code relies on.
   Check the ones that matter against the source at the supported tag, as the spyc-cpython-check skill says.
   A fact you could not check is listed as unchecked, not passed.
3. **Correctness.** Wrong values on the screen, an off-by-one in line or instruction numbers, an error path that
   leaves a watchpoint, breakpoint or process behind, a case the spec names that the code silently ignores.
4. **Scope.** Anything built beyond the task's row, anything the design lists as out of scope, a new dependency.
5. **Boundaries and rules.** The import boundaries in `CLAUDE.md` (`gdb` only in the listed modules, stdlib only in
   the launcher), the commit rules, the style rules that tooling does not enforce.
6. **Screens.** If the report shows real screens, compare each with `screens.md` yourself. If it should show them
   and does not, that is a finding.

Run the tests yourself where you can (the spyc-gdb-tests skill for the gdb side) rather than trusting the report.

## 3. Do not fix

Do not edit, commit or push. A reviewer who fixes things becomes a second writer and loses the distance that makes
the review worth having. The writer applies the fixes.

## 4. Return the findings

One list, most serious first. Each finding has:

- **Severity:** `bug` (wrong behavior or a wrong test), `spec` (the code or the spec is wrong and the maintainer should
  decide), `rule` (CLAUDE.md or style.md broken), or `nit`.
- **Where:** `path:line`.
- **What and why:** one or two sentences, with the spec section or the CPython source line that shows it.

Then one line for what was verified and how (tests run, facts checked, screens compared), and one line for what
was not. If there are no findings, say so plainly and still give those two lines.
