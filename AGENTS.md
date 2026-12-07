# AGENTS.md — Crónicas de Turingard

Instructions for AI agents working on this repository. Read this file first, then the
`AGENTS.md` of the folder you are working in.

## What this project is

A single-player medieval fantasy adventure in an infinite procedural world, where an LLM
turns the world into stories: characters, quests and chained story arcs. The hero lives one
life, ages, collects wounds and glory, and the story ends when he dies of old age or retires.

Design documents (in Spanish) are the source of truth:

- `docs/dinamica-del-juego.md` — game design.
- `docs/arquitectura-tecnica.md` — technical architecture.
- `docs/lore-del-mundo.md` — world name and lore.
- `docs/bestiario.md` — bestiary and third-party asset licensing policy.
- `docs/humanario.md` — NPC profiles (ranks and trades) and NPC visual variety.
- `docs/contenido-modular.md` — content packs and entries (approved 2026-12-06; some points pending).
- `docs/glosario.md` — technical glossary: the names used in code, data, protocol and docs. Use these terms.

If code and docs disagree, ask before changing the design.

## Architecture in one paragraph

**Simulation in Python, presentation in Godot.** The Python package `turingard` (in `brain/`)
is the single source of truth: procedural world generation, game state, rules, AI narrative
and LLM providers. The Godot project (in `client/`) only renders, takes player input and
resolves real-time action (movement, combat, creature behavior). They talk over a local
WebSocket. Any client (Godot, a text CLI, a simulated player) uses the same protocol, so
almost the whole game runs and is tested headless.

## Layout

```
brain/      Python package `turingard` (uv project)
  src/turingard/core/        shared utilities (deterministic RNG...)
  src/turingard/world/       procedural generation
  src/turingard/simulation/  game rules
  src/turingard/narrative/   director, canon, NPCs, fragments
  src/turingard/llm/         LLM providers
  src/turingard/protocol/    message schemas and WebSocket server
  src/turingard/tools/       text client, map renderer, asset generator
  tests/
client/     Godot 4 project
catalog/    game data in YAML (biomes, structures, bestiary, characters, creatures)
config/     tunable parameters and presets in YAML
schemas/    JSON Schema generated from the Pydantic models (do not edit by hand)
locales/    translations (gettext .po)
assets/     generated models (.glb), textures, sounds
docs/       design and architecture (Spanish)
```

## Non-negotiable rules

1. **Determinism.** Every random decision uses `turingard.core.rng` (`derive_seed`,
   `make_rng`) with the world seed plus stable keys. Never use `random`, unseeded NumPy or
   Python's built-in `hash()`.
2. **The engine decides, the LLM narrates.** Probabilities and outcomes are rolled by the
   engine with seeded RNG; the LLM only receives the result and writes the story. Every LLM
   output is validated against a Pydantic schema before it reaches the game.
3. **Protocol first.** Every new message between brain and clients is defined first as a
   Pydantic model in `turingard/protocol/`; JSON Schema in `schemas/` is generated from it.
4. **Every game rule has a headless test.**
5. **Parameters, not constants.** Probabilities, rates and ranges live in `config/`, not in code.
6. **Data, not code.** Biomes, structures, creatures and characters live in `catalog/`.
7. **No player-facing text in code.** User-visible strings go through `locales/`. Code,
   identifiers, comments and commit messages are in English; the game ships first in
   Latin American Spanish (`es-419`).
8. **Never commit API keys or secrets.** Players store their own key in the OS keychain.
9. **Changing world generation output** requires bumping the generator version; golden
   tests exist to catch accidental changes.

## Commands (run from `brain/`)

```
uv sync                 # install
uv run pytest           # tests
uv run ruff check .     # lint
uv run ruff format .    # format
uv run pyright          # strict type check
```

All four must pass before committing.
