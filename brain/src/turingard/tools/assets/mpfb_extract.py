"""Extract a realistic base mesh from MakeHuman / MPFB into an .npz file.

Needs ``bpy`` (``uv sync --group assets``) plus, outside the repository:

- the MPFB extension installed as ``bl_ext.user_default.mpfb``, and
- the MakeHuman system assets pack (CC0) in MPFB's user data folder.

See ``docs/poc-base-mpfb.md``. The output (``assets/bases/<id>.npz``) is committed, so the
regular generator never needs MPFB. Coordinates are stored in Blender axes (Z up).
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from turingard.tools.assets.schema import AGE_STAGES, BaseRecipe

MPFB_MODULE = "bl_ext.user_default.mpfb"


def _mpfb() -> tuple[Any, Any, Any, Any, Any]:
    bpy: Any = importlib.import_module("bpy")
    addon_utils: Any = importlib.import_module("addon_utils")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if addon_utils.enable(MPFB_MODULE, default_set=True, handle_error=None) is None:
        raise RuntimeError(f"MPFB extension {MPFB_MODULE!r} is not installed")

    def load(path: str, name: str) -> Any:
        return getattr(importlib.import_module(f"{MPFB_MODULE}.{path}"), name)

    return (
        bpy,
        load("services.humanservice", "HumanService"),
        load("services.targetservice", "TargetService"),
        load("services.assetservice", "AssetService"),
        load("entities.objectproperties", "HumanObjectProperties"),
    )


def _world_positions(bpy: Any, obj: Any) -> NDArray[np.float64]:
    deps = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(deps)
    mesh = evaluated.to_mesh()
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    evaluated.to_mesh_clear()
    mw = np.array(obj.matrix_world)
    return co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]


def extract(recipe: BaseRecipe, out: Path) -> Path:
    bpy, human_service, target_service, asset_service, props = _mpfb()
    human = human_service.create_human()

    def set_macro(stage: str) -> None:
        values = dict(recipe.macro, **recipe.ages[stage])
        for key, value in sorted(values.items()):
            props.set_value(key, value, entity_reference=human)
        target_service.reapply_macro_details(human)

    set_macro("young")
    rig = human_service.add_builtin_rig(human, recipe.rig)
    objects: dict[str, Any] = {}
    for key, spec in recipe.assets.items():
        path = asset_service.find_asset_absolute_path(spec.file, asset_subdir=spec.subdir)
        if path is None:
            raise FileNotFoundError(f"MakeHuman asset {spec.subdir}/{spec.file} is not installed")
        objects[key] = human_service.add_mhclo_asset(
            path, human, asset_type=spec.type, subdiv_levels=0
        )

    data: dict[str, NDArray[Any]] = {}
    bone_names = {b.name for b in rig.data.bones}
    for key, obj in objects.items():
        mesh = obj.data
        loops = np.empty(len(mesh.loops), dtype=np.int64)
        mesh.loops.foreach_get("vertex_index", loops)
        counts = np.empty(len(mesh.polygons), dtype=np.int64)
        mesh.polygons.foreach_get("loop_total", counts)
        data[f"{key}/face_verts"] = loops
        data[f"{key}/face_counts"] = counts
        if mesh.uv_layers.active is not None:
            uvs = np.empty(len(mesh.loops) * 2, dtype=np.float32)
            mesh.uv_layers.active.data.foreach_get("uv", uvs)
            data[f"{key}/loop_uvs"] = uvs.reshape(-1, 2)
        names = [g.name for g in obj.vertex_groups]
        weights = np.zeros((len(mesh.vertices), len(names)), dtype=np.float32)
        for vertex in mesh.vertices:
            for group in vertex.groups:
                weights[vertex.index, group.group] = group.weight
        keep = [i for i, n in enumerate(names) if n in bone_names and weights[:, i].any()]
        data[f"{key}/weights"] = weights[:, keep]
        data[f"{key}/weight_bones"] = np.array([names[i] for i in keep])

    for stage in AGE_STAGES:
        set_macro(stage)
        human_service.refit(human)
        bpy.context.view_layer.update()
        for key, obj in objects.items():
            data[f"{key}/verts_{stage}"] = _world_positions(bpy, obj).astype(np.float32)
        if stage == "young":
            mw = np.array(rig.matrix_world)
            bones = list(rig.data.bones)
            data["rig/names"] = np.array([b.name for b in bones])
            data["rig/parents"] = np.array([b.parent.name if b.parent else "" for b in bones])
            heads = np.array([list(b.head_local) for b in bones])
            tails = np.array([list(b.tail_local) for b in bones])
            data["rig/heads"] = (heads @ mw[:3, :3].T + mw[:3, 3]).astype(np.float32)
            data["rig/tails"] = (tails @ mw[:3, :3].T + mw[:3, 3]).astype(np.float32)

    out.parent.mkdir(parents=True, exist_ok=True)
    savez: Any = np.savez_compressed  # numpy's stub mistypes **arrays
    with out.open("wb") as fh:
        savez(fh, **data)
    return out
