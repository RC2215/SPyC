---
name: "spyc-learn"
description: "Write the short learning section that ends a SPyC task report: three understanding questions about the new code, one small change for the maintainer to write by hand, folded answers, and two or three checked sources on the task's topic. Use after spyc-task finishes its report, or whenever the maintainer asks to learn, understand or practice the code of a SPyC task."
---

# Learn a SPyC task

The maintainer wants to understand SPyC's code, not only own it. After a task's report, this skill adds a short
"Learn it" section that turns the task into a small lesson.

It is an offer, never a gate. Write it only after the branch is pushed and the report is complete. The task is
finished without it, nothing waits for answers, and no later task depends on them. Do not ask the maintainer to
answer or predict anything before reading on, and do not wait for a reply.

## 1. Three questions

Ask about the code this task added, and test understanding, not recall: what happens in a case the code handles,
why it is written one way and not another, what would break if a line changed. For example, "What happens if a
frame returns in the middle of an `opstep`?" rather than "Which class holds the watchpoint?". Name the file each
question is about.

## 2. One small change

Suggest one change for the maintainer to write by hand: a fix, a missing case or a small extension of the new code,
sized for fifteen to thirty minutes, with the test that would show it works. Do not make the change yourself.

## 3. Answers

Put the answers in a folded block after the questions, each with the `path:line` that shows it:

```markdown
<details><summary>Answers</summary>

1. ...

</details>
```

Where folding is not supported, leave the answers out and give them when asked.

## 4. Sources

Add two or three sources that explain the concepts the task's code relies on, each with one line on what to read
there and why. Prefer the sources in the table below, and pick only the ones that match the task.

Every link you cite must be one you checked in this session: fetch it and confirm it loads and holds what you say.
Never guess a link. The links marked "not fetched" below are the one exception: if you cannot fetch one, you may
still cite it, with the same mark in the report. CPython links point at the supported tag (`v3.15.3` when this was
written, see `ARG CPYTHON_VERSION` in the `Dockerfile`), never at `main`, because the internals change between
versions. For gdb, the help built into gdb is always available and always matches the installed version.

| Topic | Sources |
|---|---|
| The eval loop, instructions, specialization, the evaluation stack | [InternalDocs/interpreter.md](https://raw.githubusercontent.com/python/cpython/v3.15.3/InternalDocs/interpreter.md) (sections "The evaluation stack", "Specialization", "Families of instructions"); [Python/bytecodes.c](https://raw.githubusercontent.com/python/cpython/v3.15.3/Python/bytecodes.c) |
| Frames, `instr_ptr`, the call stack | [InternalDocs/frames.md](https://raw.githubusercontent.com/python/cpython/v3.15.3/InternalDocs/frames.md); [pycore_interpframe_structs.h](https://raw.githubusercontent.com/python/cpython/v3.15.3/Include/internal/pycore_interpframe_structs.h) |
| The value stack, `_PyStackRef` | [InternalDocs/stackrefs.md](https://raw.githubusercontent.com/python/cpython/v3.15.3/InternalDocs/stackrefs.md); [pycore_stackref.h](https://raw.githubusercontent.com/python/cpython/v3.15.3/Include/internal/pycore_stackref.h) |
| Line numbers, the line table | [InternalDocs/code_objects.md](https://raw.githubusercontent.com/python/cpython/v3.15.3/InternalDocs/code_objects.md) |
| Generators | [InternalDocs/generators.md](https://raw.githubusercontent.com/python/cpython/v3.15.3/InternalDocs/generators.md) |
| Exceptions and handlers | [InternalDocs/exception_handling.md](https://raw.githubusercontent.com/python/cpython/v3.15.3/InternalDocs/exception_handling.md) |
| Bytecode as Python shows it | [Doc/library/dis.rst](https://raw.githubusercontent.com/python/cpython/v3.15.3/Doc/library/dis.rst); [dis on docs.python.org](https://docs.python.org/3.15/library/dis.html) (not fetched) |
| `sys.monitoring`, the agent, breakpoints | [Doc/library/sys.monitoring.rst](https://raw.githubusercontent.com/python/cpython/v3.15.3/Doc/library/sys.monitoring.rst); [sys.monitoring on docs.python.org](https://docs.python.org/3.15/library/sys.monitoring.html) (not fetched); [Python/instrumentation.c](https://raw.githubusercontent.com/python/cpython/v3.15.3/Python/instrumentation.c) |
| The C side of an instruction, `cdive` | [Python/generated_cases.c.h](https://raw.githubusercontent.com/python/cpython/v3.15.3/Python/generated_cases.c.h); [Python/ceval_macros.h](https://raw.githubusercontent.com/python/cpython/v3.15.3/Python/ceval_macros.h) |
| CPython's gdb helpers | [Doc/howto/gdb_helpers.rst](https://raw.githubusercontent.com/python/cpython/v3.15.3/Doc/howto/gdb_helpers.rst); [gdb_helpers on docs.python.org](https://docs.python.org/3.15/howto/gdb_helpers.html) (not fetched); [Tools/gdb/libpython.py](https://raw.githubusercontent.com/python/cpython/v3.15.3/Tools/gdb/libpython.py) |
| gdb watchpoints and breakpoints | In gdb: `help watch`, `help rwatch`, `help awatch`, `help break`. The gdb manual: [Setting Watchpoints](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Set-Watchpoints.html) (not fetched) |
| gdb's Python API | In gdb: `python help(gdb.Breakpoint)`, `python help(gdb.Frame)`, `python help(gdb.Value)`. The gdb manual: [Python API](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Python-API.html), [Breakpoints In Python](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Breakpoints-In-Python.html), [Frames In Python](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Frames-In-Python.html) (not fetched) |

The raw.githubusercontent.com links above were checked at `v3.15.3`. The links marked "not fetched" point at
docs.python.org and sourceware.org, which could not be reached when this was written: they are the documented
addresses of those pages, but were never loaded. Try to fetch them before citing them; if one loads and holds what the
table says, remove its mark here, and if one does not, remove the link. When the supported version changes, check
every CPython link again at the new tag, and move the docs.python.org links to the new version.

## Format

```markdown
## Learn it

1. Question (`rc_spyc/gdb/tracker.py`)
2. ...
3. ...

**Try it yourself:** the change, and the test that shows it works.

<details><summary>Answers</summary> ... </details>

**Read more:**
- [Source](link): what to read there and why.
```

Keep it short: the whole section should take a minute to skim.
