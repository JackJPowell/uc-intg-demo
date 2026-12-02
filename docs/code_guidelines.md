# Code Style

Use Ruff for linting, import sorting, and formatting. Configuration lives in
`pyproject.toml`: 120-character lines, double quotes, and rules `E4`, `E7`, `E9`,
`F`, and `I`. Ruff and mypy target Python 3.11, the minimum supported version in
`requires-python`. Local development and CI use Python 3.14 from `.python-version`.

## Tooling

Install all development tools:

```shell
uv sync --group dev
```

The `dev` group includes `test` (pytest and coverage), `lint` (Ruff), `typing`
(mypy), and `build` (PyInstaller). Add tools to the appropriate group with
`uv add --group <group> <tool>`. Refresh dependencies with `uv lock` and commit
both `pyproject.toml` and `uv.lock`.

## Verify

Run these checks from the repository root:

```shell
uv run --group test pytest
uv run --group lint ruff check .
uv run --group lint ruff format --check .
uv run --group typing mypy intg-demo
```

Replace `intg-demo` with your integration folder name after renaming it, including
mypy's `files`, pytest's `pythonpath`, and Ruff's first-party module list in
`pyproject.toml` as appropriate.

The tests exercise simulated device state, show navigation, entity commands,
and media browsing/search without hardware, network requests, or polling sleeps.
For optional coverage, use `uv run --group test pytest --cov=intg-demo`.

## Fix and format

```shell
uv run --group lint ruff check . --fix
uv run --group lint ruff format .
```

Review the fixes and rerun all checks before committing. Configure your editor
to use the environment's Ruff formatter and import organizer; Black, isort,
flake8, and pylint are no longer part of the development toolchain.

## Type checking

Mypy checks every module in `intg-demo`, including function bodies, and requires
function annotations. Fix typing errors rather than disabling checks globally.

The pinned `ucapi==0.7.0` and `ucapi-framework==1.9.11` dependencies include source
annotations but lack `py.typed` markers. A module-specific `follow_untyped_imports`
override lets mypy use those annotations without suppressing missing imports or
application errors. Revisit this override when upgrading those dependencies.
No custom stubs or type ignores are currently needed. For future untyped
dependencies, prefer dependency-specific stubs; document any unavoidable narrow
exception and enable unused-ignore warnings so obsolete exceptions are removed.
