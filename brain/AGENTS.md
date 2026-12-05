# AGENTS.md — brain/

Python package `turingard`: the single source of truth of the game. Read `../AGENTS.md` first.

- Python 3.13+, managed with uv. Strict pyright: every function is fully typed.
- Pure, deterministic functions wherever possible: same inputs and seed, same output.
- Subsystems depend on `core/`, never the other way around. `protocol/` must not import game logic.
- LLM calls only through `turingard.llm` providers; tests use the fake provider, never a real API.
- Before finishing: `uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest`.
