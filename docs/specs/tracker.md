# Tracker

`rc_spyc/gdb/tracker.py`. Stops the debugged process at the start of each bytecode instruction of the script,
in whichever script frame is running, without changing what the interpreter does.

Rests on spikes S0, S1, S3 and S7 (see [README](README.md#spikes)), and on the experiments of the second design review
(`track_aw.py`, `track_spec.py`, `startprev.py` in the project's `spyc/review/design-review-experiments/`).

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
narrow way that keeps specialization, for `pycontinue` and the `pystep` fast-forward only.

## Mechanism

Two hardware watchpoints, both on memory the interpreter touches anyway:

| Watchpoint | Address | Fires when | Condition (evaluated by gdb, no Python) |
|---|---|---|---|
| **Instruction** | `&frame->instr_ptr` of the current script frame, an **access** watchpoint (`gdb.WP_ACCESS`) | That frame starts an instruction, and other reads and writes of the field (below) | none |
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
   comparison with a normalized path would never match. This happens only during interpreter startup: 484 hits,
   under 1 s, measured in the second review.
3. It deletes the breakpoint, records `TS` and `FILENAME` (the address of that frame's `co_filename` object), sets
   both watchpoints, and continues to the first instruction start, the module's `RESUME`.

*(3.15)* At the breakpoint (`ceval.c:1277`) the module frame is not linked yet: `ceval.c:1333-1335` set its
`previous` and `tstate->current_frame` after it. So `$spyc_left` cannot be taken here; it is refreshed at every stop
(see [Frame changes](#frame-changes)).

### Why an access watchpoint

gdb does not report a write that leaves the value unchanged, and several instruction starts write the value the
field already holds: a function's first instruction (frame setup already points `instr_ptr` at it), a generator's
`RESUME` after a `YIELD_VALUE` and its `POP_TOP` on the first resume, the `END_FOR` a generator returns onto
(`FOR_ITER_GEN` sets `return_offset` to it, bytecodes.c:4114), and `while True: pass`, one `JUMP_BACKWARD` that
jumps to itself. A write watchpoint misses all of them; the last one makes `pystep` hang with no stop.
An access watchpoint fires on every read and write of the field, and the prologue-line filter below keeps only
instruction starts. Measured in the second review on a script with calls, generators and a callback: every
`RESUME` and the generator's `POP_TOP` reported at their own prologue lines, `while True: pass` stopping on each
iteration, and 191 stops instead of 152 (+26%), the extra ones being reads that the filter drops.

### Instruction starts

The instruction watchpoint also fires on accesses that do not start an instruction: reads of `instr_ptr`, a
generator saving its resume point on `YIELD_VALUE`, `RETURN_GENERATOR` moving `instr_ptr` forward, and frame setup.
The tracker tells them apart by where the access happened:

- *(3.15)* Every instruction body in `Python/generated_cases.c.h` begins with `frame->instr_ptr = next_instr;`
  followed by `next_instr += N;`. gdb reports a watchpoint stop on the statement after the write.
  The only exceptions, `END_FOR` and `INSTRUMENTED_END_FOR`, are `no_save_ip` and give no stop (see
  [cases.md](cases.md#prologue-lines)).
- A stop is an **instruction start** only if the PC's line is the line right after one of these prologue writes.
  The set of those line numbers comes from the cases metadata ([cases.md](cases.md#prologue-lines)).
- Any other stop of the instruction watchpoint is ignored and the tracker continues.

Validated in S1: all 195 instruction starts in the sample were reported at a `next_instr += N;` line, and the four
other kinds of writes were at other lines (`YIELD_VALUE` save at `generated_cases.c.h:13007`, frame entry in
`ceval.c:1336`, and so on).

### Re-dispatch

An instruction that rewrites itself and runs again gives two stops at the same address: a specializing instruction
(`GET_ITER` becoming `GET_ITER_SELF` through `DISPATCH_SAME_OPARG`), and `INSTRUMENTED_LINE` running the original
instruction at a breakpoint line. The second stop has `Stop.reason` set to `'redispatch'`, and the screen says
`GET_ITER specialized itself into GET_ITER_SELF and runs again`. A stop is a re-dispatch when it is in the same frame
and at the same address as the previous stop, and the opcode there changed in between or was `INSTRUMENTED_LINE`.
A loop of one instruction (`while True: pass`) keeps the same opcode, so each iteration is an ordinary stop.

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
- **The watched frame is an address and a code object.** At every stop in the watched frame, of either
  watchpoint, the tracker refreshes `$spyc_left` from the frame's `previous`, so that the module frame, linked only
  after the start breakpoint, is left like any other. At each instruction stop it also checks that
  `tstate->current_frame` is the watched address and that its `f_executable` is still the watched code object, and
  ignores the stop otherwise: a reused address is never trusted.
  Found in the second review: without the refresh, after the module's `RETURN_VALUE`, 28 instructions of
  `threading._shutdown` were reported as lines 1704 to 1721 of a two-line script that imports `threading`.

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

    :param script: Path of the script, as the user gave it.
    :param cases: The bytecode metadata of the build.
    :param progress: Called about once a second while a command runs, with the number of stops so far, so that
        ``commands.py`` can print a progress line. The tracker itself never prints.
    """

    def start(self) -> Stop: ...
    def next_instruction(self, scope: Scope = 'any') -> Stop: ...
    def narrow(self, frame: int) -> None: ...
    def widen(self) -> None: ...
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
    reason: StopReason  # 'instruction', 'redispatch', 'breakpoint' or 'resync'


class ProgramExited(SpycException):
    status: int
```

- `start()` runs the program to the script's first instruction.
- `next_instruction()` continues to the next instruction start in any script frame. It raises `ProgramExited` when
  the process ends. `Scope` is `Literal['any', 'here', 'out']`: `'here'` stops only in the watched frame `F` or in
  `P`, the newest script frame older than it, for `pynext`; `'out'` stops only in `P`, for `pyfinish`. Both narrow
  the frame watchpoint's condition to those addresses, so deeper frames run without stops.
- `narrow(frame)` and `widen()` narrow the frame watchpoint to script frames other than `frame` and back, for the
  `pystep` fast-forward.
- `suspend()` and `resume()` remove and restore the watchpoints, for `cstep`, `cdive` and `pycontinue`, which move
  the process by other means.
- `resync()` rebuilds the watchpoints from the process as it is: it walks `tstate->current_frame` back to the newest
  script frame. It is used after `pycontinue`, after a C-level command or a gdb command, and after Ctrl-C. It returns `None` when no
  script frame is on the stack; the session then runs `next_instruction()` to the next script instruction.
- Only the main thread is followed: `TS` is the main thread's state. A thread started by the script runs without
  stops, and a breakpoint hit in it is ignored.
- The tracker never prints and never formats: it returns addresses and numbers. [frames.md](frames.md) turns them into
  locations and values.

## Errors

| Situation | Error |
|---|---|
| No hardware watchpoint (no debug registers, as in some VMs and emulators) | `SpycException('Hardware watchpoints are not available on this machine')` |
| The script never starts (syntax error, missing file) | `ProgramExited` with the interpreter's exit status; its stderr goes to the Output pane |
| The user presses Ctrl-C while the tracker is running | The command stops, `resync()` runs, and the screen shows where the program is |

## Performance

| Case | Cost |
|---|---|
| One instruction start in the script | 0.45 ms in S1; 0.71 ms in the second review (14,011 stops in 10.2 s) |
| One frame change in non-script code | 0.2 ms in S1; 0.33 ms in the second review |
| Non-script code with no frame changes (C calls, builtins) | nothing |
| `import` statements | nothing |
| `importlib.import_module()` and lazy imports | 0.2 to 0.33 ms per frame change |
| `squares = [x * x for x in range(2000)]`, one `pystep`, instruction by instruction | 12,016 stops, 8.5 s (comprehensions are inlined since 3.12, so every iteration runs in the script frame) |
| `statistics.mean()` of 2,000 items, one `pystep` | about 4,050 frame changes, 1.3 s |

**Budget:** a stepping command should end within 2 s on the test scripts. Two measures keep it there:
- `pystep` fast-forwards a line that runs many instructions ([stepping.md](stepping.md#pystep)).
- A spike early in the roadmap tests replacing the frame watchpoint with *local* `sys.monitoring` PY_START,
  PY_RESUME, PY_RETURN, PY_YIELD and PY_UNWIND events on the script's code objects, delivered through the
  breakpoint agent. None of them touches a specializable instruction except `RESUME`. If it holds, library code
  runs at native speed and the frame-change cost above disappears.

While a command runs for more than one second, the `progress` callback lets `commands.py` print a one-line progress
message, and Ctrl-C stops the command. Performance examples assert counts, not times, so they hold on a slow CI
runner.

## Examples

Script `tests/scripts/tracker.py`, the spike S1 target: `add`, `json.dumps`, a generator summed with `sum`,
`sorted` with a `lambda` key, a class with `__init__` and `__add__`, and an exception caught one frame up.

```
Example: instruction sequence across a generator
  Given: total = sum(gen(3)), gen yields i * 2 for i in range(3)
  Then the stops in gen show, in order, on its third resume:
    RESUME_CHECK, POP_TOP, JUMP_BACKWARD_NO_JIT, FOR_ITER_RANGE, STORE_FAST, LOAD_FAST_BORROW,
    LOAD_SMALL_INT, BINARY_OP_MULTIPLY_INT, YIELD_VALUE
  And on its first resume the stops begin POP_TOP, RESUME
  And on its second resume, the same positions show JUMP_BACKWARD, FOR_ITER and BINARY_OP (not yet specialized)
  And no stop shows RETURN_GENERATOR
```

```
Example: the script ends after importing threading
  Given: "import threading" / "x = 1"
  Then the last stop is RETURN_VALUE in <module>, and the next next_instruction() raises ProgramExited
  And no stop is in threading.py
```

```
Example: a loop of one instruction
  Given: "x = 1" / "while True: pass"
  Then opstep stops at JUMP_BACKWARD on line 2 again and again, once per iteration
```

```
Example: a function's first instruction
  Given: "def add(a, b): return a + b" / "x = add(1, 2)"
  When: opstep from CALL
  Then the next stop is RESUME in add, at RESUME's prologue line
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
  Given: gdb falls back to a software watchpoint (simulated with "set can-use-hw-watchpoints 0")
  Then start() raises SpycException('Hardware watchpoints are not available on this machine')
  (gdb never refuses: it silently creates a software watchpoint, which single-steps the whole program. The tracker
  sets "can-use-hw-watchpoints 1" and checks that each new watchpoint's type is BP_HARDWARE_WATCHPOINT or
  BP_ACCESS_WATCHPOINT.)
```
