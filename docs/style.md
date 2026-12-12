# Style

The code, test, tooling and docs conventions of SPyC. Loaded by `CLAUDE.md`.

## Design principles

- **Small surface:** Export only what users need. Module-level internals (helpers, tables, gdb plumbing) are private.
- **Few dependencies:** Add a dependency only when it carries real weight. No optional extras, no backports for
  stdlib features already in the minimum Python.
- **Standards first:** Use the standard mechanism (PEP 621 metadata, stdlib, the framework's own hooks)
  before a tool-specific or home-grown one.
- **Extend, do not wrap:** Build on gdb's Python API by subclassing and overriding its hooks (`gdb.Command.invoke`,
  `gdb.Breakpoint.stop`), and delegate to `super()`.
- **Dependencies point inward:** The renderer depends on `DebuggerState`, never the reverse. Commands return plain
  state and never print, so stepping and drawing are each tested on its own.
- **Fail early and precisely:** Validate arguments at construction time. Raise the package's own exception
  and name the offending values: `f'Unknown options for {command}: {", ".join(unknown)}'`.
- **Always clean up:** Anything started (a process, a watchpoint, a breakpoint, a temporary directory) is stopped in a `finally`
  or a context manager, even when the caller stops early.
- **Do not mutate inputs:** Copy what you change and build a new object.
- **Whitelists are constants:** Fixed sets of allowed names are `Final[frozenset[str]]`.
- **Quiet by default, honest when asked:** Logs go to stderr, colors only on a TTY, files are written in UTF-8.
  Verbosity rises with `-v`.

## Python style

Tooling enforces most of it: ruff (`B, E, F, I, UP, W, ICN, SIM, C4, PERF, PL, RUF, PT`), ruff format with single quotes,
line length 120, mypy strict. The rest is convention:

- Single quotes. Double quotes only inside f-string expressions or when the text has a single quote.
- Modern syntax: `X | None`, `list[str]`, `from collections.abc import Callable, Iterator`.
- Type every function in the package. Constants are `Final`, class-level mappings are `ClassVar`.
- Relative imports inside the package. `__init__.py` re-exports the public API explicitly:
  `from .state import DebuggerState as DebuggerState`.
- Private modules and helpers start with an underscore: `_logger.py`, `_typing.py`, `_frame_file()`.
- Protocols and TypedDicts live in `_typing.py`.
- Each module that logs defines `_logger = logging.getLogger(__name__)` right after the imports.
  Use lazy `%s` arguments: `_logger.warning('Ignoring "%s": cannot apply for %s.', path, kind)`.
- Errors derive from one base, `SpycException(Exception)`, in `exceptions.py`.
  The launcher turns a `SpycException` into a short message and a non-zero exit at the boundary.
  Inside gdb commands raise `gdb.GdbError`. Messages are short, sentence case, no trailing period,
  and name the value: `f'{version=} is not a supported CPython version'`, `f'A breakpoint at {location!r} already exists'`.
- `assert` only for internal invariants, never for user input.
- Prefer early returns and the walrus operator where it reads well:
  `if (frame := self._current_frame()) is None:`.
- Prefer `pathlib.Path` for new code.
- In general, do not add comments. Make the code clear, elegant and Pythonic enough to need none.
  Add a comment only when it is really needed, and then it explains why, never what.

### Pythonic code

- Let the stdlib do the work: `functools`, `contextlib`, `collections.abc`, `dataclasses`, `pathlib`.
- Derive variants from one generic method instead of repeating it:
  `pynext = partialmethod(_pystep, scope='here')`.
- Lifecycles are context managers: `@contextmanager` with `try`/`finally`, so setup and cleanup sit together.
- Decorators keep the wrapped function's identity with `@wraps` / `update_wrapper`,
  and are typed precisely with `ParamSpec` and `Concatenate`.
- Iteration is lazy: wrap iterables in generators and pass through with `yield from`.
- Validate with set arithmetic and the walrus operator:
  `if unknown := set(options) - known: raise SpycException(...)`.
- Merge defaults with overrides using `|`: `attrs = defaults | overrides`.
- Build collections with comprehensions: `{alias: name for alias in aliases}`.
- Use unpacking for "one plus the rest": `for name in (main, *aliases):`.
- Defaults are one expression: `aliases = aliases or []`, `stream = stream if stream is not None else sys.stderr`.
- Check behaviour, not type: a `runtime_checkable` `Protocol` instead of a concrete class.
- Session state lives on the object that owns it (the `Session`, the `Tracker`), never in a module global.
- Keep subclasses intact when building a copy: `obj.__class__(...)`, not the base class.
- `cast` only where the type checker cannot follow, never to silence a real mismatch.
- Small private helpers over long functions: a function does one thing and reads top to bottom.

### Docstrings

Public classes, functions and methods get a docstring. Private helpers and exception classes usually do not.
Quotes on their own lines, reST fields, constructor parameters documented on the class:

```python
class Tracker:
    """
    The interpreter's current instruction.

    This class owns the watchpoint on the current frame's ``instr_ptr`` and moves it across calls and returns.

    :param script: Path to the Python script being debugged.
    """


def load_cases(python: Path, source_dir: Path, cache_dir: Path | None = None) -> Path:
    """
    Return the path of the build's metadata file, generating it unless it is already cached.
    Note: The metadata is derived from CPython's source, so it is generated locally and never shipped.

    :param python: The debug CPython.
    :param source_dir: Root of the CPython source tree that matches the build.
    :param cache_dir: Root of the cache. Defaults to ``$XDG_CACHE_HOME/spyc``.
    :return: The path of the metadata file.
    """
```

- Functions and methods open with an imperative verb ("Wrap", "Register", "Display").
  Classes open with a noun phrase ("The interpreter's current instruction.").
- Reference other objects with ``:class:`Tracker` `` and ``:func:`load_cases` ``.
- A module docstring only when the module carries a concept worth explaining,
  with a `Classes:` and `Functions:` summary at the end.

## Tests

- pytest, plain `test_*` functions, no test classes.
- Shared fixtures in `tests/conftest.py`, written with an explicit `scope='function'`.
- `pytest.mark.parametrize` for variations, `pytest.raises(..., match=...)` for errors.
- Tests are not type annotated and are not checked by mypy.
- Short, concrete names for values and helpers in tests.
- Unit tests must not need gdb or network. Integration tests that run a real script under gdb
  are marked `@pytest.mark.gdb` and assert where `cdive` lands and what the mixed stack shows.

## Tooling and CI

- Poetry with a PEP 621 `[project]` table and `poetry-core` as the build backend.
- Metadata lives in `[project]`. `[tool.poetry]` holds only what PEP 621 cannot (classifiers through `dynamic`).
- `requires-python = ">=3.10,<4.0"`. The package ships `py.typed` and the `Typing :: Typed` classifier.
- No runtime dependencies. Dev dependencies use carets in `[tool.poetry.group.dev.dependencies]`.
- mypy checks the package only (`files = ["rc_spyc"]`) and its pre-commit hook uses `pass_filenames: false`.
  Type stubs (`types-gdb`, `types-Pygments`) are added, to the dev dependencies and to the hook's
  `additional_dependencies`, by the first task whose code imports the package.
- pre-commit hooks are pinned to commit SHAs with a `# frozen: vX.Y.Z` comment.
- Workflows are `.github/workflows/<name>.yaml` (not `.yml`): `pre-commit.yaml`, `tests.yaml`.
  Actions pinned to a SHA with a version comment, `permissions: contents: read`, a `concurrency` group,
  `timeout-minutes`, and `persist-credentials: false` on checkout.
- The test matrix covers every supported Python for the launcher and the unit tests.
- The unit job enforces 90% line and branch coverage with pytest-cov (`[tool.coverage]` in `pyproject.toml`).
  Only the modules that import `gdb` and the scripts run by the target interpreter are omitted: the gdb job covers
  them. Everything else is measured, including the pure modules under `rc_spyc/gdb/`.
- A separate `gdb` job builds the Docker image, keeps it in the Actions cache, and runs the integration tests in it.

## Docs

README layout: centered logo, `# SPyC`, the tagline as a `>` quote (`> More than Python, less than C.`),
a short bold-name introduction, badges, table of contents, Key Features (bold label and one line each),
Requirements, Installation, Usage Example, License. Plain and short. No emoji.
