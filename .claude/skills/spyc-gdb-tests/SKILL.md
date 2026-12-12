---
name: "spyc-gdb-tests"
description: "Build the SPyC Docker image and run the gdb integration tests (pytest -m gdb) in it, and diagnose their failures. Use whenever a SPyC change touches rc_spyc/gdb/, the Dockerfile, the metadata generation or tests/scripts/, when a gdb test fails, or before saying a SPyC task is done, even if nobody mentions Docker."
---

# Run the SPyC gdb tests

The integration tests are the only proof that SPyC works on the real interpreter: they run scripts from
`tests/scripts/` under gdb and the debug CPython 3.15 build. Unit tests with hand-built states cannot catch a wrong
offset, a watchpoint that never fires or a `cdive` that lands in the eval loop. So for any change to the gdb side,
`CLAUDE.md` counts a gdb test as passed only when it really ran.

## 1. Build the image

The `Dockerfile` (roadmap task 2, spec: `docs/specs/packaging.md#docker-image`) installs SPyC from the build
context, so rebuild after every change to the package, or the tests run the old code:

```bash
docker build -t spyc-dev .
```

The first build compiles CPython and takes several minutes; later builds reuse the cached layers up to `COPY . `.
Run it in the background with a long timeout rather than in a sleep loop.

Before task 2 is merged there is no `Dockerfile`. Then say that the gdb tests could not run and why. Do not build
CPython on the host as a workaround: the tests must pass in the image users build.

## 2. Check the machine first

Tracing and hardware watchpoints depend on the machine, not on the code. A cloud VM or container host often hides
the CPU's debug registers, and then every tracker test fails for a reason no code change can fix. So check both
before the tests, with checks 8 and 9 of the `spyc check` table in `docs/specs/packaging.md`.

`spyc check` itself comes in v1.1 (`claude/spyc-check` in the roadmap). Until it exists, run the two checks by hand
in the image:

```bash
docker run --rm --cap-add=SYS_PTRACE --entrypoint gdb spyc-dev -q -nx -batch \
    -ex run --args /opt/cpython/bin/python3.15 -c pass
docker run --rm --cap-add=SYS_PTRACE --entrypoint gdb spyc-dev -q -nx -batch \
    -ex 'break Py_RunMain' -ex run -ex 'watch -l _PyRuntime._finalizing' -ex continue \
    --args /opt/cpython/bin/python3.15 -c pass
```

The first must end with the process exiting normally; the second must stop on the hardware watchpoint with its old
and new value. Once `spyc check` exists, run `docker run --rm --cap-add=SYS_PTRACE spyc-dev check` instead.
If either check fails, stop, report it with gdb's output, and do not change code to make the tests pass.

## 3. Run the tests

Run them exactly as the `gdb` job of `.github/workflows/tests.yaml` does, so a local pass means a CI pass.
Copy its `docker run` command rather than writing a new one: the image installs only SPyC's runtime package, so
how pytest gets into the container, which interpreter runs it and where the checkout is mounted are decided there.
Before task 2 adds that job, there is no agreed command: say that the gdb tests could not run.

Watch for two traps when running by hand:

- The image runs as uid 1000. With the checkout mounted at `/work`, pytest cannot write its cache there unless the
  container runs as the host user (`--user "$(id -u):$(id -g)"`) or pytest gets `-p no:cacheprovider`.
- With `/work` as the working directory, Python imports `rc_spyc` from the checkout, while gdb loads the copy
  installed in the image. Rebuilding the image after every change (step 1) keeps the two the same.

While fixing a failure, rerun only that test (`-k name` or `tests/test_x.py::test_y`), then the whole `-m gdb` set
once at the end.

Also run the real thing once, as the definition of done asks, once `--commands` exists (roadmap task 9):

```bash
docker run --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc-dev run --commands steps.txt tests/scripts/<script>.py
```

## 4. Read a failure

Integration tests fail in ways that look alike. Find which one it is before changing code:

| Symptom | Likely cause |
|---|---|
| gdb cannot start the process, `ptrace: Operation not permitted` | `--cap-add=SYS_PTRACE` missing, or the host forbids tracing (check 8) |
| `Permission denied` writing `.pytest_cache` or a file under `/work` | The container's uid 1000 does not own the mount: see step 3 |
| A watchpoint never fires, or `Could not insert hardware watchpoint` | No debug registers on this machine (check 9), or more than four watched locations at once |
| `No symbol "X" in current context` | The wrong frame is selected, or the name is an inline function or macro, not a symbol, at `-O0 -g3` |
| An instruction shows its specialized name where the test expects the generic one, or the reverse | Specialization: the spec's example states which form runs on which pass (spike S0) |
| The test passes locally but the image runs old code | The image was not rebuilt after the change |
| `ModuleNotFoundError` inside gdb | The module was imported from gdb's Python 3.12, which has no third-party packages: see the boundaries in `CLAUDE.md` |

To see what gdb did, rerun the failing script by hand in the image with `-v`, or open a shell in it
(`--entrypoint bash -it`) and run the spike-style command from `docs/specs/README.md`. When the cause is a fact about
CPython rather than about SPyC, use the spyc-cpython-check skill to settle it instead of guessing.

## 5. Report

Say exactly what ran: how many gdb tests passed, failed and did not run, and the result of checks 8 and 9.
A skipped, deselected or unrun gdb test is not a pass. Name every test that failed, with its first error line.
