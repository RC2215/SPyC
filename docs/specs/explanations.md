# Explanations

`rc_spyc/gdb/explain.py` reads `rc_spyc/gdb/explanations.json`; `tools/explanations/` holds the checks that keep it
right. The explanations are short English texts written ahead of time, one per symbol, shown in a dim line under
the pane they belong to. Nothing is generated at run time.

## What is covered

The inventory, generated from the 3.15.3 build by `tools/explanations/inventory.py` (symbol names only), lists the
candidates:

| Kind | Key | Count (3.15.3) | Shown under |
|---|---|---|---|
| `instruction` | Opcode name: generic and specialized, as in the metadata's `instructions` (pseudo-ops excluded) | 122 generic, 91 specialized, plus `INSTRUMENTED_LINE` | Bytecode |
| `uop` | Micro-op name, only where it says more than its instruction | up to 243 | C, in the eval loop |
| `macro` | A C macro or helper that recurs in `bytecodes.c` (`EXIT_IF`, `DEOPT_IF`, `PyStackRef_CLOSE`, ...) | 52 | C, when the current line uses it |
| `function` | A C function `cdive` lands on often | about 40 | C, in that function |
| `concept` | An idea the value stack shows without naming it | 5 | Value stack |
| `skip` | The entries for lines that are safe to skip: `skip` and `skip-dsl` | 2 | C, on a dim line |

v1 covers what the corpus reaches: about 60 instructions, the 20 most frequent `cdive` landings, the concepts and
the skip entries, about 90 entries. v1.1 completes the instructions, about 300 entries in all; for the other kinds
the inventory's tier A is the list, and an entry is added later only with its checks
([roadmap](../roadmap.md)).

- **Functions:** the list comes from a corpus, `tests/corpus/*.py` (a loop, a function call, a class, a dict,
  a comprehension, string formatting, an exception, a generator, an import). The tool `tools/explanations/landings.py`
  runs `cdive` on every instruction of the corpus and counts where it lands. The most frequent landings, up to 40,
  get an entry.
- **Concepts** are the five with a trigger on the value stack, checked in order, and the first match is shown:
  a tagged int (`tagged-int`), an immortal object (`stackref-immortal`), a borrowed reference
  (`stackref-borrowed`), a `NULL` (`stack-null`), a value marked new (`value-stack`). A concept without a trigger
  would never be shown, so there is none.
- **Instruction instrumented for a breakpoint:** the `INSTRUMENTED_LINE` entry, shown with the original instruction's.

## Form

- At most 2 lines of the 100-column screen: 200 characters, plain text, no Markdown.
- Says what the symbol does and why it is interesting to a Python developer. Does not repeat the symbol's name,
  which the screen already shows before it.
- Present tense, no "we", no "simply" or "just".
- `assert`, statistics (`STAT_INC`) and free-threaded-only code (`#ifdef Py_GIL_DISABLED`) share the `skip` entry,
  which says that these lines do nothing in this build. The DSL lines (`DEAD(...)`, `INPUTS_DEAD()`, `SYNC_SP()`)
  share `skip-dsl`, which says that they tell the code generator how the stack changes and are not C at all.

## File

`rc_spyc/gdb/explanations.json`, UTF-8, shipped in the package. It is SPyC's own text (MIT).

```json
{
  "version": 1,
  "cpython": "3.15",
  "entries": {
    "BINARY_OP_ADD_INT": {
      "kind": "instruction",
      "text": "Adds two ints. CPython saw that both sides were compact ints, of one 30-bit digit, so it swapped the generic BINARY_OP for this fast path; any other value sends it back.",
      "evidence": [
        {"file": "Python/bytecodes.c", "fingerprint": "f804590518c7"}
      ],
      "snippet": "total = 0\nfor i in range(3):\n    total += i",
      "reaches": "BINARY_OP_ADD_INT",
      "reviews": 2
    }
  }
}
```

| Field | Content |
|---|---|
| `kind` | One of the kinds above |
| `text` | The explanation |
| `evidence` | The source lines its claims rest on: a file of the CPython tree and the fingerprint of one line, the first 12 hex digits of the SHA-256 of the line with all whitespace removed. Each line must lie inside the symbol's own definition (below) |
| `snippet` | A short Python script that reaches the symbol |
| `reaches` | What the snippet reaches: an instruction or micro-op name, or a C function |
| `reviews` | The number of independent reviews that agreed with the entry, 0 to 2 |

The evidence is a fingerprint, not a quote, so the package and the repository hold no CPython source text
(see [Licensing](../design.md#licensing)). `tools/explanations/show.py` prints the lines behind each fingerprint
from the local source tree, for writing and reviewing.

## Checks

| Check | Kind | Fails when |
|---|---|---|
| Schema | unit | A field is missing, the kind is unknown, the text is over 200 characters or empty |
| Symbols | unit, with the CPython source | The key is not an instruction or micro-op of the metadata, not a macro defined in the tree, or not a C function defined in the tree |
| Evidence | unit, with the CPython source | No line of `file` inside the symbol's own range has the fingerprint. The range of an instruction or micro-op is its definition in `bytecodes.c`, from the metadata ([cases.md](cases.md#interface)); of a function, its body, from the line table of the build; of a macro, its `#define`; of a concept, the lines named in the entry as `file:first-last`. A fingerprint of `DISPATCH();` or `}` matches hundreds of lines of the file, but rarely one inside the right range |
| Reach | `@pytest.mark.gdb` | Running the snippet under SPyC never reaches `reaches` (an instruction start, or a breakpoint on the C function) |
| Coverage | unit, with the CPython source | In v1 it never fails: it reports the instructions of the metadata with no entry. In v1.1 it fails on any. `CACHE`, `RESERVED` and `ENTER_EXECUTOR` (never run in this build) are exempt |
| Reviews | unit | An entry has `reviews` below 2 |

The checks that need the CPython source run inside the Docker image and in the `gdb` CI job, where the source is.
They are what moving to a new CPython runs first: every fingerprint that no longer matches names an entry to
re-check.

## Writing and review

1. Entries are written in batches of about 30, each batch on its own branch.
2. Each entry is reviewed by two independent reviews, each with the source lines of its evidence, its snippet's
   output under SPyC, and nothing else. A review answers: is every claim backed by the evidence, is it right for this
   build, does it use CPython's terms in CPython's sense, is it useful to a Python developer. The terms that are
   easy to mix up are listed in the review prompt: a *compact* int (one 30-bit digit,
   `_PyLong_CheckExactAndCompact`) is not a *small* int (the cache of -5 to 1024, `_PY_NSMALLPOSINTS` is 1025), and an
   *immortal*, a *borrowed* and a *deferred* reference are three different things. An entry is kept when both agree; it is rewritten once when one does
   not, and dropped when it fails again, leaving the code to speak for itself.
3. The maintainer reviews the first ten entries to set the style, before the first batch is merged.
4. The start screen's footer says once: `Explanations were written with AI and checked against the CPython source.
   Report a wrong one: https://github.com/RC2215/SPyC/issues`.

## Interface

```python
class Explanations:
    """
    The explanation data of one CPython version.

    :param path: The explanations file. Defaults to the one in the package.
    """

    def get(self, key: str) -> str | None: ...
    def for_line(self, text: str) -> str | None: ...
    def for_stack(self, stack: tuple[StackValue, ...]) -> str | None: ...
```

- `get()` returns the text of an instruction, micro-op, function or concept, or `None`.
- `for_line()` returns the entry of the first macro the C line uses, or the `skip` or `skip-dsl` entry for a dim
  line.
- A missing explanation is never an error: the pane shows the code alone.

## Examples

```
Example: instruction entry
  Given: the shipped file
  Then get('BINARY_OP_ADD_INT') is a text of at most 200 characters that does not contain 'BINARY_OP_ADD_INT'
```

```
Example: evidence check
  Given: an entry whose fingerprint is of "EXIT_IF(!_PyLong_CheckExactAndCompact(value_o));"
  When: the evidence check runs on the 3.15.3 source
  Then it passes
  And with one character of the line changed in a copy of the tree, it fails and names the entry
```

```
Example: macro on a line
  Given: the C line "EXIT_IF(!_PyLong_CheckExactAndCompact(value_o));"
  Then for_line() is the EXIT_IF entry
  And for "assert(PyLong_CheckExact(left_o));" it is the skip entry
```

```
Example: concept on the stack
  Given: a value stack with int 1000001, tagged but not immortal, on top
  Then for_stack() is the borrowed-reference concept
  And with int 1, an immortal small int, on top instead, it is the immortal concept
```

```
Example: evidence in the wrong place
  Given: an entry for BINARY_OP_ADD_INT whose only fingerprint is of "DISPATCH();"
  When: the evidence check runs
  Then it fails: the line is not inside the definition of BINARY_OP_ADD_INT or its micro-ops
```

```
Example: coverage
  Given: the metadata of 3.15.3
  Then every generic and specialized instruction of the metadata, except CACHE, RESERVED and ENTER_EXECUTOR,
  has an entry, including JUMP_BACKWARD_NO_JIT
```
