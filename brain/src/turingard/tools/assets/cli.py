"""Command line for the parametric asset generator.

Run from ``brain/`` with the optional Blender dependency group::

    uv run --group assets python -m turingard.tools.assets build            # all models
    uv run --group assets python -m turingard.tools.assets build hero
    uv run --group assets python -m turingard.tools.assets preview hero     # PNG contact sheet
    uv run python -m turingard.tools.assets viewer hero warg                # review HTML
    uv run python -m turingard.tools.assets gallery <commit-sha>            # gallery HTML
    uv run --group assets python -m turingard.tools.assets extract-base human_male  # needs MPFB
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from turingard.tools.assets.build import (
    find_repo_root,
    hidden_nodes,
    list_items,
    list_models,
    prepare,
    prepare_item,
)
from turingard.tools.assets.viewer import gallery_html, review_html

WOUNDS = ["scar_face", "eye_lost", "iron_hand", "peg_leg"]
DEFAULT_SHOTS: dict[str, list[dict[str, Any]]] = {
    "humanoid": [
        {"label": "young front", "view": 0, "age": 0.0, "action": "idle", "frame": 0},
        {"label": "young 3/4", "view": 35, "age": 0.0, "action": "idle", "frame": 0},
        {"label": "mature side", "view": 90, "age": 0.5, "action": "idle", "frame": 0},
        {
            "label": "old wounded",
            "view": 25,
            "age": 1.0,
            "action": "idle",
            "frame": 0,
            "variants": WOUNDS,
        },
        {"label": "walk", "view": 70, "age": 0.0, "action": "walk", "frame": 0},
        {"label": "walk 2", "view": 70, "age": 0.0, "action": "walk", "frame": 8},
        {"label": "attack windup", "view": 30, "age": 0.0, "action": "attack", "frame": 11},
        {"label": "attack cut", "view": 30, "age": 0.0, "action": "attack", "frame": 17},
    ],
    "quadruped": [
        {"label": "side", "view": 90, "action": "idle", "frame": 0},
        {"label": "3/4", "view": 35, "action": "idle", "frame": 0},
        {"label": "front", "view": 0, "action": "idle", "frame": 0},
        {"label": "rear 3/4", "view": 145, "action": "idle", "frame": 0},
        {"label": "walk", "view": 90, "action": "walk", "frame": 0},
        {"label": "walk 2", "view": 90, "action": "walk", "frame": 8},
        {"label": "attack crouch", "view": 70, "action": "attack", "frame": 9},
        {"label": "attack bite", "view": 70, "action": "attack", "frame": 15},
    ],
}


def _paths(root: Path | None) -> tuple[Path, Path]:
    repo = root or find_repo_root()
    return repo / "catalog", repo / "assets" / "models"


def cmd_build(ids: list[str], root: Path | None, out_dir: Path | None) -> list[Path]:
    import tempfile

    from turingard.tools.assets.blender_backend import assemble_scene, export_glb
    from turingard.tools.assets.store import AssetStore

    catalog, models_dir = _paths(root)
    target = out_dir or models_dir
    written: list[Path] = []
    model_ids = [i for i in ids if i in list_models(catalog)] if ids else list_models(catalog)
    for model_id in model_ids:
        inp = prepare(catalog, model_id)
        assemble_scene(
            inp.model, inp.geometry, inp.animations, inp.meta, inp.anim_set.fps, inp.textures
        )
        if inp.model.storage == "store" and out_dir is None:
            store = AssetStore(catalog.parent)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / f"{model_id}.glb"
                export_glb(path, texcoords=bool(inp.textures))
                entry = store.put(f"models/{model_id}.glb", path)
            print(f"store:models/{model_id}.glb  {entry.bytes / 1024:.1f} KiB  {entry.sha256[:12]}")
            written.append(store.resolve(f"models/{model_id}.glb"))
            continue
        path = target / f"{model_id}.glb"
        export_glb(path, texcoords=bool(inp.textures))
        written.append(path)
        print(f"{path}  {path.stat().st_size / 1024:.1f} KiB")
    if not ids or any(i in list_items(catalog) for i in ids):
        written += cmd_build_items(
            [i for i in ids if i in list_items(catalog)], catalog, models_dir
        )
    write_manifest(models_dir)
    return written


def cmd_build_items(ids: list[str], catalog: Path, models_dir: Path) -> list[Path]:
    from turingard.tools.assets.blender_backend import assemble_item_scene, export_glb

    written: list[Path] = []
    for item_id in ids or list_items(catalog):
        inp = prepare_item(catalog, item_id)
        assemble_item_scene(inp.item, inp.nodes, inp.meta, inp.textures)
        path = models_dir / "items" / f"{item_id}.glb"
        export_glb(path, texcoords=bool(inp.textures), skins=False)
        written.append(path)
        print(f"{path}  {path.stat().st_size / 1024:.1f} KiB")
    return written


def write_manifest(models_dir: Path) -> Path:
    """index.json listing the models; the gallery viewer reads it through jsDelivr."""
    files = sorted(models_dir.glob("*.glb")) + sorted(models_dir.glob("items/*.glb"))
    from turingard.tools.assets.glb import read_glb

    entries: list[dict[str, object]] = []
    for p in files:
        meta = read_glb(p).meta()
        entry: dict[str, object] = {
            "id": p.stem,
            "kind": meta.get("kind", "model"),
            "file": p.relative_to(models_dir).as_posix(),
            "bytes": p.stat().st_size,
        }
        if entry["kind"] == "item":
            entry |= {"item": meta["item"], "look": meta["look"], "slots": meta["slots"]}
        entries.append(entry)
    path = models_dir / "index.json"
    path.write_text(json.dumps({"models": entries}, indent=2) + "\n", encoding="utf-8")
    return path


def cmd_preview(model_id: str, root: Path | None, out: Path | None) -> Path:
    from turingard.tools.assets.blender_backend import assemble_scene, render_previews

    catalog, _ = _paths(root)
    inp = prepare(catalog, model_id)
    arm, objs = assemble_scene(
        inp.model, inp.geometry, inp.animations, inp.meta, inp.anim_set.fps, inp.textures
    )
    defaults = {v.id for v in inp.model.variants if v.default}
    shots: list[dict[str, Any]] = []
    for shot in DEFAULT_SHOTS[inp.model.body_plan]:
        shot = dict(shot)
        active = defaults | set(shot.pop("variants", []))
        shot["hidden"] = sorted(hidden_nodes(inp.model, active))
        shots.append(shot)
    path = out or Path(f"{model_id}_preview.png")
    render_previews(arm, objs, path.resolve(), shots)
    print(path)
    return path


def cmd_viewer(
    ids: list[str], root: Path | None, out: Path, linked: list[str], embed_linked: bool = False
) -> Path:
    """Write the review viewer. ``linked`` models come from the content store: copied
    beside the page (or embedded, where the host cannot serve .glb files), together with
    the files their metadata needs (age textures)."""
    from turingard.tools.assets.build import prepare
    from turingard.tools.assets.store import AssetStore

    catalog, models_dir = _paths(root)
    files = (
        [models_dir / f"{i}.glb" for i in ids]
        if ids or linked
        else sorted(models_dir.glob("*.glb"))
    )
    urls: dict[str, str] = {}
    embedded: dict[str, Path] = {}
    if linked:
        store = AssetStore(catalog.parent)
        for model_id in linked:
            name = f"models/{model_id}.glb"
            store.export(prepare(catalog, model_id).extra_files, out.parent)
            if embed_linked:
                embedded[model_id] = store.resolve(name)
            else:
                store.export([name], out.parent)
                urls[model_id] = name
    items = sorted((models_dir / "items").glob("*.glb"))
    out.write_text(review_html(files, urls, embedded, items), encoding="utf-8")
    print(f"{out}  {out.stat().st_size / 1024:.1f} KiB")
    return out


def cmd_extract_base(base_id: str, root: Path | None) -> Path:
    import tempfile

    from turingard.tools.assets.build import base_path, base_store_name, load_base_recipe
    from turingard.tools.assets.mpfb_extract import extract
    from turingard.tools.assets.store import AssetStore

    catalog, _ = _paths(root)
    raw = (catalog / "bases" / f"{base_id}.yaml").read_text(encoding="utf-8")
    if "kind: npc" in raw:
        import yaml

        from turingard.tools.assets.npc_realistic import extract_npc
        from turingard.tools.assets.schema import NpcBaseRecipe

        npc = NpcBaseRecipe.model_validate(yaml.safe_load(raw))
        store = AssetStore(catalog.parent)
        with tempfile.TemporaryDirectory() as tmp:
            path = extract_npc(npc, Path(tmp) / f"{base_id}.npz")
            entry = store.put(base_store_name(base_id), path)
        print(
            f"store:{base_store_name(base_id)}  {entry.bytes / 1024:.1f} KiB  {entry.sha256[:12]}"
        )
        return store.resolve(base_store_name(base_id))
    recipe = load_base_recipe(catalog, base_id)
    if recipe.storage == "git":
        path = extract(recipe, base_path(catalog, base_id))
        print(f"{path}  {path.stat().st_size / 1024:.1f} KiB")
        return path
    store = AssetStore(catalog.parent)
    with tempfile.TemporaryDirectory() as tmp:
        path = extract(recipe, Path(tmp) / f"{base_id}.npz")
        entry = store.put(base_store_name(base_id), path)
    print(f"store:{base_store_name(base_id)}  {entry.bytes / 1024:.1f} KiB  {entry.sha256[:12]}")
    return store.resolve(base_store_name(base_id))


def cmd_fetch_textures(only: list[str], root: Path | None, mh_data: Path) -> list[str]:
    from turingard.tools.assets.build import load_texture_catalog
    from turingard.tools.assets.store import AssetStore
    from turingard.tools.assets.textures import fetch_textures

    catalog, _ = _paths(root)
    store = AssetStore(catalog.parent)
    names = fetch_textures(
        load_texture_catalog(catalog), store, store.root / "cache", mh_data, only
    )
    manifest = store.manifest()
    for name in names:
        print(f"store:{name}  {manifest[name].bytes / 1024:.1f} KiB")
    return names


def cmd_gallery(ref: str, out: Path) -> Path:
    out.write_text(gallery_html(ref), encoding="utf-8")
    print(out)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="turingard.tools.assets")
    parser.add_argument("--root", type=Path, default=None, help="repository root")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_build = sub.add_parser("build", help="generate .glb files (needs bpy)")
    p_build.add_argument("ids", nargs="*")
    p_build.add_argument("--out-dir", type=Path, default=None)
    p_prev = sub.add_parser("preview", help="render a PNG contact sheet (needs bpy)")
    p_prev.add_argument("id")
    p_prev.add_argument("--out", type=Path, default=None)
    p_view = sub.add_parser("viewer", help="review HTML with the .glb files embedded")
    p_view.add_argument("ids", nargs="*")
    p_view.add_argument("--out", type=Path, default=Path("viewer.html"))
    p_view.add_argument(
        "--linked", nargs="*", default=[], help="store models published beside the page"
    )
    p_view.add_argument("--embed-linked", action="store_true", help="embed linked models as base64")
    p_gal = sub.add_parser("gallery", help="gallery HTML that loads models via jsDelivr")
    p_gal.add_argument("ref", help="commit hash (jsDelivr caches branches, so never 'main')")
    p_gal.add_argument("--out", type=Path, default=Path("gallery.html"))
    p_base = sub.add_parser("extract-base", help="extract a realistic base mesh (needs bpy + MPFB)")
    p_base.add_argument("id")
    p_tex = sub.add_parser(
        "fetch-textures", help="download and prepare CC0 textures into the store"
    )
    p_tex.add_argument("ids", nargs="*")
    p_tex.add_argument("--makehuman-data", type=Path, default=None)
    p_npc = sub.add_parser("build-npc", help="shared NPC assets per look (needs bpy)")
    p_npc.add_argument("looks", nargs="*", choices=["stylized", "realistic", []])
    p_npc.add_argument("--out-dir", type=Path, default=None)
    p_npcv = sub.add_parser("npc-viewer", help="NPC crowd review page (recipes + shared assets)")
    p_npcv.add_argument("looks", nargs="*", default=["stylized", "realistic"])
    p_npcv.add_argument("--out", type=Path, default=Path("npc_viewer"), help="output folder")
    p_kit = sub.add_parser("npc-godot-kit", help="copy NPC assets and recipes into a Godot project")
    p_kit.add_argument("project", type=Path)
    p_kit.add_argument("--count", type=int, default=30)
    args = parser.parse_args(argv)

    if args.cmd == "build":
        cmd_build(args.ids, args.root, args.out_dir)
    elif args.cmd == "preview":
        cmd_preview(args.id, args.root, args.out)
    elif args.cmd == "viewer":
        cmd_viewer(args.ids, args.root, args.out, args.linked, args.embed_linked)
    elif args.cmd == "build-npc":
        from turingard.tools.assets.npc_build import cmd_build_npc

        catalog, _ = _paths(args.root)
        cmd_build_npc(args.looks, catalog.parent, args.out_dir)
    elif args.cmd == "npc-godot-kit":
        from turingard.tools.assets.npc_viewer import export_godot_kit

        catalog, _ = _paths(args.root)
        print(export_godot_kit(catalog.parent, args.project, args.count))
    elif args.cmd == "npc-viewer":
        from turingard.tools.assets.npc_viewer import npc_viewer_page

        catalog, _ = _paths(args.root)
        files = npc_viewer_page(catalog.parent, args.looks, args.out)
        total = sum(f.stat().st_size for f in files)
        print(f"{args.out}: {len(files)} files, {total / 1024:.1f} KiB")
    elif args.cmd == "extract-base":
        cmd_extract_base(args.id, args.root)
    elif args.cmd == "fetch-textures":
        from turingard.tools.assets.textures import DEFAULT_MAKEHUMAN_DATA

        cmd_fetch_textures(args.ids, args.root, args.makehuman_data or DEFAULT_MAKEHUMAN_DATA)
    else:
        cmd_gallery(args.ref, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
