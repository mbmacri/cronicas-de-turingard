"""Tests for the parametric asset generator (catalog YAML -> geometry -> .glb)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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
    list_items,
    list_models,
    load_animation_set,
    load_item,
    load_model,
    load_rig,
    prepare,
    prepare_item,
)
from turingard.tools.assets.geometry import (
    ITEM_BONE,
    build_geometry,
    build_item_geometry,
    build_piece,
    euler_matrix,
)
from turingard.tools.assets.glb import read_glb
from turingard.tools.assets.schema import AGE_MORPHS, LoftPart, ModelDef, Quilting
from turingard.tools.assets.store import AssetStore, object_key
from turingard.tools.assets.textures import quilting_maps, strands_maps
from turingard.tools.assets.viewer import gallery_html, review_html

ROOT = find_repo_root(Path(__file__))
CATALOG = ROOT / "catalog"
MODELS_DIR = ROOT / "assets" / "models"
ALL_MODELS = list_models(CATALOG)


def _inputs_available(model_id: str) -> bool:
    """Models whose inputs live in the content store (large bases, textures) can only be
    built where that store exists; CI checks them through the manifest instead."""
    try:
        prepare(CATALOG, model_id)
    except (FileNotFoundError, KeyError):
        return False
    return True


MODELS = [m for m in ALL_MODELS if _inputs_available(m)]
GIT_MODELS = [m for m in ALL_MODELS if load_model(CATALOG, m).storage == "git"]
EXPECTED_ANIMS = ["idle", "walk", "attack"]
SIZE_BUDGET = 512 * 1024  # bytes per model; the repository does not use Git LFS


def test_catalog_has_the_poc_models() -> None:
    assert {"hero", "warg", "hero_real"} <= set(MODELS)
    assert "hero_hd" in ALL_MODELS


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


@pytest.mark.parametrize("model_id", GIT_MODELS)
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


# --------------------------------------------------------------------------- visual contract


def _looks() -> dict[str, list[ModelDef]]:
    by_character: dict[str, list[ModelDef]] = {}
    for model_id in ALL_MODELS:
        model = load_model(CATALOG, model_id)
        by_character.setdefault(model.character or model.id, []).append(model)
    return by_character


def test_hero_has_a_stylized_and_a_realistic_look() -> None:
    looks = {m.look for m in _looks()["hero"]}
    assert looks == {"stylized", "realistic"}


@pytest.mark.parametrize("character", sorted(_looks()))
def test_every_look_of_a_character_honors_the_same_contract(character: str) -> None:
    """Game logic addresses a character by state (age, wounds, gear); any look can render
    it: same body plan (rig and animations), same variant ids and groups, same age morphs."""
    models = _looks()[character]
    reference = models[0]
    for other in models[1:]:
        assert other.body_plan == reference.body_plan
        assert {(v.id, v.group) for v in other.variants} == {
            (v.id, v.group) for v in reference.variants
        }
        assert (other.age is None) == (reference.age is None)
        assert {n: s.bone for n, s in other.sockets.items()} == {
            n: s.bone for n, s in reference.sockets.items()
        }


def test_skin_paint_mask_follows_the_3d_zone() -> None:
    from turingard.tools.assets.geometry import NodeMesh
    from turingard.tools.assets.schema import SkinPaint
    from turingard.tools.assets.skin_paint import rasterize_mask

    def quad(x: float) -> NodeMesh:
        verts = np.array(
            [[x, 0, 0], [x + 0.1, 0, 0], [x + 0.1, 0.1, 0], [x, 0.1, 0]], dtype=np.float64
        )
        uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        return NodeMesh(
            "n", verts, [(0, 1, 2, 3)], ["skin"], [True], [{"head": 1.0}] * 4, face_uvs=[uv]
        )

    paint = SkinPaint.model_validate(
        {
            "id": "beard",
            "material": "skin",
            "zone": {"center": [0.05, 0.05, 0], "radii": [0.2, 0.2, 0.2]},
            "stages": {s: {"color": "#000000", "amount": 1} for s in ("young", "mature", "old")},
        }
    )
    assert rasterize_mask([quad(0.0)], paint, 32).max() > 0.9
    assert rasterize_mask([quad(5.0)], paint, 32).max() == 0.0


# --------------------------------------------------------------------------- content store


def test_store_round_trip_and_manifest(tmp_path: Path) -> None:
    store = AssetStore(tmp_path, tmp_path / "store")
    src = tmp_path / "a.bin"
    src.write_bytes(b"chainmail")
    entry = store.put("textures/x/base_color.png", src)
    assert store.resolve("textures/x/base_color.png").read_bytes() == b"chainmail"
    assert (tmp_path / "store" / object_key(entry.sha256)).exists()
    assert object_key(entry.sha256).startswith(f"sha256/{entry.sha256[:2]}/")
    named = store.named("textures/x/base_color.png")
    assert named.suffix == ".png" and named.read_bytes() == b"chainmail"
    out = store.export(["textures/x/base_color.png"], tmp_path / "out")
    assert out[0] == tmp_path / "out" / "textures/x/base_color.png"


def test_store_detects_missing_objects(tmp_path: Path) -> None:
    store = AssetStore(tmp_path, tmp_path / "store")
    src = tmp_path / "a.bin"
    src.write_bytes(b"x")
    store.put("models/m.glb", src)
    other = AssetStore(tmp_path, tmp_path / "empty")  # same manifest, empty store
    with pytest.raises(FileNotFoundError):
        other.resolve("models/m.glb")


def test_committed_manifest_lists_the_final_look_assets() -> None:
    manifest = AssetStore(ROOT).manifest()
    assert "models/hero_hd.glb" in manifest
    assert "bases/human_male_hd.npz" in manifest
    for stage in ("young", "mature", "old"):
        assert f"textures/skin_{stage}/base_color.jpg" in manifest


def test_procedural_textures_are_deterministic_and_tileable() -> None:
    a, _ = strands_maps(64, seed=3)
    b, _ = strands_maps(64, seed=3)
    c, _ = strands_maps(64, seed=4)
    assert np.array_equal(a, b) and not np.array_equal(a, c)
    slope, shade = quilting_maps(64, Quilting(lines=4))
    assert np.allclose(shade[:, :16], shade[:, 16:32])  # repeats every channel
    assert slope.shape == (64, 64)


@pytest.mark.skipif("hero_hd" not in MODELS, reason="needs the local content store")
def test_hero_hd_garments_cover_and_split_like_the_body() -> None:
    inp = prepare(CATALOG, "hero_hd")
    nodes = {n.name: n for n in inp.geometry.nodes}
    body_mats = set(nodes["body"].face_material)
    assert {"gambeson", "chainmail", "skin"} <= body_mats
    assert "leather" in set(nodes["arm_hand_l"].face_material)  # gloves follow the hand
    assert "leather_dark" in set(nodes["leg_lower_r"].face_material)  # boots follow the leg
    uvs = nodes["body"].face_uvs
    assert uvs is not None and any(abs(u) > 1.0 for f in uvs for u, _ in f)  # tiling
    age = inp.meta["age"]
    assert isinstance(age, dict) and "textures" in age


# --------------------------------------------------------------------------- committed .glb


@pytest.mark.parametrize("model_id", GIT_MODELS)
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


# --------------------------------------------------------------------------- equipment

ALL_ITEMS = list_items(CATALOG)


def _node_world(nodes: list[dict[str, Any]], index: int) -> np.ndarray:
    """World matrix of a glTF node, walking up its parents (rest pose)."""
    parent: dict[int, int] = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    world = np.eye(4)
    k: int | None = index
    while k is not None:
        node = nodes[k]
        local = np.eye(4)
        x, y, z, w = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
        local[:3, :3] = [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
        local[:3, :3] *= np.array(node.get("scale", [1.0, 1.0, 1.0]))
        local[:3, 3] = node.get("translation", [0.0, 0.0, 0.0])
        world = local @ world
        k = parent.get(k)
    return world


def test_catalog_has_the_poc_items() -> None:
    assert {"sword", "sword_hd", "shield", "shield_hd"} <= set(ALL_ITEMS)


@pytest.mark.parametrize("model_id", ["hero", "hero_real", "hero_hd"])
def test_heroes_declare_the_equipment_sockets(model_id: str) -> None:
    model = load_model(CATALOG, model_id)
    rig = load_rig(CATALOG, model.body_plan)
    assert set(model.sockets) == {"grip_r", "grip_l", "shield_l", "back"}
    assert all(s.bone in rig.bone_names() for s in model.sockets.values())


@pytest.mark.parametrize("model_id", ["hero", "hero_real"])
def test_committed_sockets_sit_where_the_yaml_says(model_id: str) -> None:
    """Socket nodes hang from their bone and, in rest pose, match the declared transform."""
    glb = read_glb(MODELS_DIR / f"{model_id}.glb")
    nodes: list[dict[str, Any]] = glb.json["nodes"]
    names = [n.get("name") for n in nodes]
    parent: dict[int, int] = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    model = load_model(CATALOG, model_id)
    assert set(glb.meta()["sockets"]) == set(model.sockets)
    for name, sock in model.sockets.items():
        index = names.index(f"socket_{name}")
        assert names[parent[index]] == sock.bone
        world = _node_world(nodes, index)
        assert np.allclose(world[:3, 3], sock.position, atol=1e-4)
        assert np.allclose(world[:3, :3], euler_matrix(sock.rotation), atol=1e-4)


@pytest.mark.parametrize("item_id", ALL_ITEMS)
def test_items_are_static_with_the_grip_at_the_origin(item_id: str) -> None:
    item = load_item(CATALOG, item_id)
    nodes = build_item_geometry(item)
    assert nodes
    verts = np.concatenate([n.verts for n in nodes])
    low, high = verts.min(axis=0), verts.max(axis=0)
    # The grip (or the strap the forearm passes behind) is at the origin: inside the
    # item's bounds give or take 2 cm, so items are not authored off-center by mistake.
    assert np.all(low < 0.02) and np.all(high > -0.02), "the grip point must lie on the item"
    assert all(set(w) == {ITEM_BONE} for n in nodes for w in n.weights)
    glb = read_glb(MODELS_DIR / "items" / f"{item_id}.glb")
    assert not glb.joint_names() and not glb.animation_names()
    meta = glb.meta()
    assert meta["kind"] == "item" and meta["slots"] == item.slots
    assert (MODELS_DIR / "items" / f"{item_id}.glb").stat().st_size < SIZE_BUDGET


def test_every_item_look_fits_a_known_socket() -> None:
    """Each logical item has one definition per look and fits sockets that the heroes or
    the NPC bodies declare."""
    from turingard.tools.assets.npc_build import list_npc_looks, load_npc_asset_set

    by_item: dict[str, set[str]] = {}
    sockets = set(load_model(CATALOG, "hero").sockets)
    for look in list_npc_looks(CATALOG):
        sockets |= set(load_npc_asset_set(CATALOG, look).sockets)
    for item_id in ALL_ITEMS:
        item = load_item(CATALOG, item_id)
        logical = item.item or item.id
        assert item.look not in by_item.get(logical, set()), f"two {item.look} {logical}s"
        by_item.setdefault(logical, set()).add(item.look)
        assert set(item.slots) <= sockets
    assert all(looks == {"stylized", "realistic"} for looks in by_item.values())


# --------------------------------------------------------------------------- viewer


def test_review_viewer_embeds_models() -> None:
    html = review_html([MODELS_DIR / "hero.glb"], items=[MODELS_DIR / "items" / "sword.glb"])
    assert "__TURINGARD_" not in html
    assert '"hero":"Z2xURg' in html  # base64 of the b"glTF" magic
    assert '"sword":{"b64":"Z2xURg' in html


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
    if load_model(CATALOG, model_id).storage == "store":
        committed = AssetStore(ROOT).resolve(f"models/{model_id}.glb")
    else:
        committed = MODELS_DIR / f"{model_id}.glb"
    assert first.read_bytes() == committed.read_bytes(), "generated asset is stale: rebuild it"


@pytest.mark.skipif(not _bpy_ready(), reason="needs the optional 'assets' group (bpy)")
@pytest.mark.parametrize("item_id", ALL_ITEMS)
def test_items_are_byte_deterministic_and_fresh(item_id: str, tmp_path: Path) -> None:
    from turingard.tools.assets.cli import cmd_build_items

    try:
        prepare_item(CATALOG, item_id)
    except (FileNotFoundError, KeyError):
        pytest.skip("needs the local content store (textures)")
    (first,) = cmd_build_items([item_id], CATALOG, tmp_path / "a")
    (second,) = cmd_build_items([item_id], CATALOG, tmp_path / "b")
    assert first.read_bytes() == second.read_bytes()
    committed = MODELS_DIR / "items" / f"{item_id}.glb"
    assert first.read_bytes() == committed.read_bytes(), "generated item is stale: rebuild it"
