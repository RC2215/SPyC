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

- [Key Features](#key-features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage Example](#usage-example)
- [License](#license)

## Key Features

- **Zoom levels:** Step by Python line, by bytecode instruction, or dive into the C function an instruction calls.
- **Real CPython, unchanged:** Specialization and caches behave as in a normal run, so you see them happen live.
- **One screen per step:** The script, bytecode, C code, value stack, call stack and output, redrawn each step.
- **Short explanations:** Each instruction and C function comes with a short note on what it does.
- **Plain gdb underneath:** Every gdb command keeps working, for when you want to go deeper.
- **Scripted sessions:** `--commands FILE` runs a list of commands and prints each screen.

## Requirements

- Linux on x86_64, with Docker. Docker Desktop on macOS or Windows is not supported.
- A CPU and kernel that provide hardware watchpoints. Some virtual machines and emulators do not.

SPyC runs your script with CPython 3.15.3, which the image builds for you.

Limits:

- A script that reads standard input (`input()`) waits until Ctrl-C.
- Only the main thread is followed.
- Only the script file is stepped: a module next to it runs without stops.
- Very deep recursion through C code fails earlier than in a normal Python.
- `cd` is SPyC's alias for `cdive`, replacing gdb's change-directory command.

## Installation

Build the image. It contains a debug build of CPython, its C sources, gdb and SPyC:

```bash
docker build -t spyc https://github.com/rc2215/spyc.git
```

Add an alias, so the image is used like a local command:

```bash
alias spyc='docker run -it --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc'
```

`--cap-add=SYS_PTRACE` lets gdb trace the script inside the container, and the current directory is mounted as `/work`.

## Usage Example

```python
# loop.py
total = 0
for i in range(5):
    total += i
print(total)
```

```bash
spyc run loop.py                          # step interactively
spyc run --commands steps.txt loop.py     # run the commands in steps.txt and print each screen
```

Then zoom in and out with these commands. An empty line repeats the last one.

| Command | Alias | What it does |
|---|---|---|
| `pystep` | `pn` | Run to the next line of the script |
| `pynext` | `po` | Run to the next line of the current function, stepping over calls |
| `pyfinish` | `pf` | Run until the current function returns |
| `opstep` | `on` | Run to the next bytecode instruction |
| `cdive` | `cd` | Run to the next C function the current instruction calls. Repeat to walk through them |
| `pyreturn` | `cr` | Finish the C functions and return to the instruction's own C code |

`spyc show PANE` and `spyc hide PANE` change which panes are shown.

## License

SPyC is released under the [MIT License](LICENSE).
