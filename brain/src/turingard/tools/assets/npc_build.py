"""Build the shared NPC assets of one look into .glb files plus an index for clients.

Output (``assets/npc/<look>/`` in git for the light stylized look, the content store for
the realistic one):

- ``body.glb``: body region nodes, sockets and the humanoid animations;
- ``<wardrobe id>.glb``: one per garment, hair style and facial hair with geometry;
- ``index.json``: morph names, regions, sockets and, per id, file, category, covered
  regions and material, so a client can compose any appearance recipe.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from turingard.tools.assets.animation import sample_all
from turingard.tools.assets.build import load_animation_set, load_rig
from turingard.tools.assets.npc_assets import (
    REGION_NODES,
    BodySource,
    NpcAssets,
    asset_node_name,
    build_npc_assets,
    build_stylized_body,
)
from turingard.tools.assets.schema import NPC_MORPHS, Look, NpcAssetSet, StylizedNpcBody

META_FORMAT = 1
NPC_ASSETS_DIR = "npc_assets"


def load_npc_asset_set(catalog: Path, look: Look) -> NpcAssetSet:
    path = catalog / NPC_ASSETS_DIR / f"{look}.yaml"
    return NpcAssetSet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def list_npc_looks(catalog: Path) -> list[Look]:
    looks: list[Look] = []
    for p in sorted((catalog / NPC_ASSETS_DIR).glob("*.yaml")):
        if p.stem == "stylized":
            looks.append("stylized")
        elif p.stem == "realistic":
            looks.append("realistic")
    return looks


def body_source(spec: NpcAssetSet, catalog: Path) -> BodySource:
    rig = load_rig(catalog, "humanoid")
    if isinstance(spec.body, StylizedNpcBody):
        return build_stylized_body(spec.body, rig, spec.seed)
    from turingard.tools.assets.npc_realistic import realistic_body_source

    return realistic_body_source(spec, catalog, rig)


@dataclass(frozen=True)
class NpcBuild:
    spec: NpcAssetSet
    source: BodySource
    assets: NpcAssets


def prepare_npc(catalog: Path, look: Look) -> NpcBuild:
    spec = load_npc_asset_set(catalog, look)
    src = body_source(spec, catalog)
    return NpcBuild(spec, src, build_npc_assets(spec, src))


def npc_index(build: NpcBuild, files: dict[str, str]) -> dict[str, object]:
    spec = build.spec
    pieces: dict[str, object] = {}
    for table in (spec.garments, spec.hair, spec.facial_hair):
        for asset_id, piece in sorted(table.items()):
            entry: dict[str, object] = {
                "category": build.assets.categories[asset_id],
                "material": piece.material,
                "covers": piece.covers,
                "hides_hair": piece.hides_hair,
                "file": files.get(asset_id),
            }
            if piece.mask is not None:
                entry["mask"] = list(piece.mask)
            if piece.texture is not None:
                entry["texture"] = piece.texture
            pieces[asset_id] = entry
    return {
        "format": META_FORMAT,
        "look": spec.look,
        "morphs": list(NPC_MORPHS),
        "regions": list(REGION_NODES),
        "sockets": {k: {"bone": s.bone} for k, s in sorted(spec.sockets.items())},
        "body": files["body"],
        "pieces": pieces,
        "accessories": dict(sorted(spec.accessories.items())),
        "materials": {
            k: m.model_dump(exclude_defaults=True) for k, m in sorted(spec.materials.items())
        },
        "textures": spec.textures.model_dump(exclude={"beard_mask"}),
        "beard_mask": files.get("beard_mask"),
    }


def export_npc(build: NpcBuild, catalog: Path, out_dir: Path) -> dict[str, Path]:
    """Write every .glb of the look into ``out_dir`` (needs bpy). Returns id -> path."""
    from turingard.tools.assets.blender_backend import assemble_npc_scene, export_glb

    rig = load_rig(catalog, "humanoid")
    anim_set = load_animation_set(catalog, "humanoid")
    anims = sample_all(anim_set, rig)
    spec, src = build.spec, build.source
    out_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    textures = getattr(src, "textures", None)
    body_meta: dict[str, object] = {
        "format": META_FORMAT,
        "kind": "npc_body",
        "look": spec.look,
        "morphs": list(NPC_MORPHS),
        "regions": list(REGION_NODES),
        "sockets": {k: {"bone": s.bone} for k, s in sorted(spec.sockets.items())},
        "animations": [a.name for a in anims],
    }
    nodes = [s.node() for s in build.assets.body]
    assemble_npc_scene(
        f"npc_{spec.look}", spec, src.joints, nodes, anims, body_meta, anim_set.fps, True, textures
    )
    path = out_dir / "body.glb"
    export_glb(path, texcoords=True)
    written["body"] = path
    for asset_id, surface in sorted(build.assets.pieces.items()):
        meta: dict[str, object] = {
            "format": META_FORMAT,
            "kind": "npc_piece",
            "look": spec.look,
            "id": asset_id,
            "category": build.assets.categories[asset_id],
        }
        node = surface.node(asset_node_name(asset_id))
        assemble_npc_scene(
            asset_node_name(asset_id), spec, src.joints, [node], [], meta, anim_set.fps, False
        )
        path = out_dir / f"{asset_node_name(asset_id)}.glb"
        export_glb(path, texcoords=True)
        written[asset_id] = path
    if spec.textures.beard_mask:
        path = out_dir / "beard_mask.png"
        path.write_bytes(beard_mask_png(build))
        written["beard_mask"] = path
    return written


def beard_mask_png(build: NpcBuild, size: int = 512) -> bytes:
    """RGB mask in the skin's UV space: one facial-hair zone per channel (moustache, chin,
    cheeks). Clients mix the hair color in by the recipe's facial hair weights."""
    import importlib
    import io

    import numpy as np

    from turingard.tools.assets.schema import PaintStage, SkinPaint
    from turingard.tools.assets.skin_paint import rasterize_mask

    nodes = [s.node() for s in build.assets.body]
    channels: list[np.ndarray] = []
    for i, zone in enumerate(build.spec.textures.beard_mask[:3]):
        stage = PaintStage(color="#000000", amount=1.0)
        paint = SkinPaint(
            id=f"beard_{i}",
            material="skin",
            zone=zone.zone,
            exclude=zone.exclude,
            feather=zone.feather,
            grain=0.0,
            stages={"young": stage, "mature": stage, "old": stage},
        )
        channels.append(rasterize_mask(nodes, paint, size))
    while len(channels) < 3:
        channels.append(np.zeros((size, size)))
    rgb = (np.clip(np.stack(channels, axis=-1), 0.0, 1.0) * 255).astype(np.uint8)
    image: object = importlib.import_module("PIL.Image")
    img = image.fromarray(rgb, "RGB")  # type: ignore[attr-defined]
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def cmd_build_npc(looks: list[Look], repo_root: Path, out_dir: Path | None = None) -> list[Path]:
    """Build the NPC assets of each look. Stylized goes to git, realistic to the store."""
    from turingard.tools.assets.store import AssetStore

    catalog = repo_root / "catalog"
    paths: list[Path] = []
    for look in looks or list_npc_looks(catalog):
        build = prepare_npc(catalog, look)
        in_git = look == "stylized" or out_dir is not None
        target = (out_dir or repo_root / "assets" / "npc") / look
        with tempfile.TemporaryDirectory() as tmp:
            dest = target if in_git else Path(tmp)
            written = export_npc(build, catalog, dest)
            files = {k: p.name for k, p in written.items()}
            index = dest / "index.json"
            index.write_text(json.dumps(npc_index(build, files), indent=1) + "\n", encoding="utf-8")
            if in_git:
                paths += [*written.values(), index]
                total = sum(p.stat().st_size for p in written.values())
                print(f"{target}: {len(written)} files, {total / 1024:.1f} KiB")
                continue
            store = AssetStore(repo_root)
            total = 0
            for p in [*written.values(), index]:
                entry = store.put(f"npc/{look}/{p.name}", p)
                total += entry.bytes
                paths.append(store.resolve(f"npc/{look}/{p.name}"))
            print(f"store:npc/{look}: {len(written)} files, {total / 1024:.1f} KiB")
    return paths
