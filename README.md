<p align="center">
  <img src="docs/images/logo.png" alt="SPyC" width="380">
</p>

# SPyC
> More than Python, less than C.

**SPyC** lets you step through your own Python script and zoom in, level by level, from the Python line to the
bytecode instruction that runs it and down to the CPython C code underneath, with a short explanation at each step.
It is a terminal learning tool for the latest CPython, on Linux, built on gdb.

It is for Python developers who are curious about what happens beneath their code.

![CPython](https://img.shields.io/badge/CPython-3.15.3-blue)
![Platform](https://img.shields.io/badge/platform-Linux%20x86__64-lightgrey)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Usage Example](#usage-example)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Requirements

- Linux on x86_64, with Docker. Docker Desktop on macOS or Windows is not supported.
- A CPU and kernel that provide hardware watchpoints. Some virtual machines and emulators do not.

SPyC runs your script with CPython 3.15.3, which the image builds for you.

Limits:

- A script that reads standard input (`input()`) waits until Ctrl-C.
- Only the main thread is followed.
- Only the script file is stepped: a module next to it runs without stops.
- Very deep recursion through C code fails earlier than in a normal Python.

## Installation

Build the image. It contains a debug build of CPython, its C sources, gdb and SPyC.
The build compiles CPython from source, so it takes a long time:

```bash
docker build -t spyc https://github.com/rc2215/spyc.git
```

Add an alias, so the image is used like a local command:

```bash
alias spyc='docker run -it --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc'
```

`--cap-add=SYS_PTRACE` lets gdb trace the script inside the container, and the current directory is mounted as `/work`.

## Usage Example

Run a script from the current directory, with its arguments if it takes any:

```bash
spyc run myscript.py
```

SPyC stops at the script's first line and shows the Python, Call stack and Output panes, then waits at the
`spyc>` prompt.

<p align="center">
  <img src="docs/images/demo.gif" alt="Stepping into a Python line with SPyC" width="769">
</p>

Zoom in and out with these commands. An empty line repeats the last one.

| Command | Alias | What it does |
|---|---|---|
| `pystep` | `pn` | Run to the next line of the script |
| `pynext` | `po` | Run to the next line of the current function, stepping over calls |
| `pyfinish` | `pf` | Run until the current function returns |
| `opstep` | `on` | Run to the next bytecode instruction |
| `cdive` | `cdv` | Run to the next C function the current instruction calls. Repeat to walk through them |
| `pyreturn` | `cr` | Finish the C functions and return to the instruction's own C code |

`output` prints everything the script has printed so far. When the script ends, the screen shows its exit status.
Type `quit` or press Ctrl-D to leave.

Each level shows its own panes. `spyc show PANE` and `spyc hide PANE` add or remove one for the rest of the session:

| Pane | What it shows |
|---|---|
| `python` | The script around the current line, and the local variables |
| `bytecode` | The instructions of the current line, the current one marked, with its specialization |
| `c` | The C code of the current instruction, or the C function after `cdive` |
| `stack` | The interpreter's value stack, each value named as the instruction names it |
| `calls` | The Python and C frames of the call stack, interleaved |
| `output` | The last lines the script printed |

## Troubleshooting

| Problem | What to do |
|---|---|
| `Hardware watchpoints are not available on this machine` | The CPU's debug registers are not exposed, as in some virtual machines and emulators. Run on a machine or VM that exposes them |
| `gdb cannot trace the program: in Docker, add --cap-add=SYS_PTRACE` | Run the image with `--cap-add=SYS_PTRACE`, as the alias does |
| The first screen is the exit screen | The script did not start, for example because of a syntax error. The Output pane shows the error |
| A command runs for a long time | Press Ctrl-C. The command stops and the screen shows where the script is |
| Files the script writes belong to another user | They are written as uid 1000. Add `--user "$(id -u):$(id -g)"` to the alias |

## License

SPyC is released under the [MIT License](LICENSE).
