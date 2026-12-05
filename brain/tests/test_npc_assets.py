"""Shared NPC assets (humanario 6): visual contract, shells, regions, PCA, freshness."""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pytest

from turingard.simulation.appearance import load_appearance_data
from turingard.tools.assets.build import find_repo_root, load_item, load_rig
from turingard.tools.assets.glb import read_glb
from turingard.tools.assets.npc_assets import (
    REGION_NODES,
    BodySource,
    Surface,
    build_shell,
    build_stylized_body,
    vertex_normals,
)
from turingard.tools.assets.npc_build import load_npc_asset_set, prepare_npc
from turingard.tools.assets.npc_realistic import face_pca, face_target_groups
from turingard.tools.assets.schema import NPC_MORPHS, ShellSpec, StylizedNpcBody, Zone

ROOT = find_repo_root(Path(__file__))
CATALOG = ROOT / "catalog"
LOOKS = ["stylized", "realistic"]
STYLIZED_DIR = ROOT / "assets" / "npc" / "stylized"


@pytest.fixture(scope="module")
def stylized() -> BodySource:
    spec = load_npc_asset_set(CATALOG, "stylized")
    assert isinstance(spec.body, StylizedNpcBody)
    return build_stylized_body(spec.body, load_rig(CATALOG, "humanoid"), spec.seed)


def test_both_looks_draw_the_same_wardrobe_ids_and_sockets() -> None:
    """Visual contract: one recipe, any look. Same garments, hair styles, facial hair,
    accessories and sockets, and every wardrobe id has a drawing in each look."""
    data = load_appearance_data(ROOT)
    w = data.wardrobe
    sets = [load_npc_asset_set(CATALOG, look) for look in LOOKS]  # type: ignore[arg-type]
    for spec in sets:
        assert set(spec.garments) == set(w.garments)
        assert set(spec.hair) == set(w.hair_styles)
        assert set(spec.facial_hair) == set(w.facial_hair)
        assert set(spec.accessories) == set(w.accessories)
        for acc_id, item_id in spec.accessories.items():
            item = load_item(CATALOG, item_id)
            assert item.look == spec.look
            assert w.accessories[acc_id].socket in item.slots
            assert w.accessories[acc_id].socket in spec.sockets
    a, b = sets
    assert set(a.sockets) == set(b.sockets)
    assert {k: s.bone for k, s in a.sockets.items()} == {k: s.bone for k, s in b.sockets.items()}
    for table in ("garments", "hair", "facial_hair"):
        for asset_id in getattr(a, table):
            pa, pb = getattr(a, table)[asset_id], getattr(b, table)[asset_id]
            assert pa.covers == pb.covers, asset_id
            assert pa.hides_hair == pb.hides_hair, asset_id


def test_stylized_body_has_every_npc_morph(stylized: BodySource) -> None:
    body = stylized.body
    assert set(body.morphs) == set(NPC_MORPHS)
    for name in NPC_MORPHS:
        moved = np.linalg.norm(body.morphs[name], axis=1).max()
        assert moved > 1e-3, f"morph {name} does nothing"
    assert np.allclose(body.weights.sum(axis=1), 1.0)


def test_shells_inherit_the_body_morphs_exactly(stylized: BodySource) -> None:
    """A shell vertex is its body vertex pushed along the normal, with the same skin
    weights and morph deltas: one garment mesh fits every body."""
    body = stylized.body
    offset = 0.01
    spec = ShellSpec(zones=[Zone(bones=["chest", "spine"])], offset=offset)
    shell = build_shell(stylized, spec, "cloth", "test", 0)
    normals = vertex_normals(body.verts, body.faces)
    pushed = body.verts + normals * offset
    for i in range(len(shell.verts)):
        diff = pushed - shell.verts[i]
        dist = np.sqrt((diff * diff).sum(axis=1))
        j = int(np.argmin(dist))
        assert float(dist[j]) < 1e-9
        assert np.allclose(shell.weights[i], body.weights[j])
        for name in NPC_MORPHS:
            assert np.allclose(shell.morphs[name][i], body.morphs[name][j])


def _check_surface(s: Surface) -> None:
    assert set(s.morphs) == set(NPC_MORPHS)
    assert np.allclose(s.weights.sum(axis=1), 1.0, atol=1e-6)
    assert len(s.face_material) == len(s.faces) == len(s.face_uvs)
    for d in s.morphs.values():
        assert d.shape == s.verts.shape


def test_every_stylized_piece_is_skinned_with_all_morphs() -> None:
    build = prepare_npc(CATALOG, "stylized")
    regions = {s.name for s in build.assets.body}
    assert regions <= set(REGION_NODES)
    for s in build.assets.body:
        _check_surface(s)
    spec = build.spec
    for asset_id, surface in build.assets.pieces.items():
        _check_surface(surface)
        piece = (spec.garments | spec.hair | spec.facial_hair)[asset_id]
        assert set(piece.covers) <= set(REGION_NODES)
    assert "hair.bald" not in build.assets.pieces  # no geometry, nothing to load


def test_committed_stylized_assets_list_every_piece_and_morph() -> None:
    import json

    index = json.loads((STYLIZED_DIR / "index.json").read_text(encoding="utf-8"))
    assert index["morphs"] == list(NPC_MORPHS)
    for asset_id, entry in index["pieces"].items():
        if entry["file"] is None:
            continue
        glb = read_glb(STYLIZED_DIR / entry["file"])
        assert glb.meta()["id"] == asset_id
        for mesh in glb.json["meshes"]:
            assert mesh["extras"]["targetNames"] == list(NPC_MORPHS)
    body = read_glb(STYLIZED_DIR / index["body"])
    assert sorted(body.animation_names()) == ["attack", "idle", "walk"]
    nodes = set(body.node_names())
    assert {f"socket_{s}" for s in index["sockets"]} <= nodes
    total = sum(p.stat().st_size for p in STYLIZED_DIR.glob("*.glb"))
    gz = sum(len(gzip.compress(p.read_bytes())) for p in STYLIZED_DIR.glob("*.glb"))
    assert total < 3 * 1024 * 1024 and gz < 1024 * 1024  # the light look stays light


def test_face_pca_finds_the_true_components() -> None:
    rng = np.random.default_rng(0)
    n, v = 200, 50
    basis = rng.normal(size=(3, v, 3))
    weights = rng.normal(size=(n, 3)) * np.array([3.0, 2.0, 1.0])
    body = np.einsum("nk,kvc->nvc", weights, basis) + rng.normal(scale=0.01, size=(n, v, 3))
    hair = body[:, :10] * 0.5  # the hair moves with half of its nearest body vertices
    comps, explained = face_pca({"body": body, "hair": hair}, "body", 3)
    assert explained[:3].sum() > 0.99
    assert comps["body"].shape == (3, v, 3) and comps["hair"].shape == (3, 10, 3)
    flat = comps["body"].reshape(3, -1)
    gram = flat @ flat.T
    assert np.allclose(gram - np.diag(np.diag(gram)), 0.0, atol=1e-6 * gram.max())
    # The hair follows the same component (half the displacement of its body vertices).
    assert np.allclose(comps["hair"][0], comps["body"][0][:10] * 0.5, atol=1e-6)


def test_face_targets_pair_up_and_mirror(tmp_path: Path) -> None:
    for name in [
        "nose-base-down",
        "nose-base-up",
        "l-cheek-bones-decr",
        "l-cheek-bones-incr",
        "r-cheek-bones-decr",
        "r-cheek-bones-incr",
        "chin-cleft",
    ]:
        folder = tmp_path / ("cheek" if "cheek" in name else name.split("-")[0])
        folder.mkdir(exist_ok=True)
        (folder / f"{name}.target.gz").write_bytes(b"")
    groups = face_target_groups(["nose", "cheek", "chin"], tmp_path)
    by_size = sorted((len(neg), len(pos)) for neg, pos in groups)
    assert by_size == [(0, 1), (1, 1), (2, 2)]


def _bpy_ready() -> bool:
    from turingard.tools.assets.blender_backend import bpy_available

    return bpy_available()


@pytest.mark.skipif(not _bpy_ready(), reason="needs the optional 'assets' group (bpy)")
def test_stylized_npc_export_is_deterministic_and_fresh(tmp_path: Path) -> None:
    from turingard.tools.assets.npc_build import export_npc

    build = prepare_npc(CATALOG, "stylized")
    first = export_npc(build, CATALOG, tmp_path / "a")
    second = export_npc(build, CATALOG, tmp_path / "b")
    for key, path in first.items():
        assert path.read_bytes() == second[key].read_bytes(), key
        committed = STYLIZED_DIR / path.name
        assert path.read_bytes() == committed.read_bytes(), f"{path.name} is stale: rebuild it"
