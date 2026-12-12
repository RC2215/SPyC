# Style

The code, test, tooling and docs conventions of SPyC. Loaded by `CLAUDE.md`.

## Design principles

- **Small surface:** Export only what users need. Module-level internals (signals, registries, helpers) are private.
- **Few dependencies:** Add a dependency only when it carries real weight. No optional extras, no backports for
  stdlib features already in the minimum Python.
- **Standards first:** Use the standard mechanism (PEP 621 metadata, stdlib, the framework's own hooks)
  before a tool-specific or home-grown one.
- **Extend, do not wrap:** Build on the framework by subclassing and overriding its hooks, and delegate to `super()`.
  Expose extension points as injected classes (`reader_class: type[FrameReader] = FrameReader`) and overridable properties.
- **Dependencies point inward:** The UI depends on `Session`, never the reverse. The core returns plain state
  (`DebuggerState`) and never imports the CLI or the TUI, so each is tested on its own.
- **Fail early and precisely:** Validate arguments at construction time. Raise the package's own exception
  and name the offending values: `f'Unknown options for {command}: {", ".join(unknown)}'`.
- **Always clean up:** Anything started (a progress bar, a process, a breakpoint) is stopped in a `finally`
  or a context manager, even when the caller stops early.
- **Do not mutate inputs:** Copy what you change and build a new object.
- **Whitelists are constants:** Fixed sets of allowed names are `Final[frozenset[str]]`.
- **Quiet by default, honest when asked:** Logs go to stderr, colors only on a TTY, files are written in UTF-8.
  Verbosity rises with `-v`.

## Python style

Tooling enforces most of it: ruff (`B, E, F, I, UP, W, ICN`), ruff format with single quotes,
line length 120, mypy strict. The rest is convention:

- Single quotes. Double quotes only inside f-string expressions or when the text has a single quote.
- Modern syntax: `X | None`, `list[str]`, `from collections.abc import Callable, Iterator`.
- Type every function in the package. Constants are `Final`, class-level mappings are `ClassVar`.
- Relative imports inside the package. `__init__.py` re-exports the public API explicitly:
  `from .session import Session as Session`.
- Private modules and helpers start with an underscore: `_logger.py`, `_typing.py`, `_frame_file()`.
- Protocols and TypedDicts live in `_typing.py`.
- Each module that logs defines `_logger = logging.getLogger(__name__)` right after the imports.
  Use lazy `%s` arguments: `_logger.warning('Ignoring "%s": cannot apply for %s.', path, kind)`.
- Errors derive from one base, `SpycException(Exception)`, in `exceptions.py`, so the core does not depend on Click.
  The CLI turns a `SpycException` into a Click error at the boundary.
  Inside gdb commands raise `gdb.GdbError`. Messages are short, sentence case, no trailing period,
  and name the value: `f'{version=} is not a supported CPython version'`, `f'A breakpoint at {location!r} already exists'`.
- `assert` only for internal invariants, never for user input.
- Prefer early returns and the walrus operator where it reads well:
  `if (frame := self._current_frame()) is None:`.
- Prefer `pathlib.Path` for new code.
- In general, do not add comments. Make the code clear, elegant and Pythonic enough to need none.
  Add a comment only when it is really needed, and then it explains why, never what.

### Pythonic code

- Let the stdlib do the work: `string.Template`, `functools`, `contextlib`, `contextvars`, `collections.abc`.
- Derive variants from one generic method instead of repeating it:
  `track_start = partialmethod(_track, signal=_start)`.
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
- Per-run state lives in a `ContextVar` or on the owning object behind a property, never in a module global.
- Keep subclasses intact when building a copy: `obj.__class__(...)`, not the base class.
- `cast` only where the type checker cannot follow, never to silence a real mismatch.
- Small private helpers over long functions: a function does one thing and reads top to bottom.

### Docstrings

Public classes, functions and methods get a docstring. Private helpers usually do not.
Quotes on their own lines, reST fields, constructor parameters documented on the class:

```python
class Session:
    """
    A single debugging session.

    This class drives one gdb process over GDB/MI and keeps the latest debugger state.

    :param python: Path to the debug CPython that runs the script.
    :param script: Path to the Python script to debug.
    """


def fetch_build(version: str, cache_dir: Path | None = None) -> Path:
    """
    Download the debug CPython build for the given version, unless it is already cached.
    Note: The archive is verified against the checksum shipped with SPyC before it is unpacked.

    :param version: Exact CPython version, e.g. ``3.15.3``.
    :param cache_dir: Root of the cache. Defaults to ``$XDG_CACHE_HOME/spyc``.
    :return: Path to the ``python3.15`` executable of the build.
    """
```

- Functions and methods open with an imperative verb ("Wrap", "Register", "Display").
  Classes open with a noun phrase ("A single debugging session.").
- Reference other objects with ``:class:`Session` `` and ``:func:`fetch_build` ``.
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
- Runtime dependencies are bounded: `"click>=8.4.0,<9.0.0"`. Dev dependencies use carets in `[tool.poetry.group.dev.dependencies]`.
- mypy checks the package only (`files = ["rc_spyc"]`). Its pre-commit hook lists the runtime dependencies and
  `types-gdb` in `additional_dependencies` and uses `pass_filenames: false`.
- `rc_spyc._bootstrap` has a mypy override with `python_version = "3.15"`, because it uses `sys.monitoring`.
- pre-commit hooks are pinned to commit SHAs with a `# frozen: vX.Y.Z` comment.
- Workflows are `.github/workflows/<name>.yaml` (not `.yml`): `pre-commit.yaml`, `tests.yaml`.
  Actions pinned to a SHA with a version comment, `permissions: contents: read`, a `concurrency` group,
  `timeout-minutes`, and `persist-credentials: false` on checkout.
- The test matrix covers every supported Python, plus one job on the minimum dependency versions.
- A separate `gdb` job runs the integration tests on Ubuntu: gdb from apt, the debug build fetched by SPyC itself
  and kept in `actions/cache`.

## Docs

README layout: centered logo, `# SPyC`, the tagline as a `>` quote (`> More than Python, less than C.`),
a short bold-name introduction, badges, table of contents, Key Features (bold label and one line each),
Requirements, Installation, Usage Example, License. Plain and short. No emoji.
