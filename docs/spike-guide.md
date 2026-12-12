# SPyC Spike Guide

A hands-on walk through the mechanism at the heart of SPyC, done by hand in gdb before any SPyC code exists.
By the end you will have found a script's frame in the eval loop, followed it one bytecode instruction at a time
with a hardware watchpoint, decoded its value stack from raw `_PyStackRef` bits, checked every stop against
`python3 -m dis`, and followed a call into a Python function through `tstate->current_frame`.
These are the same steps the [tracker](specs/tracker.md) and [frames](specs/frames.md) specs automate.

Plan about three hours: half an hour to build the image, then about twenty minutes a step.
Each step ends with exercises; the answers are folded under them.

## Table of Contents

- [How this guide was checked](#how-this-guide-was-checked)
- [Step 0: The image and the scripts](#step-0-the-image-and-the-scripts)
- [Step 1: Find the script's frame](#step-1-find-the-scripts-frame)
- [Step 2: A hardware watchpoint on instr_ptr](#step-2-a-hardware-watchpoint-on-instr_ptr)
- [Step 3: Read the instruction](#step-3-read-the-instruction)
- [Step 4: Decode the value stack](#step-4-decode-the-value-stack)
- [Step 5: Compare with dis](#step-5-compare-with-dis)
- [Step 6: Follow a call through tstate->current_frame](#step-6-follow-a-call-through-tstate-current_frame)
- [Step 7: Watch an instruction specialize](#step-7-watch-an-instruction-specialize)
- [From the spike to SPyC](#from-the-spike-to-spyc)
- [Learn more](#learn-more)

## How this guide was checked

Every struct field, macro, tag bit and file line below was read in the CPython source at tag `v3.15.3`, and every
gdb session was run for real in the image of Step 0, started without `--cap-add=SYS_PTRACE`: CPython 3.15.3 built
from that tag with `CFLAGS="-O0 -g3"` and gcc 13.3, gdb 15.1, Ubuntu 24.04, x86_64, Docker 29, Linux 6.18.
The outputs are copied from those runs.
Addresses differ from run to run and machine to machine; offsets, opcodes, tag bits and the line numbers in
`Python/generated_cases.c.h` do not, as long as the build is `v3.15.3`.

Two things could not be checked here:

- `www.python.org` was not reachable from the machine that ran the checks, so the image below clones the `v3.15.3`
  tag from GitHub instead of downloading the release tarball with a pinned SHA-256, as the
  [Docker image spec](specs/packaging.md#docker-image) asks for SPyC's own image. The CPython source is the same.
- Whether `--cap-add=SYS_PTRACE` is needed depends on the host (see the exercise in Step 0). Roadmap task 2 decides
  it for SPyC's image.

## Step 0: The image and the scripts

SPyC's own image comes with roadmap task 2. Until then, this minimal image has what the spike needs: gdb, and
CPython 3.15.3 built at `-O0 -g3`, with its source tree kept at `/opt/cpython-src` so that gdb can show C lines.
Put it in an empty folder as `Dockerfile`:

```dockerfile
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      gdb build-essential pkg-config git ca-certificates \
      libffi-dev libssl-dev zlib1g-dev libbz2-dev liblzma-dev \
      libsqlite3-dev libreadline-dev libncurses-dev uuid-dev \
 && rm -rf /var/lib/apt/lists/*

ARG CPYTHON_VERSION=3.15.3
RUN git clone --depth 1 --branch "v${CPYTHON_VERSION}" \
      https://github.com/python/cpython /opt/cpython-src
WORKDIR /opt/cpython-src
RUN ./configure --prefix=/opt/cpython CFLAGS="-O0 -g3" \
 && make -j"$(nproc)" \
 && make install

WORKDIR /work
```

Build it once (the CPython build takes most of the time), then start a shell in it from a scratch folder, outside
the repository:

```bash
docker build -t spyc-spike .
mkdir -p ~/spyc-spike && cd ~/spyc-spike
docker run -it --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc-spike
```

Everything below runs in that shell, in `/work`. Write the first script, `add.py`:

```python
def add(x, y):
    return x + y

a = 1
b = 2
c = add(a, b)
```

and look at its bytecode before touching gdb. `-O` adds the offsets, `-C` the inline cache entries:

```bash
/opt/cpython/bin/python3.15 -m dis -O add.py
```

```
  0          0       RESUME                   0

  1          4       LOAD_CONST               0 (<code object add at 0x..., file "add.py", line 1>)
             6       MAKE_FUNCTION
             8       STORE_NAME               0 (add)

  4         10       LOAD_SMALL_INT           1
            12       STORE_NAME               1 (a)

  5         14       LOAD_SMALL_INT           2
            16       STORE_NAME               2 (b)

  6         18       LOAD_NAME                0 (add)
            20       PUSH_NULL
            22       LOAD_NAME                1 (a)
            24       LOAD_NAME                2 (b)
            26       CALL                     2
            34       STORE_NAME               3 (c)
            36       LOAD_COMMON_CONSTANT     7 (None)
            38       RETURN_VALUE

Disassembly of <code object add at 0x..., file "add.py", line 1>:
  1          0       RESUME                   0

  2          4       LOAD_FAST_BORROW_LOAD_FAST_BORROW 1 (x, y)
             6       BINARY_OP                0 (+)
            18       RETURN_VALUE
```

Keep this output open: every stop in the next steps is checked against it.

### Exercises

1. Write `const.py` with the single line `x = 1 + 2` and disassemble it. Where did the `+` go?
2. Why does the guide insist on `-O0` and on `-g3` rather than plain `-g`?
3. Run `grep -E '^Cap(Eff|Bnd)|^Seccomp' /proc/self/status` in the container, with and without
   `--cap-add=SYS_PTRACE`, and run Step 2 without the flag. Is the flag needed on your machine?

<details><summary>Answers</summary>

1. The compiler folds the constant expression: the module is `RESUME`, `LOAD_SMALL_INT 3`, `STORE_NAME x`,
   `LOAD_COMMON_CONSTANT 7 (None)`, `RETURN_VALUE`. No `BINARY_OP` is left, so there is nothing to watch.
   This is why `add.py` adds variables: a line that the compiler can compute never reaches the eval loop.
2. `-O0` keeps every local variable of `_PyEval_EvalFrameDefault` in memory, where gdb can read it; the spike reads
   the `stack_pointer` local in Step 4. `-g3` adds the C macros to the debug info, so gdb can evaluate `CALL`,
   `STORE_NAME` or `Py_TAG_BITS` in expressions and `info macro Py_TAG_BITS` shows where they are defined.
   CPython's build line has `-O3` before your flags (`... -g -O3 -Wall -O0 -g3`); gcc takes the last `-O`.
3. With Docker 29 on kernel 6.18 the checks ran the whole guide without the flag, hardware watchpoints included:
   Docker's default seccomp profile allows `ptrace` on kernels from 4.8, and tracing your own child process needs no
   capability. The flag only adds `CAP_SYS_PTRACE` to the bounding set (`CapEff` changes from `a80425fb` to
   `a80c25fb`). Both runs print `warning: Error disabling address space randomization: Operation not permitted`,
   which is harmless: addresses just change between runs. Other hosts (older kernels, other seccomp profiles,
   Yama's `ptrace_scope`) can differ, which is why task 2 checks it on the CI runners.

</details>

## Step 1: Find the script's frame

Start gdb on the script, with CPython's own gdb helpers, `libpython.py`, which teach gdb to print Python objects:

```bash
gdb -q -x /opt/cpython-src/Tools/gdb/libpython.py --args /opt/cpython/bin/python3.15 add.py
```

Every Python frame runs in `_PyEval_EvalFrameDefault` (`Python/ceval.c:1276`), but interpreter startup runs
several hundred frames of its own before the script's (`site`, `encodings`, the import system). Rather than stop at
each of them, first stop at `run_eval_code_obj` in `Python/pythonrun.c`, which runs the script's compiled module,
and only then break on the eval loop:

```
(gdb) set pagination off
(gdb) break run_eval_code_obj
(gdb) run
(gdb) break _PyEval_EvalFrameDefault
(gdb) continue
Breakpoint 2, _PyEval_EvalFrameDefault (tstate=0x555555d004d8 <_PyRuntime+345464>, frame=0x7ffff7fb0020,
    throwflag=0) at Python/ceval.c:1277
```

`frame` is a `_PyInterpreterFrame *`, defined in `Include/internal/pycore_interpframe_structs.h:29`.
The fields that matter to SPyC:

| Field | Type | What it holds |
|---|---|---|
| `f_executable` | `_PyStackRef` | The code object, as a tagged reference: the pointer is `bits & ~3` |
| `previous` | `struct _PyInterpreterFrame *` | The caller's frame |
| `instr_ptr` | `_Py_CODEUNIT *` | The instruction currently executing, or about to begin |
| `stackpointer` | `_PyStackRef *` | The top of the value stack, saved when the frame is left |
| `return_offset` | `uint16_t` | Where the caller resumes after a call, in code units |
| `localsplus` | `_PyStackRef[]` | The locals, cells and free variables, then the value stack |

```
(gdb) print *frame
$1 = {f_executable = <code at remote 0x7ffff7a38a30>, previous = 0x0, f_funcobj = <function at remote ...>,
  ..., frame_obj = 0x0, instr_ptr = 0x7ffff7a38b00, stackpointer = 0x7ffff7fb0070, return_offset = 0,
  owner = 0 '\000', visited = 0 '\000', localsplus = {...}}
```

`libpython.py` prints `f_executable` as a code object. Its raw bits are a plain number, and the cast below is the
one SPyC makes ([frames.md](specs/frames.md#reading-a-frame)):

```
(gdb) print/x frame->f_executable.bits
$2 = 0x7ffff7a38a30
(gdb) set $code = (PyCodeObject *)(frame->f_executable.bits & ~3)
(gdb) print $code->co_filename
$3 = '/work/add.py'
(gdb) print $code->co_name
$4 = '<module>'
(gdb) print $code->co_nlocalsplus
$5 = 0
(gdb) print $code->co_stacksize
$6 = 4
(gdb) print frame->instr_ptr == (_Py_CODEUNIT *)$code->co_code_adaptive
$7 = 1
```

`co_code_adaptive` holds the bytecode as it runs, specialized instructions included; `instr_ptr` points into it.
`co_filename` is the path you typed, joined to the working directory: SPyC's tracker recognizes the script by it
([tracker.md](specs/tracker.md#start)).

### Exercises

1. `previous` is `0x0`. Is the module frame not called by anything? Read `Python/ceval.c` lines 1330 to 1336, then
   `next` a few times in gdb and print `frame->previous` and `tstate->current_frame` again.
2. Why is `co_stacksize` 4 for this module? Predict the instruction at which the stack is deepest.
3. `instr_ptr` equals `co_code_adaptive`, which is offset 0. Which instruction is that, and has it run yet?

<details><summary>Answers</summary>

1. The frame is not linked yet. The breakpoint is at the function's opening line (`ceval.c:1277`); the push comes
   later, at `ceval.c:1333-1335`: `entry.frame.previous = tstate->current_frame; frame->previous = &entry.frame;
   tstate->current_frame = frame;`. `next` until gdb reaches `next_instr = frame->instr_ptr;`
   (`generated_cases.c.h:13205`, about twenty `next`s): now `tstate->current_frame` is `frame`, and `previous`
   points at `entry.frame`, a frame on the C stack whose `owner` is 3, `FRAME_OWNED_BY_INTERPRETER`
   (`pycore_interpframe_structs.h:26`). It marks where this C call of the eval loop began. This is why
   the tracker refreshes `$spyc_left` at every stop instead of taking it at the start
   ([tracker.md](specs/tracker.md#start)).
2. `CALL 2` needs four slots: the callable, `NULL` (from `PUSH_NULL`), `a` and `b`. Step 4 shows exactly these four.
3. `RESUME` at offset 0, and no: the frame was just created, so `instr_ptr` already points at its first
   instruction before the eval loop runs it. Keep this in mind for Step 2.

</details>

## Step 2: A hardware watchpoint on instr_ptr

Every instruction body in the generated eval loop, `Python/generated_cases.c.h`, begins with the same two lines.
For `LOAD_CONST`, at line 9336:

```c
        TARGET(LOAD_CONST) {
            ...
            frame->instr_ptr = next_instr;
            next_instr += 1;
```

So a watchpoint on `frame->instr_ptr` stops once per instruction. `-l` (`-location`) watches the address that the
expression has now, not the expression: when the C variable `frame` later points at another frame, the watchpoint
stays on this one. gdb uses one of the CPU's debug registers for it, so the program runs at full speed between
stops:

```
(gdb) delete
(gdb) watch -l frame->instr_ptr
Hardware watchpoint 3: -location frame->instr_ptr
(gdb) continue

Hardware watchpoint 3: -location frame->instr_ptr

Old value = (_Py_CODEUNIT *) 0x7ffff7a38b00
New value = (_Py_CODEUNIT *) 0x7ffff7a38b04
_PyEval_EvalFrameDefault (tstate=..., frame=0x7ffff7fb0020, throwflag=0) at Python/generated_cases.c.h:9342
9342	            next_instr += 1;
```

The CPU reports a data watchpoint after the instruction that wrote, so gdb shows the line after the write:
`next_instr += 1;`. That line is the **prologue line** of `LOAD_CONST`, and SPyC uses the set of these lines to
tell an instruction start from any other access ([tracker.md](specs/tracker.md#instruction-starts)).
Run `list 9336,9345` to see it in context, and `continue` a few more times.

The first stop is `LOAD_CONST` at offset 4, not `RESUME` at offset 0. `RESUME` did run, but it wrote the value
`instr_ptr` already held (Step 1, exercise 3), and gdb does not report a write that leaves the value unchanged.

### Exercises

1. Replace the watchpoint with `awatch -l frame->instr_ptr` (an access watchpoint: reads and writes) and restart
   from Step 1. What is the first stop now? Do you get stops that are not instruction starts?
2. Set five hardware watchpoints at once, for example on `frame->instr_ptr`, `frame->stackpointer`,
   `frame->previous`, `frame->return_offset` and `frame->f_locals`, and `continue`. What happens, and why?
3. In gdb, `set can-use-hw-watchpoints 0`, then set the watchpoint again. What does `info watchpoints` say, and
   why does SPyC refuse to run this way?

<details><summary>Answers</summary>

1. The first stop is `RESUME` at its prologue line, `generated_cases.c.h:10771` (`next_instr += 2;`): an access
   watchpoint also fires on a write of the same value. You also get accesses that are not instruction starts,
   such as reads of `instr_ptr` when a frame starts (Step 6 shows one at `generated_cases.c.h:13205`). This is
   exactly the [tracker](specs/tracker.md#why-an-access-watchpoint)'s choice: an access watchpoint, filtered by
   prologue lines.
2. `continue` fails: `Could not insert hardware watchpoint ... You may have requested too many hardware
   breakpoints/watchpoints.` x86-64 has four debug address registers, DR0 to DR3, each watching up to 8 aligned
   bytes. SPyC never uses more than two: one for `instr_ptr`, one for `tstate->current_frame`.
3. It shows `watchpoint` instead of `hw watchpoint`: a software watchpoint, which single-steps the whole program and
   compares the value after every machine instruction. gdb never refuses, it silently falls back, so the tracker
   sets `can-use-hw-watchpoints 1` and checks the type of each new watchpoint
   ([tracker.md, errors](specs/tracker.md#errors)).

</details>

## Step 3: Read the instruction

At a stop, `frame->instr_ptr` is a `_Py_CODEUNIT *`: a union whose `op` member has an 8-bit `code` and an 8-bit
`arg`. The opcode names are in the interpreter itself, in the `_PyOpcode_OpName` table generated into
`Include/internal/pycore_opcode_metadata.h`:

```
(gdb) print frame->instr_ptr->op
$8 = {code = 81 'Q', arg = 0 '\000'}
(gdb) print _PyOpcode_OpName[frame->instr_ptr->op.code]
$9 = 0x555555aa5ce6 "LOAD_CONST"
(gdb) print frame->instr_ptr - (_Py_CODEUNIT *)$code->co_code_adaptive
$10 = 2
```

The difference is in code units of 2 bytes, so offset 2 is `dis`'s offset 4. Opcode numbers change between
versions; read names from the target interpreter, never from gdb's own Python's `dis`, as
[CLAUDE.md](../CLAUDE.md#layout) says.

Thanks to `-g3`, gdb knows CPython's macros, opcode names included, so a watchpoint can take a condition.
This one stops only at the call:

```
(gdb) info macro CALL
Defined at /opt/cpython-src/./Include/opcode_ids.h:63
  included at /opt/cpython-src/./Include/internal/pycore_opcode_metadata.h:17
  included at /opt/cpython-src/Python/ceval.h:28
  included at /opt/cpython-src/Python/ceval.c:3
#define CALL 50
(gdb) delete
(gdb) watch -l frame->instr_ptr if frame->instr_ptr->op.code == CALL
(gdb) continue
... at Python/generated_cases.c.h:1766
1766	            next_instr += 4;
(gdb) print _PyOpcode_OpName[frame->instr_ptr->op.code]
$11 = 0x... "CALL"
```

The condition is evaluated by gdb at every write, without stopping you; the frame watchpoint of the tracker uses
the same feature ([tracker.md](specs/tracker.md#mechanism)).

### Exercises

1. `CALL` is at offset 26 and the next instruction, `STORE_NAME c`, at 34. Why 8 bytes? Check with
   `/opt/cpython/bin/python3.15 -m dis -O -C add.py`, and with the prologue line of `CALL`.
2. Change the condition so that the watchpoint stops only at `STORE_NAME`, and count the stops. Then do it again
   with `LOAD_SMALL_INT` and `RESUME`. Explain each count.
3. Restart from Step 1 and set the watchpoint before `run_eval_code_obj` is reached, at the start of the program.
   What goes wrong?

<details><summary>Answers</summary>

1. `CALL` is followed by three inline cache entries (`counter`, `func_version` and one more), each one code unit.
   `-C` shows them as `CACHE`. The prologue says it too: `next_instr += 4;`, one unit for the instruction and
   three for the caches. SPyC skips cache entries with the cache size from the metadata
   ([frames.md](specs/frames.md#instructions-of-a-line)).
2. `STORE_NAME`: four stops (`add`, `a`, `b`, `c`). `LOAD_SMALL_INT`: two (`1` and `2`). `RESUME`: none, for the
   reason in Step 2: it writes the value `instr_ptr` already holds.
3. gdb answers `No symbol "frame" in current context.`: before the eval loop runs there is no `frame` variable in
   scope, and every frame that startup runs would be at a different address anyway. A `-location` watchpoint is
   tied to one frame's memory, which is why the tracker first finds the script's frame and only then sets it.

</details>

## Step 4: Decode the value stack

The value stack lives in `localsplus`, after the frame's locals:

- **Base:** `&frame->localsplus[code->co_nlocalsplus]`.
- **Top:** at an instruction start, the `stack_pointer` local of `_PyEval_EvalFrameDefault`; everywhere else,
  `frame->stackpointer`, which is only saved when the frame is left ([frames.md](specs/frames.md#reading-a-frame)).

Each slot is a `_PyStackRef` (`Include/internal/pycore_structs.h:66`), a union whose only member in this build
is `uintptr_t bits`. The low two bits are tags, defined in `Include/internal/pycore_stackref.h` lines 53 to 58
(`Py_INT_TAG 3`, `Py_TAG_INVALID 2`, `Py_TAG_REFCNT 1`, `Py_TAG_BITS 3`, `Py_TAGGED_SHIFT 2`):

| Bits | Meaning | Source |
|---|---|---|
| `bits & 3 == 3` | A tagged int, value `bits >> 2` (arithmetic shift). Check it first: it also has bit 0 set | `PyStackRef_IsTaggedInt`, `pycore_stackref.h:429` |
| `bits == 1` | `NULL`: `PyStackRef_NULL_BITS` is `Py_TAG_REFCNT` | `pycore_stackref.h:467` |
| bit 0 set | A pointer to an object (`bits & ~3`) whose reference the stack does not own: borrowed, or an immortal object, whose references always carry the tag | `pycore_stackref.h:457` |
| bit 0 clear | A pointer to an object, with a reference the stack owns | |

An object is immortal when its 32-bit reference count is negative as a signed number (`_Py_IsImmortal`,
`Include/refcount.h:126`): `None`, `True`, `False` and the small ints from -5 to 1024.

Stop at `CALL` as in Step 3 and read the four slots by hand:

```
(gdb) set $base = &frame->localsplus[$code->co_nlocalsplus]
(gdb) print stack_pointer - $base
$12 = 4
(gdb) print/x $base[3].bits
$13 = 0x555555caf7d1
(gdb) print (PyObject *)($base[3].bits & ~3)
$14 = 2
(gdb) print/x $base[1].bits
$15 = 0x1
```

Doing this at every stop gets old fast, so write it once as a gdb command. Save this as `spike.py` in `/work`.
gdb runs it in the same Python namespace as `libpython.py`, which defines `PyObjectPtr`:

```python
"""Helpers for the SPyC spike. Load it after CPython's libpython.py, which defines PyObjectPtr."""

import gdb

CODE = gdb.lookup_type('PyCodeObject').pointer()
OBJECT = gdb.lookup_type('PyObject').pointer()
UNIT = gdb.lookup_type('_Py_CODEUNIT').pointer()


def opname(opcode):
    """Return the name of an opcode, from the interpreter's own table."""
    return gdb.parse_and_eval(f'_PyOpcode_OpName[{int(opcode)}]').string()


def describe(bits):
    """Describe one _PyStackRef from its bits."""
    if bits & 3 == 3:
        signed = bits - (1 << 64) if bits >> 63 else bits
        return f'tagged int {signed >> 2}'
    if bits & ~3 == 0:
        return 'NULL'
    obj = gdb.Value(bits & ~3).cast(OBJECT)
    text = PyObjectPtr.from_pyobject_ptr(obj).get_truncated_repr(40)
    if int(obj['ob_refcnt']) & 0x80000000:
        kind = 'immortal'
    elif bits & 1:
        kind = 'borrowed'
    else:
        kind = 'owned'
    return f'{text} ({kind}, bits={bits:#x})'


class OpName(gdb.Function):
    """$opname(N): the name of opcode N."""

    def __init__(self):
        super().__init__('opname')

    def invoke(self, opcode):
        return opname(opcode)


class ShowInstr(gdb.Command):
    """Print the current instruction and the value stack of the selected eval loop frame."""

    def __init__(self):
        super().__init__('show-instr', gdb.COMMAND_DATA)

    def invoke(self, arg, from_tty):
        frame = gdb.parse_and_eval('frame')
        code = gdb.Value(int(frame['f_executable']['bits']) & ~3).cast(CODE)
        instr = frame['instr_ptr']
        offset = int(instr - code['co_code_adaptive'].address.cast(UNIT)) * 2
        op = instr.dereference()['op']
        name = PyObjectPtr.from_pyobject_ptr(code['co_name']).proxyval(set())
        print(f'{name} offset {offset}: {opname(op["code"])} {int(op["arg"])}')
        base = frame['localsplus'][0].address + int(code['co_nlocalsplus'])
        depth = int(gdb.parse_and_eval('stack_pointer') - base)
        print(f'value stack, {depth} item(s), top first:')
        for i in reversed(range(depth)):
            print(f'  [{i}] {describe(int(base[i]["bits"]))}')


OpName()
ShowInstr()
```

`gdb.Function` makes `$opname(...)` a convenience function usable in any gdb expression; `gdb.Command` adds
`show-instr`. Load it with `source spike.py`, or start gdb with one more `-x`:

```bash
gdb -q -x /opt/cpython-src/Tools/gdb/libpython.py -x spike.py --args /opt/cpython/bin/python3.15 add.py
```

At the `CALL` stop:

```
(gdb) show-instr
<module> offset 26: CALL 2
value stack, 4 item(s), top first:
  [3] 2 (immortal, bits=0x555555caf7d1)
  [2] 1 (immortal, bits=0x555555caf7b1)
  [1] NULL
  [0] <function at remote 0x7ffff7a13270> (owned, bits=0x7ffff7a13270)
(gdb) print $opname(frame->instr_ptr->op.code)
$16 = "CALL"
```

This matches the stack effect of `CALL` in `Python/bytecodes.c:4361`: `(callable, self_or_null, args[oparg] -- ...)`.

### Exercises

1. Decode `0x555555caf7b1` by hand, bit by bit.
2. Step to `MAKE_FUNCTION` (offset 6). The code object on the stack is `borrowed`, but the function after it is
   `owned`. Why? Find the line in `Python/bytecodes.c` that decides.
3. Write `loop.py`, `for x in [10, 20, 30]: pass` on two lines, and stop at `STORE_NAME` twice. What is the item
   under `x`, and what is it for?
4. Why does `show-instr` read the `stack_pointer` local and not `frame->stackpointer`? Print both at a stop.

<details><summary>Answers</summary>

1. The low two bits are `01`: not a tagged int (`11`), not `NULL` (the whole value is not 1), so bit 0 is the
   reference tag and the object is at `0x555555caf7b0`. That is the small int `1` from
   `_PyLong_SMALL_INTS`, immortal, so its references always carry the tag.
2. `LOAD_CONST` makes a borrowed reference: `value = PyStackRef_FromPyObjectBorrow(obj);`
   (`bytecodes.c:314`). The constant is kept alive by `co_consts`, so the stack needs no reference of its own.
   `MAKE_FUNCTION` creates a new object, and the stack holds its only reference.
3. A tagged int: `tagged int 1` while `x` is `10`, then `tagged int 2` while it is `20`. It is the iteration
   index that `FOR_ITER` keeps on the stack for a list or tuple. The constant list was turned into a tuple, `(10, 20,
   30)`, at the bottom of the stack, borrowed from `co_consts`. This is the internal value
   [frames.md](specs/frames.md#value-stack) shows as `int 1`.
4. At an instruction start, the eval loop keeps the stack top in its C local `stack_pointer` and saves it in
   `frame->stackpointer` only when the frame is left (a call, a return, an exception). So `frame->stackpointer`
   is stale while the frame runs: at the `CALL` stop, `print frame->stackpointer - $base` gives 3, the depth saved
   when `LOAD_NAME b` called into C, not the 4 items on the stack.

</details>

## Step 5: Compare with dis

Restart with the plain watchpoint of Step 2 and run `show-instr` at every stop. In gdb, a breakpoint's
`commands` list runs at each hit, so one `continue` per line is enough:

```
(gdb) watch -l frame->instr_ptr
(gdb) commands
> silent
> show-instr
> end
(gdb) continue
```

and keep pressing Enter, which repeats `continue`. The stops:

| Stop | `show-instr` | `dis` at that offset |
|---|---|---|
| | (none) | 0 `RESUME 0` |
| 1 | offset 4: `LOAD_CONST 0`, stack empty | 4 `LOAD_CONST 0` |
| 2 | offset 6: `MAKE_FUNCTION 0`, `[0] <code ...> (borrowed)` | 6 `MAKE_FUNCTION` |
| 3 | offset 8: `STORE_NAME 0`, `[0] <function ...> (owned)` | 8 `STORE_NAME 0 (add)` |
| 4 | offset 10: `LOAD_SMALL_INT 1` | 10 `LOAD_SMALL_INT 1` |
| 5 | offset 12: `STORE_NAME 1`, `[0] 1 (immortal)` | 12 `STORE_NAME 1 (a)` |
| ... | ... | ... |
| 12 | offset 26: `CALL 2`, four items | 26 `CALL 2` |
| | (none: `add` runs in another frame) | |
| 13 | offset 34: `STORE_NAME 3`, `[0] 3 (immortal)` | 34 `STORE_NAME 3 (c)` |
| 14 | offset 36: `LOAD_COMMON_CONSTANT 7` | 36 `LOAD_COMMON_CONSTANT 7 (None)` |
| 15 | offset 38: `RETURN_VALUE 0` | 38 `RETURN_VALUE` |

Each stop shows the stack *before* the instruction runs, so `STORE_NAME a` sees the `1` that `LOAD_SMALL_INT`
pushed. Offsets and opcodes match `dis` exactly, and two things are missing: `RESUME` (Step 2) and every
instruction of `add`, because the watchpoint is on the module frame's `instr_ptr` only. Step 6 fixes the second.

### Exercises

1. Count the stops with `awatch` instead of `watch`. Which stops are added, and how would you drop the ones that
   are not instruction starts?
2. `dis` shows `MAKE_FUNCTION` with no argument but `show-instr` prints `0`. Who is right?
3. At the `STORE_NAME c` stop, the value 3 is `immortal`. Change `add.py` so that the result is not immortal, and
   predict what `show-instr` prints.

<details><summary>Answers</summary>

1. With `awatch`, `RESUME` at offset 0 appears, at its prologue line `generated_cases.c.h:10771`, and so do
   accesses that are not instruction starts, at other lines. The tracker keeps a stop only when the PC's line is
   one of the prologue lines from the cases metadata ([tracker.md](specs/tracker.md#instruction-starts)).
2. Both. Every code unit has an `arg` byte; `MAKE_FUNCTION` simply does not use it (in `dis`, `arg` is `None` for
   instructions below `HAVE_ARGUMENT`). SPyC follows `dis` and shows no argument for those
   ([frames.md](specs/frames.md#arguments)).
3. For example `a = 1000` and `b = 2000`: the sum 3000 is above the small-int cache (up to 1024), so it is a new
   object and the stack owns it: `3000 (owned, bits=0x...0)`, with bit 0 clear.

</details>

## Step 6: Follow a call through tstate->current_frame

`tstate->current_frame` (`Include/cpython/pystate.h:135`) always points at the frame that is running.
Every frame change writes it: a call, a return, a generator resuming or yielding, an exception unwinding. Stop at
`CALL` as in Step 3, then watch it:

```
(gdb) delete
(gdb) print tstate->current_frame
$17 = (struct _PyInterpreterFrame *) 0x7ffff7fb0020
(gdb) watch -l tstate->current_frame
(gdb) continue

Hardware watchpoint 4: -location tstate->current_frame

Old value = (struct _PyInterpreterFrame *) 0x7ffff7fb0020
New value = (struct _PyInterpreterFrame *) 0x7ffff7fb0090
0x000055555585b80d in _PyEval_EvalFrameDefault (tstate=..., frame=0x7ffff7fb0020, throwflag=0)
    at Python/generated_cases.c.h:1841
1841	                    DISPATCH_INLINED(new_frame);
```

`DISPATCH_INLINED` (`Python/ceval_macros.h:222`) sets `frame = tstate->current_frame = (NEW_FRAME)` and jumps to
the `start_frame` label of the same C function. A Python-to-Python call does not call `_PyEval_EvalFrameDefault`
again: run `bt` and you will find a single eval loop frame. Now look closely:

```
(gdb) print tstate->current_frame
$18 = (struct _PyInterpreterFrame *) 0x7ffff7fb0090
(gdb) print frame
$19 = (_PyInterpreterFrame *) 0x7ffff7fb0020
(gdb) print ((PyCodeObject *)(tstate->current_frame->f_executable.bits & ~3))->co_name
$20 = 'add'
(gdb) print tstate->current_frame->previous
$21 = (struct _PyInterpreterFrame *) 0x7ffff7fb0020
```

The C local `frame` still points at the caller: the CPU reports the watchpoint right after the store to
`tstate->current_frame`, before the store to `frame`. `watch -l frame->instr_ptr` here would watch the module frame
again, and you would miss all of `add`. Watch through `tstate` instead, with an access watchpoint so that
`add`'s `RESUME` is not missed:

```
(gdb) awatch -l tstate->current_frame->instr_ptr
(gdb) continue
... at Python/generated_cases.c.h:13205
13205	            next_instr = frame->instr_ptr;
(gdb) show-instr
add offset 0: RESUME 0
value stack, -16 item(s), top first:
(gdb) continue
... at Python/generated_cases.c.h:10771
10771	            next_instr += 2;
(gdb) show-instr
add offset 0: RESUME 0
value stack, 0 item(s), top first:
(gdb) continue
(gdb) show-instr
add offset 4: LOAD_FAST_BORROW_LOAD_FAST_BORROW 1
value stack, 0 item(s), top first:
(gdb) continue
(gdb) show-instr
add offset 6: BINARY_OP 0
value stack, 2 item(s), top first:
  [1] 2 (immortal, bits=0x555555caf7d1)
  [0] 1 (immortal, bits=0x555555caf7b1)
(gdb) continue
(gdb) show-instr
add offset 18: RETURN_VALUE 0
value stack, 1 item(s), top first:
  [0] 3 (immortal, bits=0x555555caf7f1)
(gdb) continue

Hardware watchpoint 4: -location tstate->current_frame

Old value = (struct _PyInterpreterFrame *) 0x7ffff7fb0090
New value = (struct _PyInterpreterFrame *) 0x7ffff7fb0020
... at Python/generated_cases.c.h:11018
11018	                frame = tstate->current_frame = dying->previous;
```

The first stop is a read in the `start_frame` label, not an instruction start, and its stack depth of -16 is
garbage: the `stack_pointer` local still belongs to the caller. This is the stop that the prologue-line filter
drops. The stack base of `add` is `localsplus[2]`, after `x` and `y`. On the return, `tstate->current_frame` goes
back to the module frame, and the caller resumes at `instr_ptr + return_offset`.

These are the tracker's two watchpoints, by hand. What the tracker adds: it moves the instruction watchpoint to each
new script frame, deletes it when the frame is left for library code, because a returned frame's memory is reused at
once, and filters the frame watchpoint with a condition on `co_filename` ([tracker.md](specs/tracker.md#frame-changes)).

### Exercises

1. At the `DISPATCH_INLINED` stop, print `frame->return_offset` of the module frame. What is it, and how does it
   lead the caller to `STORE_NAME c`? Find `LOAD_IP` in `Python/ceval_macros.h`.
2. Write `viamap.py`: the same `add`, then `c = list(map(add, [1], [2]))`. Break on `_PyEval_EvalFrameDefault` after
   `run_eval_code_obj`, `continue` once more, and run `bt` and `py-bt`. How many eval loop C frames are there now,
   and why is this call not inlined?
3. After `add` returns, its frame's memory is free. What would `awatch -l tstate->current_frame->instr_ptr`, set while
   `add` ran, report if the script called another function right after?

<details><summary>Answers</summary>

1. `4`, set just before `DISPATCH_INLINED` (`frame->return_offset = 4u;` at `generated_cases.c.h:1840`).
   When `add` returns, `RETURN_VALUE` runs `LOAD_IP(frame->return_offset)` (`bytecodes.c:1586`), and `LOAD_IP` is
   `next_instr = frame->instr_ptr + (OFFSET)` (`ceval_macros.h:445`): `CALL` at offset 26 plus 4 code units is
   offset 34, `STORE_NAME c`. The four units are `CALL` and its three caches.
2. Two `_PyEval_EvalFrameDefault` frames: the module's at the bottom, and `add`'s at the top, called from C through
   `map_next` (`Python/bltinmodule.c`), `_PyFunction_Vectorcall` and `_PyEval_Vector`. `map` is C code, so it calls
   the Python function the C way, which starts a new eval loop. `py-bt` still shows two Python frames, `add` and
   `<module>`. This is the mixed call stack that SPyC shows ([frames.md](specs/frames.md)).
3. The next frame is usually pushed at the same address, so the watchpoint would fire for whatever function runs
   there, script or library, and report its instructions as `add`'s. This is the bug that spike S7 found, and why the
   tracker deletes the instruction watchpoint when the watched frame is left for library code
   ([tracker.md](specs/tracker.md#frame-changes)).

</details>

## Step 7: Watch an instruction specialize

`dis` showed `BINARY_OP`, and that is what ran in Step 6. The specializing interpreter rewrites instructions in
`co_code_adaptive` once it has seen their operands. Write `twice.py`:

```python
def add(x, y):
    return x + y

add(1, 2)
add(3, 4)
```

`BINARY_OP` is the macro `_SPECIALIZE_BINARY_OP + ... + _BINARY_OP + ...` (`Python/bytecodes.c:5940`). Its first
part calls `_Py_Specialize_BinaryOp` when its counter triggers, then `DISPATCH_SAME_OPARG()`, which runs the
instruction at the same address again (`ceval_macros.h:215`). Stop there, after startup, which specializes code
of its own:

```
(gdb) break run_eval_code_obj
(gdb) run
(gdb) break _Py_Specialize_BinaryOp
(gdb) continue
(gdb) up
(gdb) show-instr
add offset 6: BINARY_OP 0
value stack, 2 item(s), top first:
  [1] 4 (immortal, bits=0x555555caf811)
  [0] 3 (immortal, bits=0x555555caf7f1)
(gdb) awatch -l tstate->current_frame->instr_ptr
(gdb) continue
... at Python/generated_cases.c.h:178
178	            next_instr += 6;
(gdb) show-instr
add offset 6: BINARY_OP_ADD_INT 0
value stack, 2 item(s), top first:
  [1] 4 (immortal, bits=0x555555caf811)
  [0] 3 (immortal, bits=0x555555caf7f1)
```

`up` selects the eval loop's C frame, so `show-instr` reads its `frame` and `stack_pointer`. The second call
specialized `BINARY_OP` into `BINARY_OP_ADD_INT` and ran it at the same offset with the same stack: a
**re-dispatch** ([tracker.md](specs/tracker.md#re-dispatch)). It wrote the same `instr_ptr` value, so only an access
watchpoint sees it.

### Exercises

1. Run `twice.py` without gdb, and print `[i.opname for i in dis.get_instructions(add, adaptive=True)]` after each
   call. When does `BINARY_OP` change, and what else changed?
2. Why did the first call run `BINARY_OP` without specializing? Find the counter's initial value in
   `Include/internal/pycore_code.h`.
3. Why does SPyC's tracker avoid `sys.monitoring`, even though it would give per-instruction events for free?

<details><summary>Answers</summary>

1. After the first call: `RESUME_CHECK`, `LOAD_FAST_BORROW_LOAD_FAST_BORROW`, `BINARY_OP`, `RETURN_VALUE`. After the
   second and later calls: `BINARY_OP_ADD_INT`. `RESUME` became `RESUME_CHECK` already on the first call.
2. The warmup counter starts at `ADAPTIVE_WARMUP_VALUE`, 1 (`pycore_code.h:454`). The first execution counts it
   down (`ADVANCE_ADAPTIVE_COUNTER`); the second finds it triggered and specializes.
3. Monitoring changes what runs: with LINE events the first instruction of every line runs in its generic form,
   and with INSTRUCTION events nothing is specialized (spike S0, [tracker.md](specs/tracker.md#why-not-sysmonitoring)).
   You would never see `BINARY_OP_ADD_INT`. Watchpoints read memory the interpreter writes anyway, so the program
   runs exactly as it would without SPyC.

</details>

## From the spike to SPyC

| In the spike | In SPyC | Spec | Roadmap task |
|---|---|---|---|
| The image | `Dockerfile`, with the release tarball and its SHA-256 | [packaging](specs/packaging.md#docker-image) | 2 |
| `break _PyEval_EvalFrameDefault` until the script's frame | `Tracker.start()`, matching `co_filename` | [tracker: start](specs/tracker.md#start) | 6 |
| `awatch -l ...->instr_ptr`, prologue lines | The instruction watchpoint and its filter | [tracker: instruction starts](specs/tracker.md#instruction-starts) | 6 |
| `_PyOpcode_OpName`, cache sizes, stack effects | The cases metadata, generated from `bytecodes.c` | [cases](specs/cases.md) | 4, 5 |
| `show-instr`'s stack decoding | `FrameReader` and the Value stack pane | [frames: value stack](specs/frames.md#value-stack) | 7, 8 |
| `watch -l tstate->current_frame` | The frame watchpoint, its condition and `$spyc_left` | [tracker: frame changes](specs/tracker.md#frame-changes) | 10 |
| `bt` and `py-bt` | The mixed call stack | [frames](specs/frames.md) | 11 |
| The re-dispatch of `BINARY_OP` | `Stop.reason == 'redispatch'` | [tracker: re-dispatch](specs/tracker.md#re-dispatch) | 6 |

## Learn more

Every link was opened when this guide was written. CPython links point at the `v3.15.3` tag, because the internals
change between versions; when the supported version changes, open them at the new tag.

**CPython internals**

- [InternalDocs/README.md](https://github.com/python/cpython/blob/v3.15.3/InternalDocs/README.md): the index of
  CPython's own internals documentation. Start here.
- [InternalDocs/interpreter.md](https://github.com/python/cpython/blob/v3.15.3/InternalDocs/interpreter.md): the
  bytecode interpreter. Read "Instruction decoding", "Inline cache entries", "The evaluation stack",
  "Python-to-Python calls", "Specialization" and "Families of instructions".
- [InternalDocs/frames.md](https://github.com/python/cpython/blob/v3.15.3/InternalDocs/frames.md): frame layout,
  `localsplus`, the base frame and "The Instruction Pointer".
- [InternalDocs/stackrefs.md](https://github.com/python/cpython/blob/v3.15.3/InternalDocs/stackrefs.md): `_PyStackRef`,
  its tagging and "Tagged integers on the stack".
- [InternalDocs/code_objects.md](https://github.com/python/cpython/blob/v3.15.3/InternalDocs/code_objects.md): code
  objects and the location table that maps offsets to lines.
- [InternalDocs/generators.md](https://github.com/python/cpython/blob/v3.15.3/InternalDocs/generators.md): how
  generator frames are saved and resumed, for the next spike.
- [Python/bytecodes.c](https://github.com/python/cpython/blob/v3.15.3/Python/bytecodes.c): the readable definition
  of every instruction, its stack effect and its family.
- [Python/generated_cases.c.h](https://github.com/python/cpython/blob/v3.15.3/Python/generated_cases.c.h): what the
  eval loop really runs, generated from `bytecodes.c`; the prologue lines are here.
- [Python/ceval_macros.h](https://github.com/python/cpython/blob/v3.15.3/Python/ceval_macros.h): `DISPATCH_INLINED`,
  `DISPATCH_SAME_OPARG`, `LOAD_IP`.
- [Include/internal/pycore_interpframe_structs.h](https://github.com/python/cpython/blob/v3.15.3/Include/internal/pycore_interpframe_structs.h)
  and [Include/internal/pycore_stackref.h](https://github.com/python/cpython/blob/v3.15.3/Include/internal/pycore_stackref.h):
  the frame struct and the tag bits used above.
- [Debugging C API extensions and CPython Internals with GDB](https://docs.python.org/3/howto/gdb_helpers.html):
  the `py-bt`, `py-list` and `py-print` commands and the pretty-printers of `libpython.py`;
  [Tools/gdb/libpython.py](https://github.com/python/cpython/blob/v3.15.3/Tools/gdb/libpython.py) is the code itself.

**The dis module**

- [dis: Disassembler for Python bytecode](https://docs.python.org/3.15/library/dis.html): the instruction reference,
  the `adaptive` and `show_caches` options, and the command line (`-C`, `-O`, `-P`, `-S`).

**gdb**

- [Setting Watchpoints](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Set-Watchpoints.html): `watch -l`,
  `rwatch`, `awatch`, hardware and software watchpoints, `can-use-hw-watchpoints`.
- [Convenience Variables](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Convenience-Vars.html) and
  [Convenience Functions](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Convenience-Funs.html): `$code`,
  `$spyc_left`, and built-in functions such as `$_streq`.
- [Python API](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Python-API.html): the index of gdb's Python
  API. The parts this guide used:
  [Values From Inferior](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Values-From-Inferior.html)
  (`gdb.Value`, `cast`, `dereference`, `gdb.parse_and_eval`),
  [CLI Commands In Python](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/CLI-Commands-In-Python.html)
  (`gdb.Command`),
  [Functions In Python](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Functions-In-Python.html)
  (`gdb.Function`) and
  [Breakpoints In Python](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Breakpoints-In-Python.html)
  (`gdb.Breakpoint`, `WP_ACCESS`, `BP_ACCESS_WATCHPOINT`, and the `stop` method that SPyC's watchpoints use).
- In gdb itself, always matching the installed version: `help watch`, `help awatch`, `help commands`,
  `python help(gdb.Value)`.

**ptrace and hardware debug registers**

- [ptrace(2)](https://www.man7.org/linux/man-pages/man2/ptrace.2.html): the system call gdb is built on: attaching,
  stopping, reading memory, the tracee's USER area where the debug registers are set, and the access rules
  (`CAP_SYS_PTRACE`, Yama's `ptrace_scope`).
- [x86 debug register](https://en.wikipedia.org/wiki/X86_debug_register): DR0 to DR3 hold up to four addresses,
  DR7 sets each one's condition (execute, write, read and write) and length (1, 2, 4 or 8 bytes), and DR6 says
  which fired. This is why gdb can watch only four locations in hardware.

**Pygments**

- [Introduction and Quickstart](https://pygments.org/docs/quickstart/): lexers, formatters and
  `highlight(code, lexer, formatter)`, which the C and Python panes use for colors.
- [Available formatters](https://pygments.org/docs/formatters): `TerminalFormatter` and `Terminal256Formatter`, the
  ANSI formatters for a terminal.

**Docker and SYS_PTRACE**

- [Running containers: runtime privilege and Linux capabilities](https://docs.docker.com/reference/run/#runtime-privilege-and-linux-capabilities):
  `--cap-add`, and `SYS_PTRACE` among the capabilities not granted by default.
- [Seccomp security profiles for Docker](https://docs.docker.com/engine/security/seccomp/): why `ptrace` was blocked
  by the default profile only on kernels before 4.8.
- [capabilities(7)](https://man7.org/linux/man-pages/man7/capabilities.7.html): what `CAP_SYS_PTRACE` allows.
