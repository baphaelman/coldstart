+++
repo = "https://github.com/pallets/click"
commit = "08b803cf32ceb2ae6a772c62d5da42757a897d44"
image = "python:3.11-slim"
setup = "pip install -q uv==0.11.3 && uv sync --locked --no-default-groups --group tests"
test = "uv run --no-sync pytest tests/test_basic.py::test_basic_functionality"
expect = '1 passed'
sabotage = "sed -i 's/_(\"Show this message and exit.\")/_(\"Show this message.\")/' src/click/decorators.py"
watch = ["pyproject.toml", "uv.lock", ".github/workflows", "tests/conftest.py", "tests/test_basic.py", "src/click/decorators.py"]
+++

Click is a pure-Python library for building command-line interfaces with
decorators, with no runtime dependencies. It needs Python 3.11+
(`requires-python` in pyproject.toml), builds with flit_core, and pins its
development tools in `uv.lock`.

## Layout

- `src/click/core.py`: the model. `Context`, `Command`, `Group`,
  `CommandCollection`, `Parameter`, `Option`, `Argument`. Most behavior
  changes (parsing results, defaults, help output, errors) land here.
- `src/click/decorators.py`: `@command`, `@group`, `@option`, `@argument` and
  the ready-made options (`help_option`, `version_option`,
  `confirmation_option`, `password_option`).
- `src/click/parser.py`: the low-level argv parser (`_OptionParser`).
- `src/click/types.py`: parameter types (`Choice`, `IntRange`, `File`, `Path`,
  `Tuple`, `DateTime`, ...).
- `src/click/termui.py` and `_termui_impl.py`: `prompt`, `confirm`,
  `progressbar`, `echo_via_pager`, `style`. `utils.py`: `echo`, `open_file`,
  `get_app_dir`. `formatting.py`: `HelpFormatter`. `shell_completion.py`: bash,
  zsh, fish and PowerShell completion. `_compat.py` and `_winconsole.py`:
  platform and stream handling.
- `src/click/testing.py`: `CliRunner`, which the test suite and users invoke
  commands with.
- `tests/`: pytest. `conftest.py` provides a `runner` fixture (a `CliRunner`).
  One file per area (`test_options.py`, `test_arguments.py`, ...), plus
  `tests/test_types/`, `tests/test_utils/` and `tests/test_exceptions/` with one
  file per class or function.
- `tests/typing/`: `typing_*.py` files that are type-checked by mypy and
  pyright, not run by pytest.
- `docs/`: Sphinx with MyST; pages are Markdown. `CHANGES.md`: the changelog.
- `examples/`: small demo apps; ruff excludes them.

## Conventions

- Upstream CI runs `uv run --locked --no-default-groups --group dev tox run`
  per Python version (3.11 to 3.15, 3.15t, PyPy 3.11, Windows, macOS) and
  `tox run -e typing` (mypy strict, then `pyright --verifytypes click`).
- Style is enforced by pre-commit (`tox run -e style`): ruff check and ruff
  format, `uv-lock`, codespell, trailing whitespace and end-of-file fixers.
  Ruff's isort is set to `force-single-line`: one import per line.
  `import typing as t` is the required alias.
- `docs/contributing.md`: avoid ternary expressions (coverage cannot see both
  branches; use `if`/`else`), add no dependency the standard library can
  replace, and wrap Markdown at 80 columns.
- `CHANGES.md` lists changes under the unreleased version (8.6.0 here),
  using MyST roles such as ``{pr}`1234` ``, ``{issue}`1234` `` and
  ``{class}`Option` ``.
  Code docstrings carry `.. versionadded::` / `.. versionchanged::` notes.
- Tests build a command inline with decorators and call
  `runner.invoke(cli, [args])`, then assert on `result.output`,
  `result.exit_code` and `result.exception`.

## Traps

- `filterwarnings = ["error"]` in pyproject.toml: any warning, including a
  `DeprecationWarning` raised by Click itself, fails the test. Tests that
  exercise deprecated APIs wrap the call in
  `pytest.warns(DeprecationWarning, ...)`.
- `addopts = "-m 'not stress'"` deselects about 31,000 stress
  parametrizations; a full run shows them as deselected. Running them needs
  `-m stress --override-ini=addopts=` (or `tox run -e stress-py3.15`).
- The full suite is about 2,600 tests and finishes in seconds; the slow
  step is `uv sync`.
- `uv sync` installs every default group (dev, pre-commit, tests, typing)
  unless given `--no-default-groups --group tests`.
- Help output in tests is compared line by line
  (`result.output.splitlines() == [...]`), so wrapping or spacing
  changes in `formatting.py` break many tests at once.
- `tests/typing/` files are not collected by pytest; type errors there only
  show up under `tox run -e typing`.
