---
name: "spyc-cpython-check"
description: "Verify a fact about CPython 3.15 internals (frame layout, _PyStackRef tagging, opcodes and specialization, generated_cases.c.h, sys.monitoring, ceval) against the source of the exact supported tag and, when needed, a small gdb spike, before SPyC code relies on it. Use whenever SPyC code or a spec reads interpreter memory, names a CPython struct field, function, macro or opcode, or when a gdb test shows the interpreter doing something unexpected."
---

# Check CPython before relying on it

SPyC reads the interpreter's memory directly, so a wrong belief about CPython does not raise an error: it shows the
learner a wrong value stack or a wrong C line, and that is worse than a crash in a learning tool. CPython internals
also change between minor versions and even patch releases, and memory of an older version is the most common source
of such beliefs. `CLAUDE.md` says it plainly: never guess CPython internals.

## 1. Pin the version

The supported build is the one in the `Dockerfile` (`ARG CPYTHON_VERSION`), 3.15.3 when this was written; the specs
mark facts that hold only for it with *(3.15)*. Always read the source at that tag, never `main` and never memory.

## 2. Read the source

Use the first that is available:

- Inside the Docker image: `/opt/cpython-src`, the exact tree the build was made from.
- A checkout of the tag: `git clone --depth 1 --branch v3.15.3 https://github.com/python/cpython /tmp/cpython`.
- A single file: `https://raw.githubusercontent.com/python/cpython/v3.15.3/<path>`.

Where to look:

| Question | Files |
|---|---|
| Frame fields, `instr_ptr`, `stackpointer`, `f_executable` | `Include/internal/pycore_interpframe_structs.h`, `Include/internal/pycore_interpframe.h` |
| `_PyStackRef` tags, immortal and borrowed references | `Include/internal/pycore_stackref.h` |
| What an instruction does, its stack effect, its family | `Python/bytecodes.c` (the source), `Python/generated_cases.c.h` (what runs) |
| Opcode names and numbers, specialized forms | `Include/opcode_ids.h`, `Include/internal/pycore_opcode_metadata.h` |
| LINE and other monitoring events | `Python/instrumentation.c`, `Include/internal/pycore_instruments.h` |
| The eval loop and its macros | `Python/ceval.c`, `Python/ceval_macros.h` |
| Line tables | `Objects/codeobject.c`, `InternalDocs/code_objects.md` |

`InternalDocs/` explains the design, but the code wins when they disagree. Never copy CPython code into the
repository: SPyC is MIT and CPython is PSF (see Licensing in `CLAUDE.md`). Quote a line in the report if useful,
not in a commit.

## 3. Measure when reading is not enough

Reading answers "what is the layout"; a spike answers "what happens at run time": specialization, which C line runs,
where a watchpoint fires, how deep a call goes. Write a small throwaway gdb Python script and a target script in a
scratch directory, never in the repository, and run it in the Docker image as `docs/specs/README.md` shows:

```bash
gdb -q -nx -batch -x /opt/cpython-src/Tools/gdb/libpython.py -x spike.py \
    --args /opt/cpython/bin/python3.15 target.py
```

The spikes behind the current specs (S0 to S8) are in the project's shared files under `spyc/spikes/`;
start from the closest one. Keep the spike to the one question, and print the evidence, not a conclusion.

## 4. Record what was found

- If the fact contradicts a spec, the spec is fixed first, in its own commit, as the spyc-task skill says.
  Name the file, the line and the tag that prove it.
- If the spec rests on a new spike, add the spike's question and result to the Spikes table in
  `docs/specs/README.md`, and mark a version-specific fact with *(3.15)*.
- In the report, list each fact that was checked and how: "read at v3.15.3, `pycore_stackref.h` line N" or
  "measured with a spike". A fact that could not be checked is said to be unchecked, not assumed.
