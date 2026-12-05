# assets/bases/

Extracted base meshes used by the asset generator (see `docs/poc-base-mpfb.md`).

| File | Source | License |
|---|---|---|
| `human_male.npz` | MakeHuman / MPFB base mesh, `male1591` proxy, `low-poly` eyes, `eyebrow001`, `short02` hair, `game_engine` rig | CC0 1.0 (MakeHuman assets) |

Rebuild with `uv run --group assets python -m turingard.tools.assets extract-base <id>` from
`brain/` (needs the MPFB extension and the MakeHuman system assets pack installed).
