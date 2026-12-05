"""Review page for the NPC crowd PoC: recipes from the engine, composed in three.js.

Every recipe, description and blazon is computed here by the Python engine; the page only
composes them from the shared assets of each look (``assets/npc/<look>/`` or the store).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import cast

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
    return {
        "role": role,
        "recipe": recipe.model_dump(mode="json"),
        "description": describe(recipe, data),
    }


def crowd_recipes(
    data: AppearanceData, per_profile: int = 30, families: int = 4
) -> tuple[
    dict[str, list[dict[str, object]]],
    dict[str, list[list[dict[str, object]]]],
    list[dict[str, object]],
]:
    recipes: dict[str, list[dict[str, object]]] = {}
    fams: dict[str, list[list[dict[str, object]]]] = {}
    sheet: list[dict[str, object]] = []
    for pid in PROFILE_LABELS:
        short = _short(pid)
        ctx = AppearanceContext(settlement="settlement.riverford")
        rs = [
            generate_recipe(data, pid, WORLD_SEED, f"{short}.{i}", ctx) for i in range(per_profile)
        ]
        recipes[pid] = [_entry(data, r) for r in rs]
        sheet += recipes[pid][:10]
        fams[pid] = []
        for k in range(families):
            base = generate_recipe(data, pid, WORLD_SEED, f"{short}.family{k}", ctx)
            members = [_entry(data, base)]
            for rel in ("parent", "sibling", "child"):
                relative = generate_relative(
                    data, base, WORLD_SEED, f"{short}.family{k}.{rel}", rel
                )  # type: ignore[arg-type]
                members.append(_entry(data, relative, rel))
            fams[pid].append(members)
    return recipes, fams, sheet


def _blazons(data: AppearanceData, entries: list[dict[str, object]]) -> dict[str, str]:
    from turingard.tools.assets.heraldry_render import render_blazon

    out: dict[str, str] = {}
    for e in entries:
        recipe = cast(dict[str, object], e["recipe"])
        raw = recipe.get("heraldry")
        if raw is None:
            continue
        blazon = Blazon.model_validate(raw)
        if blazon.key() not in out:
            png = render_blazon(blazon, data.heraldry)
            out[blazon.key()] = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return out


def _store_set_files(store: AssetStore, set_id: str) -> dict[str, Path]:
    """Prepared texture maps of a set in the content store: role -> file (with extension)."""
    out: dict[str, Path] = {}
    for logical in sorted(store.manifest()):
        prefix = f"textures/{set_id}/"
        if logical.startswith(prefix):
            role = logical[len(prefix) :].split(".")[0]
            out[role] = store.named(logical)
    return out


def _js_asset(out_dir: Path, look: str, name: str, payload: bytes) -> str:
    rel = f"npc/{look}/{name}.js"
    path = out_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    b64 = base64.b64encode(payload).decode("ascii")
    path.write_text(
        f'(window.__NPC_FILES=window.__NPC_FILES||{{}})["{look}/{name}"]="{b64}";\n',
        encoding="utf-8",
    )
    return "js:" + rel


def _copy_texture(out_dir: Path, set_id: str, role: str, src: Path) -> str:
    rel = f"tex/{set_id}/{role}{src.suffix}"
    dest = out_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(src.read_bytes())
    return rel


def _look_payload(repo_root: Path, look: str, out_dir: Path) -> dict[str, object] | None:
    store = AssetStore(repo_root)
    local = repo_root / "assets" / "npc" / look
    raw: dict[str, bytes] = {}
    if (local / "index.json").exists():
        index = json.loads((local / "index.json").read_text(encoding="utf-8"))
        raw = {p.name: p.read_bytes() for p in sorted(local.iterdir()) if p.name != "index.json"}
    else:
        manifest = store.manifest()
        name = f"npc/{look}/index.json"
        if name not in manifest or not store.has(name):
            return None
        index = json.loads(store.resolve(name).read_text(encoding="utf-8"))
        for logical in sorted(manifest):
            if logical.startswith(f"npc/{look}/") and not logical.endswith("index.json"):
                raw[logical.rsplit("/", 1)[1]] = store.resolve(logical).read_bytes()
    files = {n: _js_asset(out_dir, look, n, b) for n, b in raw.items() if n.endswith(".glb")}
    payload: dict[str, object] = {"index": index, "files": files}
    tex = cast(dict[str, object], index.get("textures") or {})
    if not tex:
        return payload
    textures: dict[str, object] = {}

    def maps(set_id: str) -> dict[str, str]:
        return {
            r: _copy_texture(out_dir, set_id, r, f)
            for r, f in _store_set_files(store, set_id).items()
        }

    skin = cast(dict[str, dict[str, str]], tex.get("skin") or {})
    textures["skin"] = {
        sex: {st: maps(sid) for st, sid in stages.items()} for sex, stages in skin.items()
    }
    tiles = cast(dict[str, float], tex.get("tiles") or {})
    mats: dict[str, object] = {}
    for mat, sid in cast(dict[str, str], tex.get("materials") or {}).items():
        mats[mat] = {**maps(sid), "tile": tiles.get(mat, 0.25)}
    textures["materials"] = mats
    pieces = cast(dict[str, dict[str, object]], index["pieces"])
    hair_sets = sorted({str(p["texture"]) for p in pieces.values() if p.get("texture")})
    textures["hair"] = {sid: maps(sid) for sid in hair_sets}
    if index.get("beard_mask") and "beard_mask.png" in raw:
        dest = out_dir / "tex" / look / "beard_mask.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw["beard_mask.png"])
        textures["beard_mask"] = f"tex/{look}/beard_mask.png"
    payload["textures"] = textures
    return payload


def npc_viewer_page(repo_root: Path, looks: list[str], out_dir: Path) -> list[Path]:
    """Write the page into ``out_dir``: index.html plus asset scripts and textures."""
    out_dir.mkdir(parents=True, exist_ok=True)
    html = npc_viewer_html(repo_root, looks, out_dir)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    return sorted(p for p in out_dir.rglob("*") if p.is_file())


def npc_viewer_html(repo_root: Path, looks: list[str], out_dir: Path) -> str:
    data = load_appearance_data(repo_root)
    recipes, fams, sheet = crowd_recipes(data)
    all_entries = [e for v in recipes.values() for e in v] + [
        e for f in fams.values() for m in f for e in m
    ]
    look_data: dict[str, object] = {}
    for look in looks:
        payload = _look_payload(repo_root, look, out_dir)
        if payload is not None:
            look_data[look] = payload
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
    return html.replace(
        _PLACEHOLDER, json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    )


def export_godot_kit(repo_root: Path, project: Path, count: int = 30) -> Path:
    """Copy the shared NPC assets, items, textures and blazons into a Godot project and
    write ``npc_kit.json`` (palette, recipes and per-look indexes) for npc_crowd.gd."""
    import shutil

    from turingard.tools.assets.heraldry_render import render_blazon

    data = load_appearance_data(repo_root)
    store = AssetStore(repo_root)
    recipes: list[dict[str, object]] = []
    per = max(1, count // len(PROFILE_LABELS))
    for i in range(per + 1):
        for pid in PROFILE_LABELS:
            ctx = AppearanceContext(settlement="settlement.riverford")
            r = generate_recipe(data, pid, WORLD_SEED, f"{_short(pid)}.{i}", ctx)
            recipes.append(r.model_dump(mode="json"))
    recipes = recipes[:count]
    heraldry = project / "heraldry"
    heraldry.mkdir(parents=True, exist_ok=True)
    for r in recipes:
        raw = r.get("heraldry")
        if raw is not None:
            blazon = Blazon.model_validate(raw)
            (heraldry / f"{blazon.key()}.png").write_bytes(render_blazon(blazon, data.heraldry))
    looks: dict[str, object] = {}
    for look in ("stylized", "realistic"):
        dest = project / "npc" / look
        dest.mkdir(parents=True, exist_ok=True)
        local = repo_root / "assets" / "npc" / look
        if (local / "index.json").exists():
            for p in local.iterdir():
                shutil.copyfile(p, dest / p.name)
        else:
            for logical in sorted(store.manifest()):
                if logical.startswith(f"npc/{look}/") and store.has(logical):
                    shutil.copyfile(store.resolve(logical), dest / logical.rsplit("/", 1)[1])
        if not (dest / "index.json").exists():
            continue
        index = json.loads((dest / "index.json").read_text(encoding="utf-8"))
        kit: dict[str, object] = {"heraldry_dir": "res://heraldry"}
        tex = cast(dict[str, object], index.get("textures") or {})
        if tex:

            def first(set_id: str) -> str:
                files = _store_set_files(store, set_id)
                if "base_color" not in files:
                    return ""
                rel = _copy_texture(project, set_id, "base_color", files["base_color"])
                return "res://" + rel

            skin = cast(dict[str, dict[str, str]], tex.get("skin") or {})
            textures: dict[str, object] = {
                "skin": {
                    sx: {st: first(sid) for st, sid in stg.items()} for sx, stg in skin.items()
                },
                "materials": {
                    m: first(sid)
                    for m, sid in cast(dict[str, str], tex.get("materials") or {}).items()
                },
                "tiles": tex.get("tiles") or {},
            }
            pieces = cast(dict[str, dict[str, object]], index["pieces"])
            textures["hair"] = {
                str(p["texture"]): first(str(p["texture"]))
                for p in pieces.values()
                if p.get("texture")
            }
            if index.get("beard_mask"):
                textures["beard_mask"] = f"res://npc/{look}/{index['beard_mask']}"
            kit["textures"] = textures
        looks[look] = {"index": index, "kit": kit}
    items = project / "items"
    items.mkdir(parents=True, exist_ok=True)
    for p in (repo_root / "assets" / "models" / "items").glob("*.glb"):
        shutil.copyfile(p, items / p.name)
    for script in ("turingard_npc.gd", "npc.gdshader", "npc_crowd.gd"):
        shutil.copyfile(Path(__file__).parent / "godot" / script, project / script)
    w = data.wardrobe
    kit_json = {
        "palette": {
            "colors": {k: v.hex for k, v in w.colors.items()},
            "hair": {k: v.hex for k, v in w.hair_colors.items()},
            "dirt": {k: v.hex for k, v in w.dirt.items()},
            "grey_hair": w.grey_hair,
            "skin_tones": w.skin_tones,
            "height_scale": list(data.config.height_scale),
        },
        "recipes": recipes,
        "looks": looks,
    }
    path = project / "npc_kit.json"
    path.write_text(json.dumps(kit_json), encoding="utf-8")
    return path
