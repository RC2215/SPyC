# Breakpoints and continue

`rc_spyc/gdb/breakpoints.py`. `pybreak` and `continue`: run to a line of the script at native speed.

Rests on spikes S2 and S2b (see [README](README.md#spikes)).

## The problem

The [tracker](tracker.md) stops at every instruction of the script: about 0.45 ms each, so a million instructions take
about 7 minutes. `continue` must run the program at full speed and stop only at a breakpoint line.

## Mechanism

`sys.monitoring` LINE events, enabled **locally**, only on the code objects that hold a breakpoint, with a callback
that **disables every location that is not a breakpoint** the first time it is reached.

- *(3.15)* Returning `sys.monitoring.DISABLE` from a LINE callback removes the instrumentation at that location
  and restores the original instruction, which then specializes normally again. Measured in S2: after a run under
  local LINE events with every non-breakpoint line disabled, `FOR_ITER_RANGE` is specialized in the loop.
- So each non-breakpoint line costs one callback, once. A breakpoint line keeps its first instruction as
  `INSTRUMENTED_LINE`, which runs that one instruction in its generic form. The screen says so (below).
- Measured in S2: a breakpoint after a loop of 1,000,000 iterations was reached in 0.28 s; the same script runs in
  0.25 s without gdb.

### The agent

A small piece of Python, the **agent**, runs once in the debugged process. It is the only SPyC code that does.

- It is installed at start, while the tracker is stopped on the script's first `RESUME`: SPyC calls
  `Py_AddPendingCall` from gdb with `PyRun_SimpleString` and the agent's source. *(3.15)* `RESUME` checks the eval
  breaker right after its prologue, so the pending call runs before any line of the script. Verified in S2b: the
  first instructions of the script after the agent ran were `LOAD_CONST`, `MAKE_FUNCTION`, `STORE_NAME`, with no
  instrumentation.
- The agent's source is `exec`'d in a fresh namespace (`{'__name__': '_spyc'}`), so the script's `__main__` globals
  are untouched.
- It claims a free `sys.monitoring` tool id, trying 4 then 3 (0, 1, 2 and 5 are reserved for debuggers,
  coverage, profilers and optimizers). If neither is free it does nothing, and `pybreak` says breakpoints are
  unavailable.
- It creates a `bytearray` of 65,536 bytes, the **line map**: byte *n* is 1 when line *n* of the script has a
  breakpoint.
- It registers a LINE callback that returns `None` after calling `sys.audit('spyc.break', line)` when the code's
  `co_filename` is the script and the line map has the line, and returns `DISABLE` otherwise.
- It reports the line map's address to gdb with `sys.audit('spyc.ready', line_map)`. gdb catches it with a
  breakpoint on `sys_audit_impl` conditioned on `$_streq(event, "spyc.ready")`, reads `ob_bytes`, and deletes the
  breakpoint.
- The agent sets no events. Until the user sets a breakpoint, nothing in the interpreter is instrumented.

### Setting and clearing a breakpoint

`pybreak LINE` runs entirely from gdb, with the process stopped at an instruction start:

1. Find the code objects whose lines include `LINE`: the module code and the code objects nested in its
   `co_consts`, read from memory. The innermost one that contains the line is chosen.
   A line that has no instruction (blank, comment) moves to the next line that has one, and the screen says so.
2. Write 1 into the line map at `LINE`.
3. Call `_PyMonitoring_SetLocalEvents(code, tool, 1 << PY_MONITORING_EVENT_LINE)` from gdb on that code object.
   *(3.15)* `PY_MONITORING_EVENT_LINE` is 5 (`sys.monitoring.events.LINE == 32`). Verified in S2b: it returns 0
   and takes effect while the code runs.
4. If that code object had locations disabled earlier, call `monitoring_restart_events_impl` so the new line can fire.

Clearing writes 0 into the line map. When a code object has no breakpoints left, SPyC calls
`_PyMonitoring_SetLocalEvents(code, tool, 0)`, which removes all its instrumentation.

### Continue

1. Suspend the tracker (remove both watchpoints).
2. Enable a breakpoint on `sys_audit_impl` with the condition `$_streq(event, "spyc.break")`.
   It is enabled only during `continue`, so stepping through a breakpoint line never stops in the agent.
3. Continue the process.
4. On the stop, disable that breakpoint, call `Tracker.resync()`, and report the script frame. Its current
   instruction is the breakpoint line's first instruction, not yet run. The next `opstep` runs it.
5. If the process exits, report the exit status.

Without any breakpoint, `continue` runs to the end with no agent breakpoint and no watchpoints.

## What the user sees

- At a breakpoint line, the first instruction is `INSTRUMENTED_LINE`. The Bytecode pane shows the original
  instruction under it, read from the code's monitoring data, marked "breakpoint".
- Its explanation says that a breakpoint line runs its first instruction unspecialized, and why.
- After clearing all breakpoints in a code object, its instructions are restored and specialize again.

## Interface

```python
class Breakpoints:
    """
    The script's breakpoints and the agent that reports them.

    :param tracker: The tracker to suspend and resync around ``continue``.
    """

    def install_agent(self) -> None: ...
    def add(self, line: int) -> int: ...
    def remove(self, line: int) -> None: ...
    def lines(self) -> frozenset[int]: ...
    def run(self) -> Stop: ...
```

- `add()` returns the line the breakpoint was placed on, after moving past lines with no instruction.
- `run()` is `continue`. It raises `ProgramExited` when the process ends.

## Errors

| Situation | Error |
|---|---|
| The line is past the end of the script, or no code object has an instruction at or after it | `gdb.GdbError(f'Line {line} of {script} has no code')` |
| A breakpoint already exists there | `gdb.GdbError(f'A breakpoint at line {line} already exists')` |
| No free monitoring tool id | `gdb.GdbError('Breakpoints are unavailable: every sys.monitoring tool id is in use')` |
| The line is above 65,535 | `gdb.GdbError(f'Line {line} is beyond the last line SPyC supports (65535)')` |

## Limits

- Code created at run time with `exec` or `compile` has a different `co_filename` object and is not a breakpoint
  target. Lines of the script itself are always found.
- If the script uses `sys.audit` hooks, they also see the `spyc.ready` and `spyc.break` events.
- `continue` honours Ctrl-C: gdb stops the process wherever it is, and `resync()` finds the newest script frame.

## Examples

```
Example: continue past a long loop
  Given: tests/scripts/long_loop.py, the S2 target: work(1_000_000), then done = r on line 9
  And: pybreak 9
  When: continue
  Then the stop is at line 9 of <module>, in less than 5 seconds
```

```
Example: a breakpoint inside a loop body
  Given: tests/scripts/long_loop.py, work(10) on line 10
  And: pybreak 4 (total += i), pybreak 11 (print)
  When: continue, 11 times
  Then the first 10 stops are at line 4 of work, and the 11th at line 11 of <module>
  And the next continue reports that the program exited with status 0
```

```
Example: the agent leaves the script untouched
  Given: any script, after start
  Then the first 3 instructions of the script are LOAD_CONST, MAKE_FUNCTION, STORE_NAME
  And none is INSTRUMENTED_LINE
  And '_setup' is not in the script's globals
```

```
Example: specialization after a breakpoint run
  Given: a breakpoint on line 9 and continue past work(1_000_000)
  Then dis.get_instructions(work, adaptive=True) inside the debugged process shows FOR_ITER_RANGE
```

```
Example: blank line
  Given: line 6 is blank and line 8 is the next line with code
  When: pybreak 6
  Then the breakpoint is placed on line 8 and the screen says "Breakpoint moved to line 8"
```
