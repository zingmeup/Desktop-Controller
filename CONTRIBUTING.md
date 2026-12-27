# Contributing to Desktop Controller

Thank you for your interest in contributing to **Desktop Controller**!

## Development Setup

1. Clone the repository and install dependencies with [`uv`](https://docs.astral.sh/uv/):
   ```bash
   uv sync
   ```
2. Run the app locally:
   ```bash
   uv run desktop-controller --settings
   ```

## Code Quality & Architecture

Before opening a pull request, please ensure all checks pass:

```bash
uv run ruff check desktop_controller tests
uv run mypy desktop_controller
uv run pytest -v
```

### Guidelines
- Follow **SOLID** principles: keep HID parsing, gyro filtering, action mapping, macOS event dispatch, persistence, and Cocoa UI panels decoupled.
- Keep functions focused and add concise docstrings for new public classes and functions.
- Add or update unit tests in `tests/` for any new mapping, persistence, or UI behavior.
- Update documentation in `docs/` and `README.md` when user-facing behavior or default bindings change.
