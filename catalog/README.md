# catalog/

Game data in YAML, validated with Pydantic when loaded: biomes, structures, bestiary, factions, trades, and character and creature definitions.

Identifiers are English keys (for example `biome.pine_forest`). Player-visible names and descriptions live in `../locales/`.

## Parametric models (asset generator)

- `rigs/<body_plan>.yaml`: standard skeleton per body plan (humanoid, quadruped).
- `animations/<body_plan>.yaml`: animations shared by every model of that body plan.
- `characters/*.yaml`, `creatures/*.yaml`: parts, materials, age morphs, variants and
  equipment sockets (`sockets`: bone + rest-pose position/rotation) of each model.
- `items/*.yaml`: equippable items (weapons, shields), one file per look. Authored with the
  grip at the origin, +Z forward and +Y up, on the virtual bone `item`; `item` is the
  gameplay id shared by every look and `slots` lists the sockets the item fits.
- `bases/<id>.yaml`: recipes for realistic base meshes extracted from MakeHuman/MPFB into
  `assets/bases/` (see `docs/poc-base-mpfb.md`).

The generator (`brain/src/turingard/tools/assets/`) turns them into `assets/models/*.glb`.
See `docs/poc-assets-parametricos.md`.
- `textures.yaml`: CC0 texture sets (ambientCG, MakeHuman, procedural); `fetch-textures` prepares
  them into the content store listed in `assets/manifest.json`.
- `npc_profiles/*.yaml`: NPC profiles (humanario section 4). `wardrobe.yaml` holds the appearance
  vocabulary (materials, colors, garments, hair, facial hair, accessories, marks), `outfits.yaml`
  the outfit sets and `heraldry.yaml` the heraldic tinctures, partitions and charges.
- `npc_assets/<look>.yaml`: how each art direction draws every wardrobe id (shared NPC body,
  shell garments, skirts, rigid parts, hair, sockets). Both looks must define the same ids.
  See `docs/poc-multitud-pnj.md`.

## Dialogue PoC (T82)

- `dialogue_poc/`: hand-written scenario of the NPC dialogue PoC: `scenario.yaml` (arc, canon,
  items, quests, text guards), `npcs/*.yaml` (NPC sheets, dinamica 14), `fragments.yaml` (hidden
  fragments with leak signals, dinamica 15), `prompts.yaml` (prompt templates, in English) and
  `eval_cases.yaml` (evaluation set). Parameters in `../config/dialogue_poc.yaml`, interface
  texts in `../locales/es_419/dialogue_poc.po`. `python -m turingard.tools.dialogue_poc build`
  validates them and writes the playable page. See `docs/poc-conversacional.md`.
