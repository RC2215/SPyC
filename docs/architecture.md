# Architecture map

The modules of SPyC and how data flows between them, from the launcher through gdb to the screen. The design is in
[design.md](design.md#architecture), the module layout in [packaging.md](specs/packaging.md#repository-layout),
and each part in its spec.

```mermaid
flowchart TB
    subgraph launcher["Launcher: any Python >= 3.10"]
        cli["cli.py<br/>spyc run"]
        cache["_cases_cache.py<br/>load_cases()"]
        gen["_cases_gen.py<br/>run by the target CPython"]
    end

    meta[("cases-HASH.json<br/>bytecode metadata")]
    session[("session.json")]

    subgraph gdbproc["gdb's embedded Python: rc_spyc.gdb"]
        init["__init__.py<br/>main()"]
        commands["commands.py<br/>gdb commands, the only printer"]
        stepping["stepping.py<br/>Session: pystep, opstep, cdive, ..."]
        tracker["tracker.py<br/>watchpoints, Stop"]
        breakpoints["breakpoints.py<br/>agent, pybreak, pycontinue"]
        frames["frames.py<br/>location, value stack, call stack"]
        cases["cases.py<br/>names, stack effects, C line map"]
        state["state.py<br/>DebuggerState"]
        explain["explain.py<br/>explanations.json"]
        render["render.py<br/>panes and layout"]
    end

    subgraph target["Debugged CPython 3.15"]
        script["the user's script"]
        agent["breakpoint agent<br/>sys.monitoring tool"]
    end

    output[("output file<br/>pty reader process")]
    screen(["the screen"])

    cli --> cache
    cache -- "runs" --> gen
    gen -- "writes" --> meta
    cli -- "writes" --> session
    cli -- "exec gdb" --> init
    init -- "reads" --> session
    init -- "registers" --> commands
    cases -- "loads" --> meta

    commands -- "calls" --> stepping
    stepping --> tracker
    stepping --> breakpoints
    tracker -- "hardware watchpoints, ptrace" --> script
    breakpoints -- "injects, audit events" --> agent
    tracker -- "Stop" --> stepping
    stepping -- "Stop" --> frames
    frames -- "reads memory via gdb and libpython.py" --> script
    frames -- "uses" --> cases
    frames -- "builds" --> state
    script -- "prints" --> output
    output --> state
    state -- "DebuggerState" --> render
    explain -- "texts" --> render
    render -- "text" --> commands
    commands -- "prints" --> screen
```

## The flow of one command

1. **Launcher.** `spyc run` finds or generates the bytecode metadata with the target CPython, writes
   `session.json`, opens the pty for the script's output, and replaces itself with gdb.
2. **Setup.** `rc_spyc.gdb.main()` loads the metadata into `Cases`, starts the tracker and the breakpoint agent,
   and registers the commands.
3. **Step.** A command such as `opstep` calls the `Session` in `stepping.py`, which moves the process with the
   tracker's watchpoints (or the agent, for breakpoints and the `pystep` fast-forward) until it returns a `Stop`.
4. **Read.** `frames.py` reads the interpreter's memory at that stop: the Python location, the instructions of the
   line, the value stack with each `_PyStackRef` decoded and labeled from the stack effects in `Cases`, the locals
   and the mixed call stack. With the output file, it makes a `DebuggerState`.
5. **Draw.** `render.py` turns the state into text, with the explanations from `explain.py`. Only `commands.py`
   prints it.

## Boundaries

- Only `commands.py`, `stepping.py`, `tracker.py`, `breakpoints.py`, `frames.py` and `__init__.py` (inside `main()`)
  import `gdb`. `cases.py`, `state.py`, `render.py` and `explain.py` do not, so they are unit-tested without gdb.
- The launcher side uses the stdlib only. `_cases_gen.py` runs in the target CPython, not in gdb.
- Nothing of SPyC runs in the debugged CPython except the breakpoint agent.
- Dependencies point inward: the renderer depends on `DebuggerState`, never the reverse.
