# AGENTS.md — brain/

Python package `turingard`: the single source of truth of the game. Read `../AGENTS.md` first.

- Python 3.13+, managed with uv. Strict pyright: every function is fully typed.
- Pure, deterministic functions wherever possible: same inputs and seed, same output.
- Subsystems depend on `core/`, never the other way around. `protocol/` must not import game logic.
- LLM calls only through `turingard.llm` providers; tests use the fake provider, never a real API.
- Before finishing: `uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest`.
- Assets: edit YAML in `../catalog/`, then `uv sync --group assets` (once, ~1 GB) and
  `uv run --group assets python -m turingard.tools.assets build` and `preview <id>` to look at
  the result; commit the regenerated `../assets/models/`. See `../docs/poc-assets-parametricos.md`.
- Large assets (HD models, textures, big bases) are not committed: they live in the content
  store (`assets/manifest.json` + `.asset-store/`, S3 later). See `../docs/poc-personaje-final.md`.
- Equipment is never baked into a character: items live in `../catalog/items/` (grip at the
  origin) and attach to the model's `sockets`. See `../docs/poc-enganches-equipo.md`.
- NPC appearance: recipes come from `turingard.simulation.appearance` (rules in
  `../catalog/wardrobe.yaml`, parameters in `../config/appearance.yaml`, texts in
  `../locales/`); shared NPC assets per look come from `../catalog/npc_assets/` via
  `build-npc`. Never export a model per NPC. See `../docs/poc-multitud-pnj.md`.
