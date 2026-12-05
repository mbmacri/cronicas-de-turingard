"""Review page for the NPC crowd PoC: recipes from the engine, composed in three.js.

Every recipe, description and blazon is computed here by the Python engine; the page only
composes them from the shared assets of each look (``assets/npc/<look>/`` or the store).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from turingard.simulation.appearance import (
    AppearanceContext,
    AppearanceData,
    AppearanceRecipe,
    describe,
    generate_recipe,
    generate_relative,
    load_appearance_data,
)
from turingard.simulation.heraldry import Blazon
from turingard.tools.assets.store import AssetStore

TEMPLATE = Path(__file__).parent / "viewer" / "npc_viewer.html"
_PLACEHOLDER = '"__TURINGARD_NPC_DATA__"'
WORLD_SEED = 2026
PROFILE_LABELS = {
    "npc_profile.free_peasant": "Campesino",
    "npc_profile.blacksmith": "Herrero",
    "npc_profile.monk": "Monje",
    "npc_profile.town_guard": "Guardia",
    "npc_profile.count": "Conde",
}
ITEM_SUFFIX = {"stylized": "", "realistic": "_hd"}


def _short(profile_id: str) -> str:
    return profile_id.removeprefix("npc_profile.")


def _entry(data: AppearanceData, recipe: AppearanceRecipe, role: str = "self") -> dict[str, object]:
    return {"role": role, "recipe": recipe.model_dump(mode="json"), "description": describe(recipe, data)}


def crowd_recipes(
    data: AppearanceData, per_profile: int = 30, families: int = 4
) -> tuple[dict[str, list[dict[str, object]]], dict[str, list[list[dict[str, object]]]], list[dict[str, object]]]:
    recipes: dict[str, list[dict[str, object]]] = {}
    fams: dict[str, list[list[dict[str, object]]]] = {}
    sheet: list[dict[str, object]] = []
    for pid in PROFILE_LABELS:
        short = _short(pid)
        ctx = AppearanceContext(settlement="settlement.riverford")
        rs = [generate_recipe(data, pid, WORLD_SEED, f"{short}.{i}", ctx) for i in range(per_profile)]
        recipes[pid] = [_entry(data, r) for r in rs]
        sheet += recipes[pid][:10]
        fams[pid] = []
        for k in range(families):
            base = generate_recipe(data, pid, WORLD_SEED, f"{short}.family{k}", ctx)
            members = [_entry(data, base)]
            for rel in ("parent", "sibling", "child"):
                relative = generate_relative(data, base, WORLD_SEED, f"{short}.family{k}.{rel}", rel)  # type: ignore[arg-type]
                members.append(_entry(data, relative, rel))
            fams[pid].append(members)
    return recipes, fams, sheet


def _blazons(data: AppearanceData, entries: list[dict[str, object]]) -> dict[str, str]:
    from turingard.tools.assets.heraldry_render import render_blazon

    out: dict[str, str] = {}
    for e in entries:
        recipe = e["recipe"]
        assert isinstance(recipe, dict)
        raw = recipe.get("heraldry")
        if raw is None:
            continue
        blazon = Blazon.model_validate(raw)
        if blazon.key() not in out:
            png = render_blazon(blazon, data.heraldry)
            out[blazon.key()] = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return out


def _look_files(repo_root: Path, look: str) -> dict[str, object] | None:
    local = repo_root / "assets" / "npc" / look
    if (local / "index.json").exists():
        index = json.loads((local / "index.json").read_text(encoding="utf-8"))
        files = {p.name: base64.b64encode(p.read_bytes()).decode("ascii") for p in sorted(local.glob("*.glb"))}
        return {"index": index, "files": files}
    store = AssetStore(repo_root)
    name = f"npc/{look}/index.json"
    if name not in store.manifest().files or not store.has(name):
        return None
    index = json.loads(store.resolve(name).read_text(encoding="utf-8"))
    files: dict[str, str] = {}
    for logical in store.manifest().files:
        if logical.startswith(f"npc/{look}/") and logical.endswith(".glb"):
            files[logical.rsplit("/", 1)[1]] = base64.b64encode(store.resolve(logical).read_bytes()).decode("ascii")
    return {"index": index, "files": files}


def npc_viewer_html(repo_root: Path, looks: list[str], extra: dict[str, dict[str, object]] | None = None) -> str:
    data = load_appearance_data(repo_root)
    recipes, fams, sheet = crowd_recipes(data)
    all_entries = [e for v in recipes.values() for e in v] + [e for f in fams.values() for m in f for e in m]
    look_data: dict[str, object] = {}
    for look in looks:
        files = _look_files(repo_root, look)
        if files is not None:
            if extra and look in extra:
                files |= extra[look]
            look_data[look] = files
    items_dir = repo_root / "assets" / "models" / "items"
    accessories: dict[str, str] = {}
    items: dict[str, dict[str, str]] = {}
    for acc in data.wardrobe.accessories:
        item = acc.removeprefix("accessory.")
        accessories[acc] = item
        items[item] = {}
        for look, suffix in ITEM_SUFFIX.items():
            path = items_dir / f"{item}{suffix}.glb"
            if path.exists():
                items[item][look] = base64.b64encode(path.read_bytes()).decode("ascii")
    w = data.wardrobe
    payload = {
        "looks": look_data,
        "items": items,
        "accessories": accessories,
        "palette": {
            "colors": {k: v.hex for k, v in w.colors.items()},
            "hair": {k: v.hex for k, v in w.hair_colors.items()},
            "dirt": {k: v.hex for k, v in w.dirt.items()},
            "grey_hair": w.grey_hair,
            "skin_tones": w.skin_tones,
            "height_scale": list(data.config.height_scale),
        },
        "blazons": _blazons(data, all_entries),
        "profiles": [{"id": k, "label": v} for k, v in PROFILE_LABELS.items()],
        "profileLabels": PROFILE_LABELS,
        "recipes": recipes,
        "families": fams,
        "sheet": sheet,
        "note": (
            f"Recetas generadas por el motor (semilla del mundo {WORLD_SEED}); "
            "el visor solo las compone con los assets compartidos de cada versión."
        ),
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    if _PLACEHOLDER not in html:
        raise ValueError("npc viewer template is missing its placeholder")
    return html.replace(_PLACEHOLDER, json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
