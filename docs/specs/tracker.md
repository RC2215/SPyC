# Tracker

`rc_spyc/gdb/tracker.py`. Stops the debugged process at the start of each bytecode instruction of the script,
in whichever script frame is running, without changing what the interpreter does.

Rests on spikes S0, S1, S3 and S7 (see [README](README.md#spikes)).

## Why not `sys.monitoring`

*(3.15)* `Python/instrumentation.c` stores the original opcode of an instrumented instruction in its
deoptimized form (`_PyOpcode_Deopt`, lines 791 and 819). With LINE events, the first instruction of every line
runs generic: a `for` loop shows `FOR_ITER`, never `FOR_ITER_RANGE`. With INSTRUCTION events, nothing is specialized.
Measured in S0 on the same function:

| Events | Instructions seen with `dis.get_instructions(f, adaptive=True)` |
|---|---|
| none | `FOR_ITER_RANGE`, `LOAD_FAST_BORROW_LOAD_FAST_BORROW`, `BINARY_OP_ADD_INT`, `CALL_BUILTIN_CLASS`, ... |
| LINE | `INSTRUMENTED_LINE` at every line start, `BINARY_OP_ADD_INT` and `CALL_BUILTIN_CLASS` elsewhere |
| INSTRUCTION | `INSTRUMENTED_INSTRUCTION` everywhere |

The tracker therefore uses hardware watchpoints only. [breakpoints.md](breakpoints.md) uses local LINE events in a
narrow way that keeps specialization, for `continue` only.

## Mechanism

Two hardware watchpoints, both on memory the interpreter writes anyway:

| Watchpoint | Address | Fires when | Condition (evaluated by gdb, no Python) |
|---|---|---|---|
| **Instruction** | `&frame->instr_ptr` of the current script frame | That frame starts an instruction, and a few other writes (below) | none |
| **Frame** | `&tstate->current_frame` | Any Python frame is pushed or popped, a generator resumes or yields, an exception unwinds | The new current frame runs code of the script, or it is `$spyc_left`, the frame the watched frame returns to |

*(3.15)* Every frame change writes `tstate->current_frame`: `ceval_macros.h:227` (`DISPATCH_INLINED`), and
`bytecodes.c` lines 1548, 1583, 1869, 4636, 5856, 6555 and 6560, plus `ceval.c` lines 1335, 1396 and 1401.

The frame condition compares one pointer. All code objects compiled from one file share one `co_filename` object
(checked in S1 for module, nested functions, methods and lambdas), so the condition is:

```c
*(_PyInterpreterFrame **)TS != 0
&& ((PyObject *)((*(_PyInterpreterFrame **)TS)->f_executable.bits & ~3))->ob_type == &PyCode_Type
&& ((PyCodeObject *)((*(_PyInterpreterFrame **)TS)->f_executable.bits & ~3))->co_filename == (PyObject *)FILENAME
```

where `TS` is the address of `tstate->current_frame` and `FILENAME` the address of the script's filename object,
both captured at start. The condition adds `|| *(_PyInterpreterFrame **)TS == $spyc_left`, where the gdb
convenience variable `$spyc_left` holds the watched frame's `previous`, so that leaving the script is seen too
(see [Frame changes](#frame-changes)). Cost measured in S1: about 0.2 ms per frame change whose condition is false.

### Start

1. gdb runs the debug CPython on the script with a breakpoint on `_PyEval_EvalFrameDefault`.
2. At each hit, the tracker reads the entered frame's `co_filename` with `libpython.py` and continues until it names
   the script, compared with `os.path.samefile`. *(3.15)* `co_filename` is the path as the user typed it, joined to
   the working directory, neither normalized nor resolved (`./x/../x/s.py` and symlinks stay as typed), so a string
   comparison with a normalized path would never match. This happens only during interpreter startup (a few dozen
   hits).
3. It deletes the breakpoint, records `TS` and `FILENAME` (the address of that frame's `co_filename` object), sets
   both watchpoints, and reports an entry stop at the frame's first instruction, `RESUME`
   (see [Entry stops](#entry-stops)).

### Instruction starts

The instruction watchpoint also fires on writes that do not start an instruction: a generator saving its resume
point on `YIELD_VALUE`, `RETURN_GENERATOR` moving `instr_ptr` forward, and frame setup. The tracker tells them apart
by where the write happened:

- *(3.15)* Every instruction body in `Python/generated_cases.c.h` begins with `frame->instr_ptr = next_instr;`
  followed by `next_instr += N;`. gdb reports a watchpoint stop on the statement after the write.
  The only exceptions, `END_FOR` and `INSTRUMENTED_END_FOR`, are skipped by `FOR_ITER` (see
  [cases.md](cases.md#prologue-lines)).
- A stop is an **instruction start** only if the PC's line is the line right after one of these prologue writes.
  The set of those line numbers comes from the cases metadata ([cases.md](cases.md#prologue-lines)).
- Any other stop of the instruction watchpoint is ignored and the tracker continues.

Validated in S1: all 195 instruction starts in the sample were reported at a `next_instr += N;` line, and the four
other kinds of writes were at other lines (`YIELD_VALUE` save at `generated_cases.c.h:13007`, frame entry in
`ceval.c:1336`, and so on).

### Entry stops

*(3.15)* Setting up a frame already points `instr_ptr` at its first instruction, so that instruction's prologue write
stores the same value, and gdb does not report a write that leaves the value unchanged (measured in S7: a function
`add` is first seen at `LOAD_FAST_BORROW_LOAD_FAST_BORROW`, never at `RESUME`). The same holds for a generator
being resumed: its saved `instr_ptr` already points at the `RESUME` after the `YIELD_VALUE`. The tracker therefore
reports an **entry stop** when it moves to a frame whose `instr_ptr` is at offset 0 or at an instruction of the
`RESUME` family (`RESUME`, `RESUME_CHECK` and their instrumented forms): the stop shows that instruction as the next to
run, with `Stop.entry` set. A frame returned to after a call never qualifies: its `instr_ptr` is at the `CALL`. The process is still in the calling instruction's C code at that moment;
a C-level command from an entry stop first runs, with a temporary breakpoint, to the prologue line of the instruction
at `instr_ptr` in that frame ([stepping.md](stepping.md)).

The same unchanged-value rule means that an instruction that re-dispatches itself (a specializing instruction's
`DISPATCH_SAME_OPARG`, or `INSTRUMENTED_LINE` running the original instruction) gives one stop, not two.

### Frame changes

When the frame watchpoint fires:

- If the new current frame is the one being watched, nothing changes: a call made by the frame returned to it.
- If it runs script code, the tracker moves the instruction watchpoint to the new frame's `instr_ptr` and sets
  `$spyc_left` to the new frame's `previous`. It deletes the old watchpoint first: the x86 CPU has four debug
  registers, and the tracker never uses more than two.
- If it is `$spyc_left` and does not run script code, the watched frame has returned or unwound into library code.
  The tracker deletes the instruction watchpoint and sets `$spyc_left` to 0. The next stop comes from the frame
  watchpoint, when script code runs again.
- **Generator creation:** *(3.15)* calling a generator function pushes a frame whose first instruction is
  `RETURN_GENERATOR`, which copies the frame into the generator object and pops it. If the new frame's code has
  `CO_GENERATOR`, `CO_COROUTINE` or `CO_ASYNC_GENERATOR` set and its `instr_ptr` is at offset 0, the tracker does not
  stop there. The generator's own frame is reached later, when it is resumed, through the frame watchpoint.
- **Leaving the script:** when the watched frame calls non-script code, the frame condition is false for every frame
  of that code, so it runs without stops. When that code calls back into the script (`sorted(key=...)`,
  `__add__`, `__init__`), the frame watchpoint fires in the callback.
- **Frame freed:** a frame's memory is reused after it returns, often by the very next call. An instruction
  watchpoint left on a returned frame would fire for whatever frame takes its place, which is why the tracker deletes
  it as soon as the watched frame is left for library code (above). Verified in S7: a script function called back by
  `lib.run()`, which then calls `lib.other()` at the same address, gives no stop in `lib.py`; without
  `$spyc_left`, every instruction of `run` after the callback was reported as the script's.
- **Every stop is checked:** at each instruction stop the tracker also checks that `tstate->current_frame` is the
  watched frame, and ignores the stop otherwise.

### Imports

`IMPORT_NAME` and `IMPORT_FROM` run module code that is never the script. During these two instructions the frame
watchpoint is disabled, so a large import costs nothing. It is re-enabled at the next instruction start.

If the import raises, the importing frame may unwind without another instruction start. So while the frame
watchpoint is disabled, a breakpoint on the eval loop's `exception_unwind` label (its line comes from the metadata's
`labels`) with the condition `frame == F`, where `F` is the importing frame, re-enables it and lets the tracker
follow the exception.

Other imports are not covered and cost 0.2 ms per frame change: `importlib.import_module()` and `__import__()`
called from the script (about 45,000 frame changes, so about 9 s, for `asyncio`), and *(3.15)* lazy imports
(`lazy import x`), which run the import inside the `LOAD_NAME` or `LOAD_GLOBAL` that first uses the name.

## Interface

```python
class Tracker:
    """
    The interpreter's current instruction.

    :param script: Absolute path of the script, as the interpreter sees it.
    :param cases: The bytecode metadata of the build.
    """

    def start(self) -> Stop: ...
    def next_instruction(self) -> Stop: ...
    def suspend(self) -> None: ...
    def resume(self) -> None: ...
    def resync(self) -> Stop | None: ...


@dataclass(frozen=True)
class Stop:
    frame: int          # address of the current _PyInterpreterFrame
    instr_ptr: int      # address of the current instruction
    opcode: int
    oparg: int
    new_frame: bool     # True on the first stop in a frame the tracker just moved to
    entry: bool         # an entry stop: the instruction is the frame's first and has not started


class ProgramExited(SpycException):
    status: int
```

- `start()` runs the program to the script's first instruction.
- `next_instruction()` continues to the next instruction start in any script frame. It raises `ProgramExited` when
  the process ends.
- `suspend()` and `resume()` remove and restore the watchpoints, for `cstep`, `cdive` and `continue`, which move the
  process by other means.
- `resync()` rebuilds the watchpoints from the process as it is: it walks `tstate->current_frame` back to the newest
  script frame. It is used after `continue`, after a C-level command, and after Ctrl-C. It returns `None` when no
  script frame is on the stack; the session then runs `next_instruction()` to the next script instruction.
- Only the main thread is followed: `TS` is the main thread's state. A thread started by the script runs without
  stops, and a breakpoint hit in it is ignored.
- The tracker never prints and never formats: it returns addresses and numbers. [frames.md](frames.md) turns them into
  locations and values.

## Errors

| Situation | Error |
|---|---|
| gdb cannot set a hardware watchpoint (no debug registers, as in some VMs and emulators) | `SpycException('Hardware watchpoints are not available on this machine')` |
| The script never starts (syntax error, missing file) | `ProgramExited` with the interpreter's exit status; its stderr goes to the Output pane |
| The user presses Ctrl-C while the tracker is running | The command stops, `resync()` runs, and the screen shows where the program is |

## Performance

| Case | Cost |
|---|---|
| One instruction start in the script | about 0.45 ms (measured, 2,128 instructions in 0.93 s) |
| One frame change in non-script code | about 0.2 ms (measured, 9,540 changes in about 2 s) |
| Non-script code with no frame changes (C calls, builtins) | nothing |
| `import` statements | nothing |
| `importlib.import_module()` and lazy imports | 0.2 ms per frame change |

A line that calls a large pure-Python library pays 0.2 ms per Python frame change inside it. While a command runs for
more than one second, the screen shows a one-line progress message, and Ctrl-C stops it.

## Examples

Script `tests/scripts/tracker.py`, the spike S1 target: `add`, `json.dumps`, a generator summed with `sum`,
`sorted` with a `lambda` key, a class with `__init__` and `__add__`, and an exception caught one frame up.

```
Example: instruction sequence across a generator
  Given: total = sum(gen(3)), gen yields i * 2 for i in range(3)
  Then the stops in gen show, in order, on its third resume:
    RESUME_CHECK (entry), POP_TOP, JUMP_BACKWARD_NO_JIT, FOR_ITER_RANGE, STORE_FAST, LOAD_FAST_BORROW,
    LOAD_SMALL_INT, BINARY_OP_MULTIPLY_INT, YIELD_VALUE
  And on its second resume, the same positions show JUMP_BACKWARD, FOR_ITER and BINARY_OP (not yet specialized)
  And no stop shows RETURN_GENERATOR
  (Measured in S7, without the entry stop and the prologue-line filter, which this example adds.)
```

```
Example: callbacks from C
  Given: keys = sorted([3, 1, 2], key=lambda k: -k)
  Then the tracker stops three times in <lambda> (LOAD_FAST_BORROW, UNARY_NEGATIVE, RETURN_VALUE each)
  And never in C code of sorted
```

```
Example: no stops in library code
  Given: s = json.dumps({'a': [1, 2, 3]})
  Then every stop between the line's first instruction and STORE_NAME s is in <module>
```

```
Example: exception unwinding
  Given: try: boom() / except ValueError: caught = True, boom raises
  Then after RAISE_VARARGS in boom, the next stop is PUSH_EXC_INFO in <module>
```

```
Example: hardware watchpoints missing
  Given: gdb refuses `watch -l` with a hardware watchpoint error
  Then start() raises SpycException('Hardware watchpoints are not available on this machine')
```
