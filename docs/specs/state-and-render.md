# State and render

`rc_spyc/gdb/state.py` and `rc_spyc/gdb/render.py`. Stepping builds a `DebuggerState`; the renderer turns it into
the text of one screen. The renderer depends on the state, never the reverse, and never touches gdb: it is tested
with hand-built states and fixture files, without gdb.

The approved screens, in [screens.md](screens.md), are the reference for layout and content.

## DebuggerState

Frozen dataclasses in `state.py`. Every field is plain data: ints, strings, tuples, paths.

```python
Level = Literal['python', 'bytecode', 'c']


@dataclass(frozen=True)
class PyLocation:
    path: Path              # the script
    line: int
    function: str           # co_qualname, '<module>' at module level
    handler: bool           # at an exception handler with no line of its own


@dataclass(frozen=True)
class Instruction:
    offset: int             # in code units
    opname: str             # as it is now, e.g. 'BINARY_OP_ADD_INT'
    oparg: int              # with EXTENDED_ARG folded in
    argrepr: str
    base: str | None        # the generic instruction it specializes, e.g. 'BINARY_OP'
    current: bool
    breakpoint: bool        # shown in place of an INSTRUMENTED_LINE


@dataclass(frozen=True)
class StackValue:
    label: str | None       # from the stack effect, e.g. 'right'
    type_name: str          # 'int', 'NULL', 'range_iterator'
    text: str               # the short repr, '' for NULL
    consumed: bool          # an input of the current instruction that it does not keep
    kept: bool              # an input of the current instruction that it passes through
    new: bool               # an output of the previous instruction in this frame
    immortal: bool          # an immortal object: None, True, a cached small int
    borrowed: bool          # tagged, not owned by the stack, and not immortal


@dataclass(frozen=True)
class StackEntry:
    kind: Literal['py', 'c']
    file: str               # the file name as shown, e.g. 'loop.py', 'longobject.c'
    line: int | None
    function: str


@dataclass(frozen=True)
class CLocation:
    path: Path              # the C file shown: bytecodes.c in the eval loop, else the function's file
    line: int
    function: str           # '_PyEval_EvalFrameDefault' in the eval loop
    first_line: int         # the window to show: the micro-op's or the function's body
    last_line: int
    parts: tuple[str, ...]  # the instruction's micro-ops, in the eval loop only
    part: str | None        # the current one
    generated_line: int | None   # the gdb line in generated_cases.c.h, in the eval loop only
    mapped: bool            # False on a scaffolding line


@dataclass(frozen=True)
class DebuggerState:
    level: Level
    command: str | None     # the command that led here, None at the start
    location: PyLocation
    local_values: tuple[tuple[str, str], ...]
    instructions: tuple[Instruction, ...]
    stack_effect: str       # e.g. 'BINARY_OP_ADD_INT (left, right -- res)'
    value_stack: tuple[StackValue, ...]
    c_location: CLocation | None
    call_stack: tuple[StackEntry, ...]
    output: tuple[str, ...] # the last lines the script printed, at most 5
    output_lines: int       # how many lines it printed in all
    message: str | None     # a note on how the step ended, e.g. 'LOAD_SMALL_INT calls no C function'
    exit_status: int | None # set once the program has exited
```

`c_location` is `None` at the `python` level. At the `bytecode` level it points at the first mapped line of the
instruction's first micro-op, so the C pane shows what is about to run.

## Panes

| Pane | Name for `show`/`hide` | `python` | `bytecode` | `c` |
|---|---|---|---|---|
| Python | `python` | 7 lines around the current one, and the locals | 3 lines | the current line |
| Bytecode | `bytecode` | | the line's instructions | the current instruction, with "inside PART" |
| C | `c` | | yes | yes |
| Value stack | `stack` | | yes | yes |
| Call stack | `calls` | yes | yes | yes |
| Output | `output` | yes | yes | yes |

- `spyc show NAME` and `spyc hide NAME` add or remove a pane at every level, for the rest of the session.
  An unknown name raises `SpycException(f'Unknown pane {name!r}: choose from {", ".join(PANES)}')`, which
  `commands.py` turns into `gdb.GdbError`.
- `spyc generated on|off` switches the C pane in the eval loop to `generated_cases.c.h`, and makes `cstep` stop on
  scaffolding lines too ([stepping.md](stepping.md#cstep)).
- `output` prints everything the script has printed so far, without redrawing the screen.

### Python

Title `Python · loop.py:3`, then numbered source lines with the current one marked `▶`. At an exception handler the
title says `(handling an exception)`. At the `python` level a line `locals: total = 1, i = 2` follows, cut to the width.

### Bytecode

Title `Bytecode · line 3`. One row per instruction: the marker, the opname padded to the longest, the argrepr, and a
note: `specialized from BINARY_OP` for a specialized instruction, `breakpoint` for one under an `INSTRUMENTED_LINE`.
At most 12 rows, as a window around the current one. Under the pane, the current instruction's explanation in one
dim line ([explanations.md](explanations.md)).

### C

In the eval loop, the title is `C · Python/bytecodes.c:LINE · ` and the instruction's micro-op chain, with repeats
folded: `_GUARD_TOS_INT + _GUARD_NOS_INT + _BINARY_OP_ADD_INT + _POP_TOP_INT ×2`, the current part in bold.
The body is the current part's lines from `bytecodes.c`, the current line marked, at most 15 lines as a window.

- Lines that compile to nothing in this build are dim: DSL lines such as `DEAD(...)`, free-threaded-only blocks,
  `assert`s and statistics ([cases.md](cases.md#compiled-out-lines)). *(3.15)* `bytecodes.c` has 189 DSL lines,
  19 `#ifdef Py_GIL_DISABLED` blocks, 309 `assert(` lines and 88 `STAT_INC(` lines.
- With `generated on`, or at a scaffolding line, the body is `generated_cases.c.h` around the line instead, the title
  names it, and scaffolding lines are drawn in the scaffolding color.

In a C function, the title is `C · Objects/longobject.c:3873 · _PyCompactLong_Add`, and the body is the function's
lines, at most 15 as a window. Under the pane, the explanation of the current micro-op or C function.

### Value stack

Title `Value stack · BINARY_OP_ADD_INT (left, right -- res)`, or at the `c` level
`Value stack (at the start of BINARY_OP_ADD_INT)` ([frames.md](frames.md#labels)). One row per value, top first: marker `▶` for consumed
values, the label, the type, the repr, `immortal` or `borrowed` (dim) when set, and `← consumed` (red) or `← new`
(green). `NULL` has no repr.
At most 10 rows, then `... N more`. An empty stack shows `(empty)`.

### Call stack

Title `Call stack (Python + C)`. One row per entry, newest first: `py` or `c`, `file:line`, the function.
At most 8 rows, then `... N more`.

### Output

Title `Output (last 5 lines · output shows all)`. The last lines the script printed, or `(nothing printed yet)`.

### Footer

The message, if any, then at exit `The program exited with status N`. The prompt is gdb's own, set to `spyc> `.

## Layout

- The width is the terminal's columns (`shutil.get_terminal_size()`, 80 when not a terminal); `--commands` uses
  100. Every line is cut to the width, ending in `…`.
- Below 160 columns, panes stack in the order of the table above, with one blank line between them.
- From 160 columns: Python and Bytecode on the left, C on the right, each half the width less a 3-column gap; then
  Value stack, Call stack and Output side by side below, a third of the width each.
- Each step clears the screen (`\x1b[H\x1b[2J`) on a terminal. `--commands` never clears.

## Colors

Only on a TTY, and never when `NO_COLOR` is set. 16 ANSI colors, so the terminal's theme still applies.

| Element | Color |
|---|---|
| Python title | bright blue |
| Bytecode title | yellow |
| C title | green |
| Value stack, Call stack, Output titles | bright black |
| Current line | bold, marked `▶` |
| Consumed values | red |
| New values | green |
| Explanations | dim italic |
| Dim C lines, scaffolding | dim |

Python and C source is highlighted with Pygments when it is installed (`PythonLexer`, `CLexer`, a 16-color
formatter); without it, the code is drawn plain.

## Interface

```python
class Renderer:
    """
    The screen of one state.

    :param explanations: The explanation data.
    :param width: Columns to draw in.
    :param color: Draw with ANSI colors.
    :param panes: Pane names to show at every level, on top of the defaults.
    :param hidden: Pane names to hide at every level.
    """

    def render(self, state: DebuggerState) -> str: ...
```

The renderer reads source files through a small cache keyed by path, so a test can point it at fixture files.

## Examples

```
Example: python level
  Given: the state at loop.py line 3, second iteration, level python, locals total = 1, i = 2
  When: render at width 100, no color
  Then the screen has the panes Python, Call stack and Output, in that order
  And the Python pane shows lines 1 to 4 with "▶ 3" and "locals: total = 1, i = 2"
  And the Output pane says "(nothing printed yet)"
```

```
Example: bytecode level
  Given: the state at BINARY_OP_ADD_INT, level bytecode
  Then the Bytecode pane has 5 rows, the third marked, with "specialized from BINARY_OP"
  And the C title ends with "_GUARD_TOS_INT + _GUARD_NOS_INT + _BINARY_OP_ADD_INT + _POP_TOP_INT ×2"
  And the Value stack rows are right int 2 immortal consumed, left int 1 immortal consumed, null_or_index NULL, iter range_iterator
```

```
Example: dim lines
  Given: the C pane on _BINARY_OP_ADD_INT
  Then the lines with assert( and STAT_INC( are dim, and the line with _PyCompactLong_Add is not
```

```
Example: wide layout
  Given: the bytecode level state, width 170
  Then Python and Bytecode are on the left, C on the right, and the three bottom panes share one row
```

```
Example: no color
  Given: NO_COLOR=1 on a TTY
  Then the screen contains no escape sequence
```

```
Example: hide a pane
  Given: spyc hide calls
  Then no screen at any level has a Call stack pane until spyc show calls
```
