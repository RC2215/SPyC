# CLAUDE.md

Guidance for Claude when working on SPyC. Read it fully before changing anything.

SPyC is a terminal debugger for CPython 3.15 on Linux that steps through a Python script
and dives into the CPython C code that runs each line. Built on gdb.
Slogan: **More than Python, less than C.**

The project must read as if RC2215 wrote it. Match the existing style exactly,
and when in doubt, copy the patterns of [rc2215/clique](https://github.com/rc2215/clique).

## Source of truth

- [docs/design.md](docs/design.md) describes the architecture and the v1 scope.
- [docs/decisions.md](docs/decisions.md) records settled decisions. Do not reopen them.
- A change that alters the architecture, the scope or a decision updates those docs first, in the same PR.
- Anything listed as out of scope for v1 is not built, even partially, without an updated design doc.

## Workflow

- `main` is protected by convention. Never commit or push to it.
- Never create a PR unless RC2215 explicitly asks for one. Commit and push to the branch, then stop.
- One goal per branch and, when asked, one PR per goal. Keep PRs small and reviewable.
- RC2215 reviews and merges every PR. Never merge.
- Every change comes with tests. A PR with red CI is not done.

### Commit messages

- A short subject line in sentence case, no trailing period, e.g. `Basic implementation`, `Add debug build fetcher`.
- A body only when the reason is not obvious from the diff. Plain sentences, wrapped at 72.
- End with exactly one trailer, `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, after a blank line.
  No links: no `Claude-Session` URL, no generated-by lines.

### Pull requests

- A PR holds exactly one commit. Fold follow-up changes into it (`git commit --amend`) and push with `--force-with-lease`.
- The description covers only the changes, written as a developer would: what changed and why, and what to check.
- No attribution: no "Requested by" line, no project-thread link, no "Generated with Claude Code" footer.

## Commands

```bash
poetry install                         # set up the environment
poetry run pre-commit run --all-files  # ruff check, ruff format, mypy, poetry checks
poetry run pytest                      # unit tests
poetry run pytest -m gdb               # integration tests, need gdb and the debug CPython
```

Run pre-commit and the unit tests before every commit.

## Layout

Flat layout, no `src/`. Distribution name `rc-spyc`, import name `rc_spyc`, command `spyc`.
The product is written **SPyC** in prose.

The code runs in three different interpreters. Keep the boundaries strict:

| Part | Runs in | May import |
|---|---|---|
| `rc_spyc/` (CLI, fetcher, session, TUI) | the user's Python, >= 3.10 | stdlib and declared dependencies |
| `rc_spyc/gdb/` | gdb's embedded Python, >= 3.10 | stdlib, `gdb`, CPython's `libpython.py` |
| `rc_spyc/_bootstrap.py` | the debugged CPython 3.15 | stdlib only |

Never import a third-party package (`click`, `textual`, ...) from `rc_spyc/gdb/` or `_bootstrap.py`.
Never import `gdb` outside `rc_spyc/gdb/`.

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
- Errors shown to the user derive from one base, `SpycException(ClickException)`, in `exceptions.py`.
  Inside gdb commands raise `gdb.GdbError`. Messages are short, sentence case, no trailing period,
  and name the value: `f'{version=} is not a supported CPython version'`, `f'A breakpoint at {location!r} already exists'`.
- `assert` only for internal invariants, never for user input.
- Prefer early returns and the walrus operator where it reads well:
  `if (frame := self._current_frame()) is None:`.
- Prefer `pathlib.Path` for new code.
- No comments that restate the code. A comment explains why.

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

- First line is an imperative sentence ("Wrap", "Register", "Display"). A main class may open with a short tagline.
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
- Runtime dependencies are bounded: `"click>=8.4.0,<9.0.0"`. Dev dependencies use carets in `[tool.poetry.group.dev.dependencies]`.
- pre-commit hooks are pinned to commit SHAs with a `# frozen: vX.Y.Z` comment.
- Workflows are `.github/workflows/<name>.yaml` (not `.yml`): `pre-commit.yaml`, `tests.yaml`.
  Actions pinned to a SHA with a version comment, `permissions: contents: read`, a `concurrency` group,
  `timeout-minutes`, and `persist-credentials: false` on checkout.

## Docs

README follows the clique README: centered logo, `# SPyC`, `> More than Python, less than C.`,
a short bold-name introduction, badges, table of contents, Key Features (bold label and one line each),
Requirements, Installation, Usage Example, License. Plain and short. No emoji.

## Licensing

SPyC is MIT. Do not commit CPython code (PSF license) to this repository.
`libpython.py` and the debug CPython build are downloaded at first run.
