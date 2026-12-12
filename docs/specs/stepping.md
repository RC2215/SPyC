# Stepping

`rc_spyc/gdb/stepping.py` and `rc_spyc/gdb/commands.py`. The session and the commands of the four zoom levels.
Stepping moves the process and returns a new `DebuggerState`; it never prints. `commands.py` registers the gdb
commands, calls stepping, and hands the state to the renderer.

Rests on spikes S1 (tracking), S2b (breakpoints), S5 (cdive) and S6 (C line steps), see [README](README.md#spikes).

## Session

### Start

1. The launcher starts gdb with the debug CPython, the script and its arguments, and loads `rc_spyc.gdb` with the
   metadata path (see [packaging.md](packaging.md#launcher)).
2. The script's standard output and error go to a file in a private temporary directory, which the Output pane reads.
   Its standard input is `/dev/null`: the terminal belongs to gdb's prompt. A script that reads input gets end of file.
3. `Tracker.start()` runs to the module's first instruction, `RESUME`. There `Breakpoints.install_agent()` queues
   the agent ([breakpoints.md](breakpoints.md#the-agent)).
4. A `pystep` runs to the first line of the script, and the first screen is drawn at the Python level.

### Levels

The state carries the level of the last command. The level chooses the panes
([state-and-render.md](state-and-render.md#panes)).

| Level | Set by | Where the process is |
|---|---|---|
| `python` | `pystep`, `continue`, the start | At an instruction start that begins a line |
| `bytecode` | `opstep` | At an instruction start |
| `c` | `cstep`, `cdive`, `pyreturn` | At a C line in the eval loop or in a C function below it |

### Commands

| Command | Alias | Arguments |
|---|---|---|
| `pystep` | `pn` | none |
| `opstep` | `on` | none |
| `cstep` | `cn` | none |
| `cdive` | `cd` | none |
| `pyreturn` | `cr` | none |
| `pybreak` | `pb` | `LINE` to add, `-d LINE` to remove, none to list |
| `continue` | | none, replaces gdb's own `continue` (and with it gdb's `c` alias, verified on gdb 15.1) |

- An empty line repeats the last of these commands, as gdb does for its own.
- gdb's own commands still work. One that moves the process (`step`, `next`, `finish`, gdb's `continue` under
  another name) is followed by `resync()` and a redraw at the `c` level, so the screen never lies.
- After the program has exited, every stepping command raises `gdb.GdbError('The program has exited')`.
- Arguments are checked before anything runs: `gdb.GdbError(f'pybreak takes a line number, not {arg!r}')`.

### Scripted sessions

`--commands FILE` runs one command per line, prints each screen without clearing it, and exits.

- Blank lines and lines starting with `#` are skipped; a blank line does not repeat.
- Each screen is preceded by a line `spyc> COMMAND`, so the output reads like a session.
- If a command fails, its error is printed and SPyC exits with status 1.
- If the program exits first, the exit screen is printed and SPyC exits with status 0.
- Colors are off unless the output is a TTY.

## pystep

Runs to the next line of the script, following calls into script functions and returns from them.

1. Call `Tracker.next_instruction()` until the stop is at a new line:
   - the stop is in another frame than the previous stop (a call, a return, a generator resuming), or
   - its line, from [frames.md](frames.md#line-numbers), differs from the previous stop's line in the same frame.
2. Never stop on `RESUME`: it is the frame's entry, not a line of the user's code. Take one more instruction.
3. Lines are compared after the handler rule, so cleanup instructions with no line never count as a new line.

This is the rule `sys.monitoring` uses for LINE events *(3.15, `_Py_call_instrumentation_line` in
`Python/instrumentation.c`)*: an event only when the line differs from the previous instruction's. A loop on one
line (`while n: n -= 1`) is one step, as in pdb.

## opstep

Runs to the next instruction start in any script frame: one `Tracker.next_instruction()`. `RESUME` is shown.
From the `c` level, it runs the rest of the current instruction, and the C functions it is in, at full speed.

## C line steps

`cstep` and `cdive` move by machine instructions (`stepi`), never with gdb's `step`.

*(gdb 15.1, gcc -O0)* gdb's `step` into a function skips its prologue by analysis and puts a temporary breakpoint
after it. For a function whose body starts with a label that a later `goto` returns to, such as `_Py_dict_lookup`
(`start:` at `dictobject.c:1335`), gcc places a never-run `nop` (line 1361) right after the prologue, gdb puts the
breakpoint there, and the process runs to its end. Found in S6 on `STORE_NAME`; `stepi` has no such analysis.

One **C line step**:

1. Remember the newest C frame and its line.
2. `stepi` until one of these:
   - The interpreter's current frame or its `instr_ptr` changed: the step ends (see `cstep`).
   - The same C frame is at the start of a line-table entry for another line: the step ends there.
   - A new C frame was entered. If it has no line information (libc) or its file is under `Include/`, `finish` it and
     go on. Otherwise `stepi` past its entry line (the opening brace) and end there.
   - The C frame returned to its caller in the middle of a line: go on until a new line starts in the caller.
     If the caller is a header frame, `finish` it.

Measured in S6: about 0.4 ms per machine instruction. All of `BINARY_OP_ADD_INT` is 28 C line steps in 0.09 s;
all of `STORE_NAME`, through the dict lookup, is 125 steps in 0.33 s.

## cstep

Runs to the next C line of the current instruction, or of a C function below it.

1. `Tracker.suspend()`. Record `I`, the current frame's `instr_ptr`, and `F`, `tstate->current_frame`.
2. Take one C line step.
3. Look at where it stopped:
   - `tstate->current_frame` is not `F`: the instruction called or returned into Python code. `Tracker.resume()`
     and `next_instruction()`; the step ends at the bytecode level wherever the script runs next.
   - The current frame's `instr_ptr` is not `I`: the next instruction has started, and the process is on its
     prologue line, the same place an `opstep` stops (verified in S6). `resume()`; the step ends at the bytecode level.
   - The stop is in `generated_cases.c.h` on a line with no source line in the metadata (scaffolding), or on one
     whose source line is compiled out ([cases.md](cases.md#compiled-out-lines)), and `generated` is off:
     go back to 2.
   - Otherwise the step ends at the `c` level.
4. If the step ends at the `c` level, the watchpoints stay suspended. The next `opstep`, `pystep` or `continue`
   resumes them.

Header helpers (`PyStackRef_AsPyObjectBorrow`, `Py_INCREF`) are stepped over because they are one-line casts and
reference counts; `cdive` still finds a real function they call, such as a deallocator.

## cdive

Runs to the next C function the current instruction calls, in the order the C code calls them. Repeating it walks
through them one by one, depth first.

### CALL instructions

For an instruction of the `CALL` family, at its start, the callee is known before it runs. *(3.15)* The callable is
the value at `stack_pointer[-2 - oparg]` (verified in S5). Its C entry point:

| Callable type | Breakpoint on |
|---|---|
| `builtin_function_or_method` | `((PyCFunctionObject *)callable)->m_ml->ml_meth` |
| `method_descriptor` | `((PyMethodDescrObject *)callable)->d_method->ml_meth` |
| `type` | its `tp_vectorcall` when set, else its `tp_new` |
| `function` whose code is in the script | none: run `opstep`, which lands on the function's `RESUME` |
| `function` from elsewhere | none: raise `gdb.GdbError('CALL runs Python code here: use opstep to follow it')` |
| anything else | none: fall back to single-stepping below |

SPyC sets a temporary breakpoint on the address, suspends the tracker, continues, and lands on the function's first
line. If the next instruction starts first (the call failed before reaching the function), it stops there instead.
When the function is an Argument Clinic wrapper (file under `clinic/`), it steps on into the `*_impl` it calls.

Verified in S5: `len` lands on `builtin_len`, `list.sort` on `list_sort` (clinic wrapper) then `list_sort_impl`,
`math.sqrt` on `math_sqrt`, `range(3)` on `range_vectorcall`, `dict.get` on `dict_get`, `object()` on `object_new`.

### Other instructions

1. `Tracker.suspend()`. Record `I`, `F` and the gdb frame depth.
2. `stepi` until one of these:
   - A new C frame appears that is not plumbing (below): `stepi` past its entry line and land there, at the `c` level.
   - The current frame or its `instr_ptr` changes, as in `cstep`: the instruction ended without a C call to show.
     Resume the tracker, stop at the next instruction, and say `f'{opname} calls no C function'`.
   - 20,000 machine instructions pass (about 8 s): stop where the process is and say
     `'Stopped after 20000 instructions without a call'`.
3. A frame is **plumbing**, and stepping goes on through it, when:
   - its file is under `Include/` (header helpers), or under `clinic/` (argument parsing wrappers), or
   - its function is in `_PLUMBING`, a `Final[frozenset[str]]` in `stepping.py`. *(3.15)* From S5:
     `_Py_VectorCallInstrumentation_StackRefSteal`, `_Py_LoadAttr_StackRefSteal`, `check_periodics`,
     `_Py_LeaveRecursiveCallPy`, `PyObject_Vectorcall`, `_PyObject_VectorcallTstate`,
     `_PyObjectArray_FromStackRefArray`.
4. The specializer (`_Py_Specialize_*`) is a landing place, not plumbing: watching an instruction specialize is part
   of what SPyC teaches.

From inside a dived function, `cdive` continues the same search from where the process is, so it finds the next
function in call order, deeper or later.

Verified in S5 with gdb's `step` and again in S6 with `stepi` (0.01 to 0.13 s each): `LOAD_NAME` lands on `_PyEval_LoadName`, `STORE_NAME` on `PyDict_SetItem`,
`BUILD_LIST` on `_PyList_FromStackRefStealOnSuccess`, `BINARY_OP_MULTIPLY_INT` on `_PyCompactLong_Multiply`,
`LOAD_ATTR` on `_PyObject_GetAttrStackRef` or `_PyObject_GetMethodStackRef`, `UNPACK_SEQUENCE` on
`_PyEval_UnpackIterableStackRef`, an unspecialized `FOR_ITER` on `_Py_Specialize_ForIter`, and `IMPORT_NAME` on
`_PyEval_LazyImportName`. Without the callee rule, a `CALL` lands on the vectorcall dispatcher
(`cfunction_vectorcall_O`, `method_vectorcall_FASTCALL_KEYWORDS`) after about 425 instructions, which is why
`CALL` uses the rule above.

## pyreturn

Finishes the C functions below the eval loop and returns to the instruction's own C code in `bytecodes.c`.

- Run gdb's `finish` until the newest C frame is `_PyEval_EvalFrameDefault`. The step ends at the `c` level,
  on the line after the call.
- If a script frame starts on the way (a C function calls back into the script), the tracker stops there.
- At the eval loop already, it raises `gdb.GdbError('Already in the eval loop: use opstep to go on')`.

## continue and pybreak

As specified in [breakpoints.md](breakpoints.md). The step ends at the `python` level.

## Interface

```python
class Session:
    """
    A debugging session of one script.

    :param tracker: The tracker of the script.
    :param breakpoints: The script's breakpoints.
    :param reader: The frame reader that builds each state.
    """

    def start(self) -> DebuggerState: ...
    def pystep(self) -> DebuggerState: ...
    def opstep(self) -> DebuggerState: ...
    def cstep(self) -> DebuggerState: ...
    def cdive(self) -> DebuggerState: ...
    def pyreturn(self) -> DebuggerState: ...
    def cont(self) -> DebuggerState: ...
    def resync(self) -> DebuggerState: ...
```

Each method returns the state after the step, with `message` set when the step ended in an unusual way
([state-and-render.md](state-and-render.md#debuggerstate)). After the process exits, the state has `exit_status`
set and every method raises `gdb.GdbError('The program has exited')`.

## Examples

```
Example: pystep through a loop
  Given: tests/scripts/loop.py
    1 total = 0
    2 for i in range(3):
    3     total += i
    4 print(total)
  When: the session starts at line 1, then pystep 8 times
  Then the lines after each pystep are 2, 3, 2, 3, 2, 3, 2, 4
```

```
Example: pystep into and out of a function
  Given: 1 def add(a, b): / 2     return a + b / 3 x = add(1, 2) / 4 print(x)
  When: the session starts at line 1, then pystep 4 times
  Then the stops are: line 3 <module>, line 2 add, line 3 <module>, line 4 <module>
```

```
Example: opstep shows RESUME and specialization
  Given: tests/scripts/loop.py
  When: opstep until line 3 for the third time
  Then the instruction at BINARY_OP is BINARY_OP_ADD_INT and FOR_ITER is FOR_ITER_RANGE
  And in the add() script above, opstep from the CALL on line 3 stops at RESUME in add(), where pystep does not
```

```
Example: cdive on an add
  Given: tests/scripts/loop.py, at BINARY_OP_ADD_INT
  When: cdive
  Then the newest frame is _PyCompactLong_Add in Objects/longobject.c, at the c level
  When: pyreturn
  Then the newest frame is _PyEval_EvalFrameDefault, on a line of _BINARY_OP_ADD_INT in bytecodes.c
  When: opstep
  Then the instruction is STORE_NAME total, at the bytecode level
```

```
Example: cdive on a builtin call
  Given: n = len([1, 2, 3]), at CALL_LEN or CALL
  When: cdive
  Then the newest frame is builtin_len
```

```
Example: cdive with no C call
  Given: at LOAD_SMALL_INT
  When: cdive
  Then the state is at the next instruction and the message is "LOAD_SMALL_INT calls no C function"
```

```
Example: cstep to the end of an instruction
  Given: at STORE_NAME total, with generated off
  When: cstep until the level is bytecode
  Then every c-level stop is on a mapped line of _STORE_NAME or inside a C function below it
  And the last stop is at JUMP_BACKWARD, exactly where opstep would stop
```

```
Example: a function gdb's step runs away in
  Given: tests/scripts/loop.py, at STORE_NAME total, with a breakpoint-free run
  When: cstep until the level is bytecode
  Then one of the c-level stops is _Py_dict_lookup at dictobject.c:1336, and the process is still running
```

```
Example: scripted session
  Given: steps.txt with "pn", "on", "cd", "# a comment", "cr"
  When: spyc run --commands steps.txt tests/scripts/loop.py
  Then the output has the start screen, then four screens each after its "spyc> COMMAND" line,
  and the exit status is 0
```
