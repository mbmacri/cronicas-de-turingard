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

from turingard.tools.assets.build import find_repo_root, hidden_nodes, list_models, prepare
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
    from turingard.tools.assets.blender_backend import assemble_scene, export_glb

    catalog, models_dir = _paths(root)
    target = out_dir or models_dir
    written: list[Path] = []
    for model_id in ids or list_models(catalog):
        inp = prepare(catalog, model_id)
        assemble_scene(inp.model, inp.geometry, inp.animations, inp.meta, inp.anim_set.fps)
        path = target / f"{model_id}.glb"
        export_glb(path)
        written.append(path)
        print(f"{path}  {path.stat().st_size / 1024:.1f} KiB")
    write_manifest(target)
    return written


def write_manifest(models_dir: Path) -> Path:
    """index.json listing the models; the gallery viewer reads it through jsDelivr."""
    entries = [
        {"id": p.stem, "file": p.name, "bytes": p.stat().st_size}
        for p in sorted(models_dir.glob("*.glb"))
    ]
    path = models_dir / "index.json"
    path.write_text(json.dumps({"models": entries}, indent=2) + "\n", encoding="utf-8")
    return path


def cmd_preview(model_id: str, root: Path | None, out: Path | None) -> Path:
    from turingard.tools.assets.blender_backend import assemble_scene, render_previews

    catalog, _ = _paths(root)
    inp = prepare(catalog, model_id)
    arm, objs = assemble_scene(inp.model, inp.geometry, inp.animations, inp.meta, inp.anim_set.fps)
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


def cmd_viewer(ids: list[str], root: Path | None, out: Path) -> Path:
    _, models_dir = _paths(root)
    files = [models_dir / f"{i}.glb" for i in ids] if ids else sorted(models_dir.glob("*.glb"))
    out.write_text(review_html(files), encoding="utf-8")
    print(f"{out}  {out.stat().st_size / 1024:.1f} KiB")
    return out


def cmd_extract_base(base_id: str, root: Path | None) -> Path:
    from turingard.tools.assets.build import base_path, load_base_recipe
    from turingard.tools.assets.mpfb_extract import extract

    catalog, _ = _paths(root)
    path = extract(load_base_recipe(catalog, base_id), base_path(catalog, base_id))
    print(f"{path}  {path.stat().st_size / 1024:.1f} KiB")
    return path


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
    p_gal = sub.add_parser("gallery", help="gallery HTML that loads models via jsDelivr")
    p_gal.add_argument("ref", help="commit hash (jsDelivr caches branches, so never 'main')")
    p_gal.add_argument("--out", type=Path, default=Path("gallery.html"))
    p_base = sub.add_parser("extract-base", help="extract a realistic base mesh (needs bpy + MPFB)")
    p_base.add_argument("id")
    args = parser.parse_args(argv)

    if args.cmd == "build":
        cmd_build(args.ids, args.root, args.out_dir)
    elif args.cmd == "preview":
        cmd_preview(args.id, args.root, args.out)
    elif args.cmd == "viewer":
        cmd_viewer(args.ids, args.root, args.out)
    elif args.cmd == "extract-base":
        cmd_extract_base(args.id, args.root)
    else:
        cmd_gallery(args.ref, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
