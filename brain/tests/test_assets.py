"""Tests for the parametric asset generator (catalog YAML -> geometry -> .glb)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from turingard.tools.assets.animation import quat_from_euler, sample_all
from turingard.tools.assets.base_mesh import (
    apose_joints,
    humanoid_weights,
    load_base,
    map_bone,
    tpose,
)
from turingard.tools.assets.build import (
    find_repo_root,
    list_models,
    load_animation_set,
    load_model,
    load_rig,
    prepare,
)
from turingard.tools.assets.geometry import build_geometry, build_piece, euler_matrix
from turingard.tools.assets.glb import read_glb
from turingard.tools.assets.schema import AGE_MORPHS, LoftPart, ModelDef
from turingard.tools.assets.viewer import gallery_html, review_html

ROOT = find_repo_root(Path(__file__))
CATALOG = ROOT / "catalog"
MODELS_DIR = ROOT / "assets" / "models"
MODELS = list_models(CATALOG)
EXPECTED_ANIMS = ["idle", "walk", "attack"]
SIZE_BUDGET = 512 * 1024  # bytes per model; the repository does not use Git LFS


def test_catalog_has_the_poc_models() -> None:
    assert {"hero", "warg"} <= set(MODELS)


@pytest.mark.parametrize("model_id", MODELS)
def test_model_definitions_validate_and_build(model_id: str) -> None:
    inp = prepare(CATALOG, model_id)
    assert inp.geometry.nodes
    assert [a.name for a in inp.animations] == EXPECTED_ANIMS


@pytest.mark.parametrize("body_plan", ["humanoid", "quadruped"])
def test_rigs_and_animation_sets_match(body_plan: str) -> None:
    rig = load_rig(CATALOG, body_plan)
    anim_set = load_animation_set(CATALOG, body_plan)
    assert rig.body_plan == anim_set.body_plan == body_plan
    assert rig.bones[0].name == "root"
    for anim in sample_all(anim_set, rig):
        assert set(anim.rotations) == set(rig.bone_names())


def test_unknown_part_material_is_rejected() -> None:
    data = {
        "id": "bad",
        "body_plan": "humanoid",
        "materials": {"skin": {"color": "#ffffff"}},
        "parts": [
            {
                "id": "p",
                "kind": "box",
                "node": "body",
                "material": "nope",
                "bone": "head",
                "center": [0, 0, 0],
                "size": [1, 1, 1],
            }
        ],
    }
    with pytest.raises(ValidationError):
        ModelDef.model_validate(data)


# --------------------------------------------------------------------------- geometry


@pytest.mark.parametrize("model_id", MODELS)
def test_skin_weights_are_normalized_and_use_rig_bones(model_id: str) -> None:
    inp = prepare(CATALOG, model_id)
    bones = set(inp.rig.bone_names())
    for node in inp.geometry.nodes:
        assert len(node.weights) == len(node.verts)
        for w in node.weights:
            assert set(w) <= bones
            assert sum(w.values()) == pytest.approx(1.0)
            assert len(w) <= 4


@pytest.mark.parametrize("model_id", MODELS)
def test_geometry_is_deterministic(model_id: str) -> None:
    a, b = prepare(CATALOG, model_id).geometry, prepare(CATALOG, model_id).geometry
    for na, nb in zip(a.nodes, b.nodes, strict=True):
        assert np.array_equal(na.verts, nb.verts)
        for m in na.morphs:
            assert np.array_equal(na.morphs[m], nb.morphs[m])


def test_seed_changes_jittered_geometry() -> None:
    model = load_model(CATALOG, "warg")
    rig = load_rig(CATALOG, model.body_plan)
    other = model.model_copy(update={"seed": model.seed + 1})
    a = build_geometry(model, rig).nodes[0].verts
    b = build_geometry(other, rig).nodes[0].verts
    assert not np.array_equal(a, b)


def _signed_volume(verts: np.ndarray, faces: list[tuple[int, ...]]) -> float:
    total = 0.0
    for f in faces:
        for i in range(1, len(f) - 1):
            total += float(np.dot(verts[f[0]], np.cross(verts[f[i]], verts[f[i + 1]])))
    return total / 6.0


@pytest.mark.parametrize("model_id", MODELS)
def test_closed_parts_face_outward(model_id: str) -> None:
    inp = prepare(CATALOG, model_id)
    model = inp.model
    joints = {j.name: j for j in inp.geometry.joints}
    for part in model.parts:
        if isinstance(part, LoftPart) and "none" in (part.cap_start, part.cap_end):
            continue
        piece = build_piece(part, joints)
        assert _signed_volume(piece.verts, piece.faces) > 0, part.id


@pytest.mark.parametrize("model_id", MODELS)
def test_convex_primitives_have_outward_normals(model_id: str) -> None:
    inp = prepare(CATALOG, model_id)
    model = inp.model
    joints = {j.name: j for j in inp.geometry.joints}
    for part in model.parts:
        if isinstance(part, LoftPart):
            continue
        piece = build_piece(part, joints)
        center = piece.verts.mean(axis=0)
        for f in piece.faces:
            p = piece.verts[list(f)]
            normal = np.cross(p[1] - p[0], p[2] - p[0])
            assert float(normal @ (p.mean(axis=0) - center)) > 0, (part.id, f)


@pytest.mark.parametrize("model_id", MODELS)
def test_node_names_never_clash_with_bones(model_id: str) -> None:
    glb = read_glb(MODELS_DIR / f"{model_id}.glb")
    names = glb.node_names()
    assert len(names) == len(set(names))


def test_hero_mirrors_left_parts_exactly() -> None:
    geo = prepare(CATALOG, "hero").geometry
    nodes = {n.name: n for n in geo.nodes}
    left, right = nodes["eye_l"].verts, nodes["eye_r"].verts
    assert np.allclose(left * np.array([-1.0, 1.0, 1.0]), right)


def test_hero_age_morphs_change_shape() -> None:
    geo = prepare(CATALOG, "hero").geometry
    body = next(n for n in geo.nodes if n.name == "body")
    assert set(body.morphs) == set(AGE_MORPHS)
    old_delta = np.abs(body.morphs["age_old"] - body.verts).max()
    mature_delta = np.abs(body.morphs["age_mature"] - body.verts).max()
    assert old_delta > mature_delta > 0.005


def test_euler_matrix_and_quaternion_agree() -> None:
    angles = np.array([[30.0, -45.0, 60.0], [0.0, 90.0, 0.0], [-10.0, 5.0, 170.0]])
    for deg, q in zip(angles, quat_from_euler(angles), strict=True):
        w, x, y, z = q
        m = np.array(
            [
                [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
            ]
        )
        assert np.allclose(m, euler_matrix((float(deg[0]), float(deg[1]), float(deg[2]))))


@pytest.mark.parametrize("body_plan", ["humanoid", "quadruped"])
def test_looping_animations_close_the_loop(body_plan: str) -> None:
    rig = load_rig(CATALOG, body_plan)
    for anim in sample_all(load_animation_set(CATALOG, body_plan), rig):
        for q in anim.rotations.values():
            assert np.allclose(np.linalg.norm(q, axis=1), 1.0)
        if anim.loop:
            for bone, q in anim.rotations.items():
                assert np.allclose(np.abs(q[0] @ q[-1]), 1.0, atol=1e-6), (anim.name, bone)


# --------------------------------------------------------------------------- base meshes

BASES_DIR = ROOT / "assets" / "bases"


def test_every_mpfb_bone_maps_to_the_humanoid_rig() -> None:
    base = load_base(BASES_DIR / "human_male.npz")
    rig = set(load_rig(CATALOG, "humanoid").bone_names())
    for name in base.rig:
        assert {bone for bone, _ in map_bone(name)} <= rig


def test_base_weights_are_normalized_with_four_influences() -> None:
    base = load_base(BASES_DIR / "human_male.npz")
    rig = load_rig(CATALOG, "humanoid")
    for obj in base.objects.values():
        w, _ = humanoid_weights(obj, rig)
        assert np.allclose(w.sum(axis=1), 1.0)
        assert int((w > 0).sum(axis=1).max()) <= 4


def test_tpose_straightens_arms_along_x() -> None:
    base = load_base(BASES_DIR / "human_male.npz")
    rig = load_rig(CATALOG, "humanoid")
    joints, _ = tpose(apose_joints(base, rig))
    for side, sign in (("l", 1.0), ("r", -1.0)):
        for bone in (f"upperarm_{side}", f"forearm_{side}", f"hand_{side}"):
            head, tail = joints[bone]
            d = (tail - head) / np.linalg.norm(tail - head)
            assert np.allclose(d, [sign, 0.0, 0.0], atol=1e-9)


def test_base_mesh_ages_share_topology_and_differ() -> None:
    base = load_base(BASES_DIR / "human_male.npz")
    body = base.objects["body"]
    young, old = body.verts["young"], body.verts["old"]
    assert young.shape == old.shape
    assert 0.01 < float(np.abs(old - young).max()) < 0.2


def test_hero_real_splits_limbs_into_variant_nodes() -> None:
    nodes = {n.name for n in prepare(CATALOG, "hero_real").geometry.nodes}
    assert {"body", "arm_lower_l", "arm_hand_l", "leg_lower_r", "eye_l", "eye_r", "hair"} <= nodes


# --------------------------------------------------------------------------- committed .glb


@pytest.mark.parametrize("model_id", MODELS)
def test_committed_glb_has_bones_animations_and_variants(model_id: str) -> None:
    path = MODELS_DIR / f"{model_id}.glb"
    assert path.exists(), f"run the generator: {model_id}.glb is missing"
    glb = read_glb(path)
    model = load_model(CATALOG, model_id)
    rig = load_rig(CATALOG, model.body_plan)
    assert set(glb.joint_names()) == set(rig.bone_names())
    assert sorted(glb.animation_names()) == sorted(EXPECTED_ANIMS)
    meta = glb.meta()
    assert meta["id"] == model_id
    assert meta["body_plan"] == model.body_plan
    nodes = set(glb.node_names())
    for variant in meta["variants"]:
        assert set(variant["show"]) | set(variant["hide"]) <= nodes
    if model.age is not None:
        targets = glb.morph_target_names()
        assert targets and all(t == list(AGE_MORPHS) for t in targets.values())
    assert path.stat().st_size < SIZE_BUDGET


@pytest.mark.parametrize("model_id", ["hero", "hero_real"])
def test_hero_has_every_wound_variant(model_id: str) -> None:
    meta = read_glb(MODELS_DIR / f"{model_id}.glb").meta()
    ids = {v["id"] for v in meta["variants"]}
    assert {"scar_face", "eye_lost", "arm_amputated", "peg_leg", "iron_hand"} <= ids
    groups = {v["id"]: v["group"] for v in meta["variants"]}
    assert groups["arm_amputated"] == groups["iron_hand"] == "left_arm"


# --------------------------------------------------------------------------- viewer


def test_review_viewer_embeds_models() -> None:
    html = review_html([MODELS_DIR / "hero.glb"])
    assert "__TURINGARD_" not in html
    assert '"hero":"Z2xURg' in html  # base64 of the b"glTF" magic


def test_gallery_viewer_requires_a_commit_hash() -> None:
    assert "@0123abc/assets/models/" in gallery_html("0123abc")
    with pytest.raises(ValueError):
        gallery_html("main")


# --------------------------------------------------------------------------- Blender (optional)


def _bpy_ready() -> bool:
    from turingard.tools.assets.blender_backend import bpy_available

    return bpy_available()


@pytest.mark.skipif(not _bpy_ready(), reason="needs the optional 'assets' group (bpy)")
@pytest.mark.parametrize("model_id", MODELS)
def test_generator_is_byte_deterministic_and_assets_are_fresh(
    model_id: str, tmp_path: Path
) -> None:
    from turingard.tools.assets.cli import cmd_build

    (first,) = cmd_build([model_id], ROOT, tmp_path / "a")
    (second,) = cmd_build([model_id], ROOT, tmp_path / "b")
    assert first.read_bytes() == second.read_bytes()
    committed = MODELS_DIR / f"{model_id}.glb"
    assert first.read_bytes() == committed.read_bytes(), "assets/models is stale: rebuild it"
