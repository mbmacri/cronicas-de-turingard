"""Realistic NPC base: MakeHuman body, hair and PCA face morphs -> ``BodySource``.

Pure NumPy except the optional extraction (``extract_npc``), which needs ``bpy`` and MPFB.
"""

from __future__ import annotations

import glob
import os
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from turingard.core.rng import make_rng
from turingard.tools.assets.base_mesh import (
    BaseData,
    BaseObject,
    BoneXform,
    apose_joints,
    finger_xforms,
    humanoid_weights,
    skin,
    to_gltf,
    tpose,
)
from turingard.tools.assets.geometry import Joint
from turingard.tools.assets.npc_assets import BodySource, Surface
from turingard.tools.assets.schema import (
    NPC_FACE_COMPONENTS,
    NPC_MORPHS,
    NpcAssetSet,
    NpcBaseRecipe,
    RealisticNpcBody,
    Rig,
)

FloatArray = NDArray[np.float64]
NEUTRAL = "neutral"
EXTRAS = {"eyes": "eye", "eyebrows": "eyebrows"}


# --------------------------------------------------------------------------- PCA


def face_pca(
    samples: dict[str, NDArray[Any]], basis_key: str, k: int
) -> tuple[dict[str, FloatArray], FloatArray]:
    """PCA of face samples. ``samples[obj]`` is (n, verts, 3); the basis comes from
    ``basis_key`` (the body) and is carried to every object with the same sample weights.
    Returns obj -> (k, verts, 3) components scaled to one standard deviation, and the
    explained-variance ratio of every component (descending)."""
    body = np.asarray(samples[basis_key], dtype=np.float64)
    n = body.shape[0]
    x = body.reshape(n, -1)
    x = x - x.mean(axis=0)
    u, s, _ = np.linalg.svd(x, full_matrices=False)
    var = s * s
    explained = var / max(float(var.sum()), 1e-30)
    out: dict[str, FloatArray] = {}
    for key, value in samples.items():
        arr = np.asarray(value, dtype=np.float64)
        flat = arr.reshape(n, -1)
        flat = flat - flat.mean(axis=0)
        comps = (u[:, :k].T @ flat) / np.sqrt(max(n - 1, 1))
        out[key] = comps.reshape(k, *arr.shape[1:])
    # Deterministic sign: the largest body displacement of each component points up (+Y).
    big = out[basis_key]
    for i in range(k):
        j = int(np.argmax(np.abs(big[i]).sum(axis=1)))
        if big[i, j, 1] < 0:
            for key in out:
                out[key][i] *= -1.0
    return out, explained


def face_target_groups(folders: list[str], targets_dir: Path) -> list[tuple[list[str], list[str]]]:
    """Face target files as (negative, positive) groups: one signed value drives each pair
    (decr/incr, up/down...) and both sides (l-/r-) together, so faces stay symmetric.
    Targets without a pair are positive-only groups."""
    by_stem: dict[str, dict[str, list[str]]] = {}
    for folder in folders:
        for path in sorted(glob.glob(str(targets_dir / folder / "*.target.gz"))):
            name = os.path.basename(path)[: -len(".target.gz")]
            stem, _, suffix = name.rpartition("-")
            if not stem:
                stem, suffix = name, ""
            if stem.startswith(("l-", "r-")):
                stem = stem[2:]
            by_stem.setdefault(f"{folder}/{stem}", {}).setdefault(suffix, []).append(path)
    groups: list[tuple[list[str], list[str]]] = []
    for _, suffixes in sorted(by_stem.items()):
        if len(suffixes) == 2:
            neg, pos = sorted(suffixes)
            groups.append((sorted(suffixes[neg]), sorted(suffixes[pos])))
        else:
            groups += [([], sorted(files)) for _, files in sorted(suffixes.items())]
    return groups


# --------------------------------------------------------------------------- extraction


def extract_npc(recipe: NpcBaseRecipe, out: Path) -> Path:
    """Run MPFB once per morph and per face sample; save positions, PCA and topology."""
    from turingard.tools.assets.mpfb_extract import MPFB_MODULE, _mpfb, _world_positions  # pyright: ignore[reportPrivateUsage]

    bpy, human_service, target_service, asset_service, props = _mpfb()
    human = human_service.create_human()

    def set_macro(values: dict[str, float]) -> None:
        for key, value in sorted(dict(recipe.macro, **values).items()):
            props.set_value(key, value, entity_reference=human)
        target_service.reapply_macro_details(human)

    set_macro({})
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

    def capture(tag: str) -> None:
        human_service.refit(human)
        bpy.context.view_layer.update()
        for key, obj in objects.items():
            data[f"{key}/pos_{tag}"] = _world_positions(bpy, obj).astype(np.float32)

    capture(NEUTRAL)
    mw = np.array(rig.matrix_world)
    bones = list(rig.data.bones)
    data["rig/names"] = np.array([b.name for b in bones])
    data["rig/parents"] = np.array([b.parent.name if b.parent else "" for b in bones])
    heads = np.array([list(b.head_local) for b in bones])
    tails = np.array([list(b.tail_local) for b in bones])
    data["rig/heads"] = (heads @ mw[:3, :3].T + mw[:3, 3]).astype(np.float32)
    data["rig/tails"] = (tails @ mw[:3, :3].T + mw[:3, 3]).astype(np.float32)
    for morph, values in sorted(recipe.morphs.items()):
        set_macro(values)
        capture(morph)
    set_macro({})

    mpfb_dir = Path(importlib_path(MPFB_MODULE))
    groups = face_target_groups(recipe.face.folders, mpfb_dir / "data" / "targets")
    keys: list[tuple[list[Any], list[Any]]] = [
        (
            [target_service.load_target(human, p, weight=0.0) for p in neg],
            [target_service.load_target(human, p, weight=0.0) for p in pos],
        )
        for neg, pos in groups
    ]
    rng = make_rng(recipe.face.seed, "npc_face_samples", recipe.id)
    samples: dict[str, list[NDArray[Any]]] = {k: [] for k in objects}
    for _ in range(recipe.face.samples):
        for neg_keys, pos_keys in keys:
            v = float(np.clip(rng.normal(0.0, recipe.face.sd), -1.0, 1.0))
            if not neg_keys:
                v = abs(v)
            for key in neg_keys:
                key.value = -v if v < 0 else 0.0
            for key in pos_keys:
                key.value = v if v > 0 else 0.0
        human_service.refit(human)
        bpy.context.view_layer.update()
        for key, obj in objects.items():
            samples[key].append(_world_positions(bpy, obj).astype(np.float32))
    for neg_keys, pos_keys in keys:
        for key in neg_keys + pos_keys:
            key.value = 0.0
    comps, explained = face_pca(
        {k: np.stack(v) for k, v in samples.items()}, "body", NPC_FACE_COMPONENTS
    )
    for key in objects:
        neutral = data[f"{key}/pos_{NEUTRAL}"].astype(np.float64)
        for i in range(NPC_FACE_COMPONENTS):
            data[f"{key}/pos_face_{i:02d}"] = (neutral + recipe.face.sigmas * comps[key][i]).astype(
                np.float32
            )
    data["pca/explained"] = explained.astype(np.float64)
    data["pca/samples"] = np.array([recipe.face.samples])
    out.parent.mkdir(parents=True, exist_ok=True)
    savez: Any = np.savez_compressed
    with out.open("wb") as fh:
        savez(fh, **data)
    return out


def importlib_path(module: str) -> str:
    import importlib

    mod = importlib.import_module(module)
    assert mod.__file__ is not None
    return os.path.dirname(mod.__file__)


# --------------------------------------------------------------------------- body source


def _load(path: Path) -> tuple[BaseData, dict[str, NDArray[Any]]]:
    with np.load(path) as npz:
        d = {k: npz[k] for k in npz.files}
    keys = sorted({k.split("/")[0] for k in d} - {"rig", "pca"})
    objects: dict[str, BaseObject] = {}
    tags = [NEUTRAL, *NPC_MORPHS]
    for key in keys:
        flat, counts = d[f"{key}/face_verts"], d[f"{key}/face_counts"]
        loop_uvs = d.get(f"{key}/loop_uvs")
        faces: list[tuple[int, ...]] = []
        uvs: list[list[tuple[float, float]]] | None = [] if loop_uvs is not None else None
        k = 0
        for n in counts:
            faces.append(tuple(int(i) for i in flat[k : k + int(n)]))
            if uvs is not None and loop_uvs is not None:
                uvs.append([(float(u), float(v)) for u, v in loop_uvs[k : k + int(n)]])
            k += int(n)
        objects[key] = BaseObject(
            faces,
            {t: to_gltf(d[f"{key}/pos_{t}"]) for t in tags},
            d[f"{key}/weights"].astype(np.float64),
            [str(b) for b in d[f"{key}/weight_bones"]],
            uvs,
        )
    rig = {
        str(n): (str(p), to_gltf(h), to_gltf(t))
        for n, p, h, t in zip(
            d["rig/names"], d["rig/parents"], d["rig/heads"], d["rig/tails"], strict=True
        )
    }
    return BaseData(objects, rig), d


def normalize_heights(base: BaseData) -> None:
    """Height comes from the skeleton scale, so every morph keeps the neutral height:
    MakeHuman's female or aged bodies are shorter or taller, which would pull the arms off
    the shared joints. Each morph is scaled about the origin (feet) to the neutral height."""
    body = base.objects["body"].verts
    top = float(body[NEUTRAL][:, 1].max())
    for tag in NPC_MORPHS:
        ratio = top / float(body[tag][:, 1].max())
        if abs(ratio - 1.0) < 1e-4:
            continue
        for obj in base.objects.values():
            obj.verts[tag] = obj.verts[tag] * ratio


def resolve_npc_base(catalog: Path, base_id: str) -> Path:
    from turingard.tools.assets.build import resolve_base

    return resolve_base(catalog, base_id)


def pca_explained(catalog: Path, base_id: str) -> FloatArray:
    with np.load(resolve_npc_base(catalog, base_id)) as npz:
        return np.asarray(npz["pca/explained"], dtype=np.float64)


def realistic_body_source(spec: NpcAssetSet, catalog: Path, rig: Rig) -> BodySource:
    assert isinstance(spec.body, RealisticNpcBody)
    base, _ = _load(resolve_npc_base(catalog, spec.body.base))
    normalize_heights(base)
    joints_a = apose_joints(base, rig)
    posed, xforms = tpose(joints_a)
    curl = finger_xforms(base, spec.body.finger_curl)
    names = rig.bone_names()
    surfaces: dict[str, Surface] = {}
    for key, obj in base.objects.items():
        w, wnames = humanoid_weights(obj, rig)
        stage = obj.verts
        if curl:
            raw = obj.weights / np.maximum(obj.weights.sum(axis=1, keepdims=True), 1e-12)
            ident = {b: BoneXform(np.eye(3), base.rig[b][1], base.rig[b][1]) for b in obj.bones}
            stage = {t: skin(v, raw, obj.bones, {**ident, **curl}) for t, v in obj.verts.items()}
        posed_v = {t: skin(v, w, wnames, xforms) for t, v in stage.items()}
        neutral = posed_v[NEUTRAL]
        material = "skin" if key == "body" else EXTRAS.get(key, "hair")
        uvs = obj.face_uvs or [[(0.0, 0.0)] * len(f) for f in obj.faces]
        surfaces[key] = Surface(
            key if key != "body" else "body",
            neutral,
            list(obj.faces),
            w,
            wnames,
            {m: posed_v[m] - neutral for m in NPC_MORPHS},
            [material] * len(obj.faces),
            [True] * len(obj.faces),
            uvs,
            ["body"] * len(obj.faces) if key == "body" else [],
        )
    joints = [Joint(b.name, b.parent, posed[b.name][0], posed[b.name][1]) for b in rig.bones]
    assert names == [j.name for j in joints]
    extras = [
        Surface(
            f"body_{k}",
            s.verts,
            s.faces,
            s.weights,
            s.bones,
            s.morphs,
            s.face_material,
            s.face_smooth,
            s.face_uvs,
        )
        for k, s in surfaces.items()
        if k in EXTRAS
    ]
    hair = {k: s for k, s in surfaces.items() if k != "body" and k not in EXTRAS}
    return BodySource(joints, surfaces["body"], extras, hair)
