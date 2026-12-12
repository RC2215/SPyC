# Cases

`rc_spyc/gdb/cases.py` loads the bytecode metadata of the CPython build inside gdb. `rc_spyc/_cases_gen.py`
generates it, run by the target interpreter, and `rc_spyc/_cases_cache.py` (stdlib only, used by the launcher and
the Docker build) finds or makes the cached file. Nothing outside `rc_spyc/gdb/` imports from it.
The metadata says what each opcode is called, which micro-ops it is made of, what each micro-op takes from the
value stack and gives back, and which line of `Python/bytecodes.c` each line of the generated interpreter comes from.

Rests on spikes S4 and S4b (see [README](README.md#spikes)).

## Why generate it

- gdb's Python is not the debugged CPython: its `dis` and `opcode` modules describe another version. Opcode names,
  numbers and the `dis` argument tables must come from the target interpreter.
- *(3.15)* The interpreter is generated: `Tools/cases_generator` reads the instruction definitions in
  `Python/bytecodes.c` and writes `Python/generated_cases.c.h`. gdb stops in the generated file, but the learner
  should read the definitions, which are shorter and carry the micro-op names. Only the generator's own analyzer
  knows how the two relate.
- The metadata is derived from CPython's source (PSF license), so SPyC never ships it: it is generated on the
  user's machine, from the source tree of the build (see [Licensing](../design.md#licensing)).

## Generation

`rc_spyc/_cases_gen.py` is a standalone script, run by the launcher with the **target** interpreter:

```
<target python> -I <path of rc_spyc/_cases_gen.py> <source dir> <output file>
```

- It imports `analyzer` from `<source dir>/Tools/cases_generator` and calls `analyzer.analyze_files([bytecodes.c])`.
  *(3.15)* `analyze_files(filenames: list[str]) -> Analysis`.
- It takes the `dis` tables from the interpreter running it, which is the target.
- It uses only the stdlib, so it runs in any target CPython. It is not imported by the package.
- Measured: 2.9 s on CPython 3.15.3; the output is about 300 KB of JSON.

The source dir is the target's `sysconfig.get_config_var('abs_srcdir')`. In the Docker image it is the kept
source tree. If it has no `Python/bytecodes.c`, the launcher stops with
`SpycException(f'CPython source not found in {source_dir}')`, and `spyc check` reports the same.

### Cache

The output goes to `$XDG_CACHE_HOME/spyc/cases-<hash>.json` (default `~/.cache/spyc/`), where `<hash>` is the first
16 hex digits of the SHA-256 of `bytecodes.c`, then `generated_cases.c.h`, then `_cases_gen.py` itself, so a new
SPyC release with a changed generator never reads an old file. The launcher generates it when the
file is missing, then passes its path to gdb. A rebuilt CPython with changed cases gets a new file; nothing goes stale.
The file is written to a temporary name and renamed, so an interrupted run leaves no broken cache.

## Metadata file

One JSON object, UTF-8:

| Key | Type | Content |
|---|---|---|
| `version` | int | Schema version, `1` |
| `source_hash` | str | The full SHA-256 above |
| `python` | str | The target's version, e.g. `"3.15.3"` |
| `opcodes` | `{str: str}` | Opcode number (as a string) to name: every real opcode, including specialized and instrumented ones. *(3.15)* The analyzer's `opmap` also holds 11 pseudo-ops (256 to 266, such as `SETUP_FINALLY` and `JUMP`), which never appear in bytecode; they are left out |
| `instructions` | `{str: Instruction}` | By instruction name |
| `uops` | `{str: Uop}` | By micro-op name |
| `labels` | `{str: {"lines": [int, int]}}` | The shared error and unwinding code (`error`, `exception_unwind`, ...) |
| `generated` | `{"prologues": [int], "lines": {str: [str, str, int]}}` | See [C line mapping](#c-line-mapping) |
| `dis` | object | `hasname`, `hasconst`, `haslocal`, `hasfree`, `hasjump` (lists of opcodes), `cmp_op` (list of str), `nb_ops` (list of `[name, symbol]`) |

An `Instruction`:

| Key | Type | Content |
|---|---|---|
| `opcode` | int | Its number |
| `size` | int | Code units, the instruction itself plus its inline cache entries |
| `family` | str or null | The generic instruction it specializes, e.g. `"BINARY_OP"` for `BINARY_OP_ADD_INT` |
| `parts` | list of str | Its micro-ops in order, cache skips left out |
| `line` | int | Its definition line in `bytecodes.c` (`inst(...)` or `macro(...) =`) |

A `Uop`:

| Key | Type | Content |
|---|---|---|
| `inputs`, `outputs` | list of `[name, size]` | The stack effect, bottom first; `size` is `""` for one value, else a C expression in `oparg` |
| `lines` | `[int, int]` or null | First and last line of its definition in `bytecodes.c`, from the `op(...)` header to the closing brace; null for a micro-op the generator made with no definition of its own |

*(3.15)* The size expressions that occur are `0`, `1`, `2`, `oparg`, `oparg-1`, `oparg - 1`, `oparg-2`, `oparg*2`,
`oparg&1`, `oparg & 1`, `oparg >> 8` and `oparg & 0xFF`. `cases.py` evaluates them with `ast` over a whitelist of
nodes (`Constant`, `Name` `oparg`, `BinOp` with `+ - * & >>`). Anything else raises
`SpycException(f'Unsupported stack size {size!r} in {uop}')` when the file is loaded, not later.

## Stack effect of an instruction

The value stack pane names values by the stack effect of the whole instruction. `cases.py` computes it by
simulating the parts in order on a list of names:

1. Each part pops its inputs from the top. A pop from an empty list adds an input of the instruction, below the
   ones found so far.
2. Each part pushes its outputs.
3. What is left on the list is the instruction's outputs.

An input's name is the name the consuming part gives it, unless that name is `unused`; then the nearest earlier part
that named it. For `BINARY_OP_ADD_INT`, `_GUARD_TOS_INT` calls the top `value` and `_BINARY_OP_ADD_INT` calls it
`right` and consumes it, so it is `right`.

Validated in S4b: the net effect equals the target's `dis.stack_effect()` for every generic instruction with opargs
0, 1, 2, 3 and 257: 450 cases, no mismatch.

For specialized instructions the simulation is not enough: thirteen that push a frame end in `_PUSH_FRAME` and have
no outputs. `stack_effect()` therefore returns the family head's effect when the counts differ
([frames.md](frames.md#labels)).

## C line mapping

`generated.lines` maps a line of `generated_cases.c.h` to `[owner, part, source_line]`: the instruction (or label)
whose code it is, the micro-op (or label) it comes from, and the line of `bytecodes.c` it was generated from.

The generator walks `generated_cases.c.h` once:

- `TARGET(NAME) {` opens an instruction; `LABEL(name)` opens a label.
- *(3.15)* A comment line `// _UOP_NAME` opens the next part inside a macro instruction. An instruction with one
  part is its own part.
- Every other non-blank line, except a lone `{` or `}`, is compared with the part's body lines in `bytecodes.c`,
  whitespace removed, moving forward from the last match:
  - an exact match, or
  - *(3.15)* an `if (cond) {` that a condition macro expands to: `EXIT_IF`, `DEOPT_IF`, `ERROR_IF`,
    `AT_END_EXIT_IF` and `HANDLE_PENDING_AND_DEOPT_IF`, where `cond` is the macro's argument, in parentheses,
    or negated.
- A line with no match is generator scaffolding and is not in the map: cache skips, `INSTRUCTION_STATS`,
  stack-pointer bookkeeping (`stack_pointer += ...`, `_PyFrame_SetStackPointer`), `ASSERT_WITHIN_STACK_BOUNDS`,
  `DISPATCH()`, `JUMP_TO_LABEL`, `JUMP_TO_PREDICTED`, declarations of the stack variables, and the
  `#if _Py_TAIL_CALL_INTERP` blocks.

Measured in S4b on 3.15.3: 3,553 generated lines mapped, 101 of them in labels. In S4 every unmatched line was
checked by hand and is scaffolding.

### Prologue lines

`generated.prologues` lists, for each instruction, the line right after its `frame->instr_ptr = next_instr;`,
which is where gdb reports the instruction watchpoint (see [tracker.md](tracker.md#instruction-starts)).

*(3.15)* 232 of the 234 instructions have the write. The two without it are `END_FOR` and `INSTRUMENTED_END_FOR`,
marked `no_save_ip` in `bytecodes.c` so that `POP_ITER` still sees the `FOR_ITER` as the previous instruction.
`FOR_ITER` skips `END_FOR` when the loop ends (`JUMPBY(oparg + 1)`), so the tracker never needs to stop there;
when it does run, the step shows the `FOR_ITER` that leads to it, as CPython itself does.

### Compiled-out lines

A line of `bytecodes.c` is **compiled out**, drawn dim and never a `cstep` stop, when it runs no code in the
supported build. *(3.15)* There are three kinds:

- **DSL lines:** the generator reads them and emits nothing, so no generated line maps to them. 189 lines of
  `DEAD(...)`, `INPUTS_DEAD()` and `SYNC_SP()` (second review). The `skip-dsl` entry
  ([explanations.md](explanations.md#form)) explains them.
- **Preprocessed away:** the 19 `#ifdef Py_GIL_DISABLED` blocks are copied into `generated_cases.c.h`, but the
  default build drops them, so the generated lines that map to them have no line-table entry.
- **Compiled to nothing but kept in the line table:** `assert` is off under `NDEBUG`, and the statistics macros
  expand to `((void)0)` (no `--with-pydebug`, no `--enable-pystats`). gcc at `-O0` still gives them a line-table
  entry, so a C step can stop on them (seen in S6 on the asserts of `_BINARY_OP_ADD_INT`).
  `COMPILED_OUT: Final[frozenset[str]]` in `cases.py` lists their prefixes: `assert(`, `STAT_INC(`,
  `CALL_STAT_INC(`, `EVAL_CALL_STAT_INC_IF_FUNCTION(` and `OPCODE_DEFERRED_INC(`.

So a `bytecodes.c` line is compiled out when none of the generated lines that map to it has a line-table entry, or
when it starts with a prefix of `COMPILED_OUT`. The line table belongs to the build, so `rc_spyc/gdb/frames.py`
reads the generated lines that have one, once per session, from `gdb.Symtab.linetable()`, and passes them to
`Cases.compiled_out()`, which never imports `gdb`.

### The tail-calling interpreter

*(3.15)* With `--with-tail-call-interp` (clang only) each instruction is its own C function and `TARGET` means
something else. The Docker image builds with gcc and computed gotos, which is the layout the map expects.
`spyc check` reports a build whose `sysconfig.get_config_var('_Py_TAIL_CALL_INTERP')` is true as unsupported.

## Interface

```python
class Cases:
    """
    The bytecode metadata of one CPython build.

    :param path: The metadata file written by ``_cases_gen.py``.
    """

    def opname(self, opcode: int) -> str: ...
    def instruction(self, name: str) -> InstructionInfo: ...
    def stack_effect(self, name: str, oparg: int) -> StackEffect: ...
    def source_line(self, generated_line: int) -> SourceLine | None: ...
    def is_prologue(self, generated_line: int) -> bool: ...
    def uop_source(self, uop: str) -> tuple[int, int] | None: ...
    def compiled_out(self, executable: frozenset[int]) -> frozenset[int]: ...
```

```python
# rc_spyc/_cases_cache.py, stdlib only
def load_cases(python: Path, source_dir: Path, cache_dir: Path | None = None) -> Path:
    """
    Return the path of the build's metadata file, generating it unless it is already cached.
    Note: Runs in the launcher's interpreter, and runs ``_cases_gen.py`` with the target interpreter ``python``.

    :param python: The debug CPython.
    :param source_dir: Root of its source tree.
    :param cache_dir: Root of the cache. Defaults to ``$XDG_CACHE_HOME/spyc``.
    :return: The path of the metadata file.
    """
```

- `uop_source()` returns the micro-op's `lines`, header included, or `None` when it has none.
- `compiled_out()` takes the generated lines that have a line-table entry and returns the `bytecodes.c` lines that
  are compiled out ([Compiled-out lines](#compiled-out-lines)).

`cases.py` never imports `gdb`, so it is unit-tested without it: every error raises `SpycException`, and
`commands.py` turns one met during a gdb command into `gdb.GdbError`.

`InstructionInfo`, `StackEffect` (inputs and outputs, each a tuple of names) and `SourceLine`
(`owner`, `part`, `line`) are frozen dataclasses in `cases.py`.

## Errors

| When | Raises |
|---|---|
| No `bytecodes.c` under the source dir | `SpycException(f'CPython source not found in {source_dir}')` |
| The generator fails (analyzer API changed) | `SpycException(f'Cannot generate the bytecode metadata: {error}')`, with the script's stderr at `-v` |
| `version` is not 1, or `source_hash` does not match the source dir | `SpycException(f'Stale bytecode metadata in {path}')` |
| An unknown opcode in the code being run | `SpycException(f'Unknown opcode {opcode}')` |

## Examples

```
Example: specialized instruction
  Given: the metadata of 3.15.3
  Then instruction('BINARY_OP_ADD_INT') has opcode 130, size 6, family 'BINARY_OP' and parts
    _GUARD_TOS_INT, _GUARD_NOS_INT, _BINARY_OP_ADD_INT, _POP_TOP_INT, _POP_TOP_INT
  And uop_source('_GUARD_TOS_INT') is (640, 643)
```

```
Example: stack effect
  Then stack_effect('BINARY_OP_ADD_INT', 13) is inputs (left, right), outputs (res)
  And stack_effect('CALL', 1) has 3 inputs and 1 output
  And stack_effect('FOR_ITER_RANGE', 5) is inputs (iter, null_or_index), outputs (iter, null_or_index, next)
```

```
Example: C line mapping
  Given: the metadata of 3.15.3
  Then source_line(190) is (BINARY_OP_ADD_INT, _GUARD_TOS_INT, 641)
  And source_line(211) is (BINARY_OP_ADD_INT, _BINARY_OP_ADD_INT, 673)
  And source_line(179), the INSTRUCTION_STATS line, is None
  And is_prologue(178) is True
```

```
Example: every generic stack effect agrees with dis
  For each instruction without a family, not instrumented, and each oparg in 0, 1, 2, 3, 257
  that the target's dis.stack_effect() accepts:
    len(outputs) - len(inputs) == dis.stack_effect(opcode, oparg, jump=False)
```

```
Example: cache
  Given: an empty cache dir
  When: load_cases() runs twice
  Then the generator runs once and both calls return the same path
```

```
Example: compiled-out lines
  Given: the 3.15.3 metadata and the generated lines with a line-table entry in the Docker image's build
  Then compiled_out() holds every DSL line (DEAD, INPUTS_DEAD, SYNC_SP), every line inside a Py_GIL_DISABLED block,
  and every assert( line of bytecodes.c
  And it holds no line of _BINARY_OP_ADD_INT that calls _PyCompactLong_Add
```
