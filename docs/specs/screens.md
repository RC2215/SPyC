# Screens

The approved screens, as text, at 100 columns and without colors. They are the reference for
[state-and-render.md](state-and-render.md); the colored mock-ups were reviewed by the maintainer before the specs were written.
The script is `tests/scripts/loop.py`:

```python
total = 0
for i in range(3):
    total += i
print(total)
```

## pystep

After `pn` to line 3 in the third iteration.

```
Python · loop.py:3
  1 total = 0
  2 for i in range(3):
▶ 3     total += i
  4 print(total)
locals: total = 1, i = 2

Call stack (Python + C)
c   generated_cases.c.h:9837     _PyEval_EvalFrameDefault
py  loop.py:3                    <module>

Output (last 5 lines · output shows all)
(nothing printed yet)
spyc>
```

## opstep

After `on` to `BINARY_OP_ADD_INT`.

```
Python · loop.py:3
  2 for i in range(3):
▶ 3     total += i
  4 print(total)

Bytecode · line 3
    LOAD_NAME              total
    LOAD_NAME              i
▶   BINARY_OP_ADD_INT      +=                     specialized from BINARY_OP
    STORE_NAME             total
    JUMP_BACKWARD_NO_JIT   to FOR_ITER_RANGE      specialized from JUMP_BACKWARD
Adds two ints. CPython saw that both sides were compact ints, so it swapped the generic BINARY_OP for ...

C · Python/bytecodes.c:641 · _GUARD_TOS_INT + _GUARD_NOS_INT + _BINARY_OP_ADD_INT + _POP_TOP_INT ×2
  640         op(_GUARD_TOS_INT, (value -- value)) {
▶ 641             PyObject *value_o = PyStackRef_AsPyObjectBorrow(value);
  642             EXIT_IF(!_PyLong_CheckExactAndCompact(value_o));
  643         }
Checks that the top of the stack is still a compact int. EXIT_IF leaves the fast path if it is not.

Value stack · BINARY_OP_ADD_INT (left, right -- res)
▶ right          int    2   immortal     ← consumed
▶ left           int    1   immortal     ← consumed
  null_or_index  NULL
  iter           range_iterator

Call stack (Python + C)
c   generated_cases.c.h:178      _PyEval_EvalFrameDefault
py  loop.py:3                    <module>

Output (last 5 lines · output shows all)
(nothing printed yet)
spyc>
```

At an instruction start the C pane shows the first line the instruction will run; the gdb location in the call stack
is the prologue line where the tracker stopped.

## cdive

After `cdv` from `BINARY_OP_ADD_INT`. At the `c` level the Python pane shows the current line and the Bytecode pane
the current instruction only.

```
Python · loop.py:3
▶ 3     total += i

Bytecode
▶   BINARY_OP_ADD_INT  +=        inside _BINARY_OP_ADD_INT

C · Objects/longobject.c:3873 · _PyCompactLong_Add
 3870 _PyCompactLong_Add(PyLongObject *a, PyLongObject *b)
 3871 {
 3872     assert(_PyLong_BothAreCompact(a, b));
▶3873     stwodigits v = medium_value(a) + medium_value(b);
 3874     return medium_from_stwodigits(v);
 3875 }
Compact ints fit in one machine word, so the add is a plain C +; the result becomes a Python int again ...

Value stack (at the start of BINARY_OP_ADD_INT)
  right          int    2   immortal
  left           int    1   immortal
  null_or_index  NULL
  iter           range_iterator

Call stack (Python + C)
c   longobject.c:3873            _PyCompactLong_Add
c   generated_cases.c.h:217      _PyEval_EvalFrameDefault
py  loop.py:3                    <module>

Output (last 5 lines · output shows all)
(nothing printed yet)
spyc>
```

## Wide

From 160 columns, Python and Bytecode sit on the left and C on the right; Value stack, Call stack and Output share
the row below ([state-and-render.md](state-and-render.md#layout)).

## Changes from the mock-ups

- The call stack lists an eval loop frame above the Python frames it runs, as [frames.md](frames.md#mixed-call-stack)
  specifies; the Main mock-up had them the other way round.
- `JUMP_BACKWARD` is `JUMP_BACKWARD_NO_JIT` in a build without the JIT, and its target shows the target's current
  name, `FOR_ITER_RANGE`.
- Explanation texts above are placeholders; the real ones come from [explanations.md](explanations.md).
- Line numbers are the real ones of 3.15.3.
