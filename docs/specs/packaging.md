# Packaging

The launcher (`rc_spyc/cli.py`), `spyc check`, the Docker image, the tests' layout, CI and publishing.

## Launcher

`rc_spyc/cli.py`, argparse, stdlib only, any Python >= 3.10. Entry point `spyc = "rc_spyc.cli:main"`.

```
spyc run [--python PATH] [--cpython-src DIR] [--commands FILE] [--break LINE]... [-v] SCRIPT [ARGS...]
spyc run [--python PATH] [--cpython-src DIR] [--commands FILE] [--break LINE]... [-v] -c CODE [ARGS...]
spyc check [--python PATH] [--cpython-src DIR] [-v]
spyc --version
```

`spyc --version` prints `spyc X.Y.Z`, read with `importlib.metadata` only when the option is given.

| Option | Default | Meaning |
|---|---|---|
| `--python` | `$SPYC_PYTHON` | The debug CPython. Required outside the Docker image |
| `--cpython-src` | `$SPYC_CPYTHON_SRC`, else the target's `sysconfig` `abs_srcdir` | Its source tree |
| `-c` | none | Run `CODE` instead of a script, as `python -c` does. Exclusive with `SCRIPT` |
| `--commands` | none | Run a scripted session ([stepping.md](stepping.md#scripted-sessions)) |
| `--break` | none | A line to start at; repeatable. Must be a positive integer, checked here ([stepping.md](stepping.md#start)) |
| `-v` | off | Log to stderr; `-vv` adds gdb's own messages |

### spyc run

1. Check that `SCRIPT` exists, and resolve `--python` and `--cpython-src`. With `-c`, `CODE` is written in UTF-8 to
   `code.py` in the session's temporary directory (step 5) and that file is the script. Everything after that is the
   same: line numbers, breakpoints and the panes refer to the lines of `CODE`, and the Python pane names it
   `<string>`. Unlike `python -c`, `sys.argv[0]` is that file's path, not `'-c'`; the README says so.
2. Ask the target about itself: run `PYTHON -I -c CODE`, where `CODE` prints, as JSON, `sys.version_info`,
   `sys.executable` and the `sysconfig` values `abs_srcdir`, `CONFIG_ARGS`, `CFLAGS`, `Py_DEBUG`,
   `Py_GIL_DISABLED` and `_Py_TAIL_CALL_INTERP`.
3. Check the version against `SUPPORTED_CPYTHON: Final = (3, 15)`, and the build as `spyc check` does
   (the checks marked *run* below). The first failure raises `SpycException` with its fix.
4. Get the metadata file with `_cases_cache.load_cases()` ([cases.md](cases.md#generation)), generating it if
   needed.
5. Create the session's private temporary directory. Open a pseudo-terminal for the script and fork the reader
   process that copies it to `output.txt` there ([stepping.md](stepping.md#start)); the reader removes the directory
   when the pty closes, so nothing is left behind after `execvp`.
6. Write the session's parameters to `session.json` in that directory: the script, its arguments, the pty's name,
   the output file, the metadata path, the source dir, the commands file, the `--break` lines, the verbosity.
7. Replace itself with gdb (`os.execvp`):
   ```
   gdb -q -nx -iex "set auto-load off"
       -x SRC/Tools/gdb/libpython.py
       -ex "python import sys; sys.path.insert(0, PACKAGE_PARENT)"
       -ex "python import rc_spyc.gdb; rc_spyc.gdb.main(SESSION_JSON)"
       --args PYTHON SCRIPT ARGS...
   ```
   `PACKAGE_PARENT` is a directory in the session's temporary directory holding only a symlink `rc_spyc` to the
   installed package, so gdb's own Python imports the same files without seeing the rest of the launcher's
   site-packages.
   The gdb side uses only the stdlib, `gdb`, `libpython.py` and, if gdb's Python has it, Pygments.

A `SpycException` becomes `spyc: MESSAGE` on stderr and exit status 2. With `--commands`, SPyC's exit status is the
one [stepping.md](stepping.md#scripted-sessions) gives.

### spyc check

One line per check, `ok` or `fail` (or `warn`), then an indented `fix:` line for each failure. Exit status 0 when
nothing failed, 1 otherwise.

| # | Check | How | Fix given | Also in `run` |
|---|---|---|---|---|
| 1 | The debug CPython runs | `PYTHON -I -c CODE` | Pass `--python` or set `SPYC_PYTHON` | yes |
| 2 | It is CPython 3.15 | `sys.version_info[:2]` | Use the SPyC release that matches your CPython (README table) | yes |
| 3 | Built with `-O0` and `-g` | the last `-O` and `-g` flags in `CFLAGS` | Configure with `CFLAGS="-O0 -g3"` | yes |
| 4 | Default build: not free-threaded, not tail-calling, no JIT | `Py_GIL_DISABLED`, `_Py_TAIL_CALL_INTERP`, `--enable-experimental-jit` in `CONFIG_ARGS` | Configure without them | yes |
| 5 | The source tree is there and matches | `Python/bytecodes.c`, `Python/generated_cases.c.h`, `Tools/gdb/libpython.py` exist | Pass `--cpython-src` | yes |
| 6 | gdb 15 or later | `gdb --version` | Install gdb 15 (Ubuntu 24.04 has it) | yes |
| 7 | gdb's Python is 3.10 or later | `gdb -batch -ex "python import sys; print(sys.version_info[:2])"` | Use a gdb built with Python >= 3.10 | yes |
| 8 | Tracing is allowed | gdb runs `PYTHON -c pass` to its end | In Docker, add `--cap-add=SYS_PTRACE`; elsewhere, check `/proc/sys/kernel/yama/ptrace_scope` | no: in `run`, gdb's failure to start the process becomes `SpycException('gdb cannot trace the program: in Docker, add --cap-add=SYS_PTRACE')` |
| 9 | Hardware watchpoints work | gdb stops at `Py_RunMain`, sets `watch -l _PyRuntime._finalizing`, and expects it to fire as the interpreter exits (verified on 3.15.3) | Run on a machine or VM that exposes the CPU's debug registers | no |
| 10 | The bytecode metadata can be generated | `load_cases()` | The error's own message | yes |
| 11 | Pygments in gdb's Python | `gdb -batch -ex "python import pygments"` | `warn` only: install `python3-pygments` for colors | no |

Checks 8 and 9 start a process under gdb, so `run` leaves them to the session, where the tracker's own errors cover
them ([tracker.md](tracker.md#errors)).

## Docker image

`Dockerfile` at the repository root. The user builds it; nothing is published to a registry.

```bash
docker build -t spyc https://github.com/RC2215/SPyC.git          # or ...SPyC.git#v1.0.0 for a release
docker run -it --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc run loop.py
```

Build steps:

1. `FROM ubuntu:24.04`, pinned by digest.
2. `apt-get install --no-install-recommends` gdb, python3-pygments, python3-venv, build-essential, pkg-config, and the
   `-dev` packages CPython's standard modules need (libffi, libssl, zlib1g, libbz2, liblzma, libsqlite3, libreadline,
   libncurses, uuid), xz-utils, ca-certificates, curl.
3. Download `Python-3.15.3.tar.xz` from python.org, check it against the SHA-256 pinned in the Dockerfile
   (`ARG CPYTHON_VERSION`, `ARG CPYTHON_SHA256`), and unpack it to `/opt/cpython-src`.
4. In `/opt/cpython-src`: `./configure --prefix=/opt/cpython CFLAGS="-O0 -g3"`, `make -j"$(nproc)"`,
   `make install`. Built in the source tree, so `abs_srcdir` is `/opt/cpython-src`.
   No `--with-pydebug`: it changes reference counting and runs the asserts, so the interpreter would not be the one
   users run. No `--enable-optimizations`, no LTO, no JIT.
5. `COPY . /opt/spyc-src`, then `python3 -m venv /opt/spyc` with Ubuntu's Python 3.12 and
   `/opt/spyc/bin/pip install /opt/spyc-src`.
6. `ENV XDG_CACHE_HOME=/opt/spyc-cache`, then generate the metadata there:
   `/opt/spyc/bin/python -m rc_spyc._prepare` (a private module that calls `_cases_cache.load_cases()` with the
   image's paths), and make `/opt/spyc-cache` readable by everyone.
7. `useradd -m -u 1000 spyc`,
   `ENV SPYC_PYTHON=/opt/cpython/bin/python3.15 SPYC_CPYTHON_SRC=/opt/cpython-src PATH=/opt/spyc/bin:$PATH`,
   `USER spyc`, `WORKDIR /work`, `ENTRYPOINT ["spyc"]`, `CMD ["--help"]`.

The image needs `--cap-add=SYS_PTRACE` to run, not to build. Task 2 checks whether it is still needed: Docker 19.03
and later allow `ptrace` in the default seccomp profile on kernels from 4.8, and tracing one's own child needs no
capability (second review, not verified, no Docker there). If it is not needed, the flag leaves the README, the
alias and the examples. A script that writes files into `/work` writes them as
uid 1000; `--user "$(id -u):$(id -g)"` makes them the host user's. The cache does not depend on the user or on
`HOME`, so it is found under any uid.

## Repository layout

```
rc_spyc/
  __init__.py        empty: gdb's Python imports the package without its installed metadata
  cli.py             the launcher, spyc check
  exceptions.py      SpycException
  _cases_gen.py      run by the target interpreter, stdlib only
  _cases_cache.py    load_cases(): finds or generates the metadata file, stdlib only
  _prepare.py        the Docker build step
  py.typed
  gdb/
    __init__.py      main(): sets up the session and the commands; imports gdb only inside main()
    commands.py  stepping.py  tracker.py  breakpoints.py  frames.py
    cases.py  state.py  render.py  explain.py  explanations.json   never import gdb
tests/
  conftest.py
  scripts/           scripts that integration tests run: loop.py, tracker.py, ...
  corpus/            the cdive landing corpus (explanations.md)
  fixtures/          SPyC's own fixtures: a small metadata file, recorded states
  test_*.py
tools/explanations/  inventory.py, landings.py, show.py (development only, not shipped)
Dockerfile
```

## Tests

- **Unit tests** need neither gdb nor the CPython source: the launcher (with a fake target interpreter script),
  the renderer (with hand-built states), `Cases` (with a small metadata fixture written by hand, not copied from
  CPython), the stack effect simulation, and the explanations' schema.
- **Property-based tests** with Hypothesis cover the pure logic that decodes memory (`_PyStackRef`) and lays out
  screens, next to the tests built from the specs' examples.
- **Integration tests**, `@pytest.mark.gdb`, run in the Docker image. They cover everything that needs gdb or the
  CPython source: the specs' examples marked so, the metadata of the real build, the explanations' symbols,
  evidence and reach checks, and `spyc run --commands` end to end.
- A missing gdb or source tree makes the integration tests fail with a clear message, never skip.

## CI

`.github/workflows/`, every action pinned to a commit SHA with a version comment, `permissions: contents: read`,
a `concurrency` group that cancels older runs of the same ref, `timeout-minutes`, and `persist-credentials: false`.

| Workflow | Runs on | Jobs |
|---|---|---|
| `pre-commit.yaml` | pull requests, pushes to `main` | `pre-commit run --all-files` |
| `tests.yaml` | pull requests, pushes to `main` | `unit`: `poetry install` and `poetry run pytest --cov`, on Python 3.10 to 3.15, failing under 90% line and branch coverage; `gdb`: build the image with the build context, cached in the Actions cache, then `docker run --cap-add=SYS_PTRACE ... pytest -m gdb` |
| `publish.yaml` | tags `v*` | `poetry build`, then publish to PyPI with trusted publishing (`id-token: write` in that job only, environment `pypi`) |

Whether GitHub-hosted runners expose hardware watchpoints inside Docker is not yet known. Task 2 checks it in the
`gdb` job by running checks 8 and 9 of the table above by hand, with gdb in the image, since `spyc check` comes in
v1.1; if they do not, the `gdb` job needs another runner, which the maintainer decides.

## Release

As in [design.md](../design.md#release): semantic versions, the `CHANGELOG.md`, and one supported CPython minor
version per SPyC major version. A release is a tag `vX.Y.Z` on `main`; `publish.yaml` does the rest. The README's
table maps SPyC versions to CPython versions.

## Examples

```
Example: missing debug CPython
  Given: no --python and no SPYC_PYTHON
  When: spyc run loop.py
  Then stderr is "spyc: No debug CPython: pass --python or set SPYC_PYTHON" and the exit status is 2
```

```
Example: optimized build
  Given: a CPython 3.15 whose CFLAGS end with -O3
  When: spyc check
  Then the line for check 3 is "fail" with the fix 'Configure with CFLAGS="-O0 -g3"', and the exit status is 1
```

```
Example: wrong version
  Given: a debug CPython 3.14
  When: spyc run loop.py
  Then the message names 3.14 and says this SPyC supports CPython 3.15
```

```
Example: the image
  Given: the image built from the repository
  When: docker run --rm --cap-add=SYS_PTRACE spyc check
  Then every line is "ok"
  And without --cap-add=SYS_PTRACE, the result is recorded in task 2: either every line is still "ok" and the flag
  is dropped, or checks 8 and 9 fail with the Docker fix
```

```
Example: gdb finds the package
  Given: rc-spyc installed in a venv whose Python is not gdb's
  When: spyc run --commands steps.txt loop.py
  Then the session runs, importing rc_spyc.gdb from the venv's site-packages
```

```
Example: code on the command line
  When: spyc run --commands steps.txt -c "total = 0
  for i in range(3):
      total += i"
  And steps.txt holds "pn" three times
  Then the Python pane is titled "Python · <string>:3" after the third pystep
```
