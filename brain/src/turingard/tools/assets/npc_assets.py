"""Shared NPC assets (humanario 5-6): one body, garments, hair and facial hair per look.

Pure NumPy and deterministic. Every asset shares the humanoid skeleton and the morph
targets in ``NPC_MORPHS``, so a client composes any NPC from an appearance recipe by
binding each piece to the body's skeleton and setting the same morph weights everywhere.
No model is exported per NPC.

- **Body:** a single mesh with all morph targets, split into region nodes (torso, arms,
  legs...) so garments can hide the skin they cover.
- **Shells** (tight garments, short hair, beards): faces of the body pushed out along the
  vertex normals. Each shell vertex comes from a body vertex, so it inherits its skin
  weights and morph deltas exactly.
- **Skirts** (loose hems) and **rigid parts** (hats, ponytails): built around the body;
  morph deltas are copied from the nearest body vertex.
"""

from __future__ import annotations

import fnmatch
import math
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from turingard.core.rng import make_rng
from turingard.tools.assets.geometry import (
    Joint,
    NodeMesh,
    Piece,
    _age_positions,  # pyright: ignore[reportPrivateUsage]
    build_piece,
    mirror_piece,
)
from turingard.tools.assets.schema import (
    NPC_MORPHS,
    NpcAssetSet,
    NpcPieceAsset,
    Part,
    Rig,
    ShellSpec,
    SkirtSpec,
    Sphere,
    StylizedNpcBody,
    Zone,
)

FloatArray = NDArray[np.float64]
Faces = list[tuple[int, ...]]
UV = tuple[float, float]


def _regions() -> dict[str, str]:
    out = {
        "root": "body_torso",
        "hips": "body_torso",
        "spine": "body_torso",
        "chest": "body_torso",
        "shoulder_l": "body_torso",
        "shoulder_r": "body_torso",
        "neck": "body_neck",
        "head": "body_head",
    }
    for s in ("l", "r"):
        out |= {
            f"upperarm_{s}": f"body_arm_upper_{s}",
            f"forearm_{s}": f"body_arm_lower_{s}",
            f"hand_{s}": f"body_hand_{s}",
            f"thigh_{s}": f"body_leg_upper_{s}",
            f"shin_{s}": f"body_leg_lower_{s}",
            f"foot_{s}": f"body_foot_{s}",
        }
    return out


REGIONS: dict[str, str] = _regions()
"""Dominant bone -> body region node."""
REGION_NODES: tuple[str, ...] = tuple(sorted(set(REGIONS.values())))


@dataclass
class Surface:
    """A skinned mesh with morph deltas, before export."""

    name: str
    verts: FloatArray
    faces: Faces
    weights: FloatArray
    """(n_verts, n_bones) over ``bones``; rows sum to 1."""
    bones: list[str]
    morphs: dict[str, FloatArray]
    """Morph name -> per-vertex delta (same shape as ``verts``)."""
    face_material: list[str]
    face_smooth: list[bool]
    face_uvs: list[list[UV]]
    face_part: list[str] = field(default_factory=list[str])
    """Source part id per face (body only; used by shell filters)."""

    def node(self, name: str | None = None) -> NodeMesh:
        weights: list[dict[str, float]] = []
        for row in self.weights:
            nz = np.nonzero(row > 1e-6)[0]
            order = nz[np.argsort(-row[nz], kind="stable")][:4]
            total = float(row[order].sum())
            weights.append({self.bones[int(i)]: float(row[i]) / total for i in order})
        return NodeMesh(
            name or self.name,
            self.verts.copy(),
            list(self.faces),
            list(self.face_material),
            list(self.face_smooth),
            weights,
            {m: self.verts + self.morphs[m] for m in NPC_MORPHS},
            [list(c) for c in self.face_uvs],
        )


@dataclass
class BodySource:
    """Everything the pieces are built from, for one look."""

    joints: list[Joint]
    body: Surface
    extras: list[Surface] = field(default_factory=list[Surface])
    """Realistic eyes and eyebrows: exported with the body, in the head region."""
    mh_assets: dict[str, Surface] = field(default_factory=dict[str, Surface])
    """Realistic hair meshes fitted by MakeHuman (keys from the extraction)."""

    def joint_map(self) -> dict[str, Joint]:
        return {j.name: j for j in self.joints}

    def joint_pairs(self) -> dict[str, tuple[FloatArray, FloatArray]]:
        return {j.name: (j.head, j.tail) for j in self.joints}


# --------------------------------------------------------------------------- geometry helpers


def vertex_normals(verts: FloatArray, faces: Faces) -> FloatArray:
    normals = np.zeros_like(verts)
    for f in faces:
        p = verts[list(f)]
        n = np.zeros(3)
        for i in range(1, len(f) - 1):
            n += np.cross(p[i] - p[0], p[i + 1] - p[0])
        for i in f:
            normals[i] += n
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    return normals / np.maximum(length, 1e-12)


def face_normals(verts: FloatArray, faces: Faces) -> FloatArray:
    out = np.zeros((len(faces), 3))
    for k, f in enumerate(faces):
        p = verts[list(f)]
        n = np.zeros(3)
        for i in range(1, len(f) - 1):
            n += np.cross(p[i] - p[0], p[i + 1] - p[0])
        out[k] = n / max(float(np.linalg.norm(n)), 1e-12)
    return out


def dominant_bones(surface: Surface) -> NDArray[np.int64]:
    return np.argmax(surface.weights, axis=1).astype(np.int64)


def face_bone_t(surface: Surface, joints: dict[str, Joint]) -> tuple[list[str], list[float]]:
    """Dominant bone of each face and the face center's position along it (0 head, 1 tail)."""
    names: list[str] = []
    ts: list[float] = []
    for f in surface.faces:
        bone = surface.bones[int(np.argmax(surface.weights[list(f)].sum(axis=0)))]
        j = joints[bone]
        axis = j.tail - j.head
        center = surface.verts[list(f)].mean(axis=0)
        ts.append(float((center - j.head) @ axis / max(float(axis @ axis), 1e-12)))
        names.append(bone)
    return names, ts


def _in_zones(bone: str, t: float, zones: list[Zone]) -> bool:
    return any(
        any(fnmatch.fnmatchcase(bone, g) for g in z.bones) and z.t[0] <= t < z.t[1] for z in zones
    )


def _in_spheres(p: FloatArray, spheres: list[Sphere]) -> bool:
    return any(
        float(np.linalg.norm(p - np.asarray(s.center, dtype=np.float64))) < s.radius
        for s in spheres
    )


def _relax(verts: FloatArray, faces: Faces, passes: int) -> FloatArray:
    """Laplacian smoothing of the vertices of ``faces`` (open boundary kept)."""
    neighbors: dict[int, set[int]] = {}
    edges: dict[tuple[int, int], int] = {}
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            neighbors.setdefault(a, set()).add(b)
            neighbors.setdefault(b, set()).add(a)
            key = (min(a, b), max(a, b))
            edges[key] = edges.get(key, 0) + 1
    boundary = {i for (a, b), c in edges.items() if c == 1 for i in (a, b)}
    movable = sorted(set(neighbors) - boundary)
    out = verts.copy()
    for _ in range(passes):
        nxt = out.copy()
        for i in movable:
            nxt[i] = 0.5 * out[i] + 0.5 * out[list(neighbors[i])].mean(axis=0)
        out = nxt
    return out


def _relax_boundary(verts: FloatArray, faces: Faces, passes: int) -> FloatArray:
    """Smooth the open edges of a shell along themselves: body faces cut by bone zones
    leave a zigzag outline (neckline, cuffs, face opening); this rounds it off."""
    edges: dict[tuple[int, int], int] = {}
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            key = (min(a, b), max(a, b))
            edges[key] = edges.get(key, 0) + 1
    nb: dict[int, list[int]] = {}
    for (a, b), c in edges.items():
        if c == 1:
            nb.setdefault(a, []).append(b)
            nb.setdefault(b, []).append(a)
    ring = sorted(i for i, n in nb.items() if len(n) == 2)
    out = verts.copy()
    for _ in range(passes):
        nxt = out.copy()
        for i in ring:
            a, b = nb[i]
            nxt[i] = 0.4 * out[i] + 0.3 * (out[a] + out[b])
        out = nxt
    return out


def _compact(
    name: str,
    verts: FloatArray,
    faces: Faces,
    weights: FloatArray,
    bones: list[str],
    morphs: dict[str, FloatArray],
    material: str | list[str],
    smooth: bool | list[bool],
    uvs: list[list[UV]],
) -> Surface:
    used = sorted({i for f in faces for i in f})
    remap = {old: new for new, old in enumerate(used)}
    rows = np.array(used, dtype=np.int64)
    n = len(faces)
    return Surface(
        name,
        verts[rows],
        [tuple(remap[i] for i in f) for f in faces],
        weights[rows],
        bones,
        {m: d[rows] for m, d in morphs.items()},
        material if isinstance(material, list) else [material] * n,
        smooth if isinstance(smooth, list) else [smooth] * n,
        uvs,
    )


def _cylinder_uvs(verts: FloatArray, faces: Faces, center: FloatArray) -> list[list[UV]]:
    """Metric UVs around a vertical axis (meters): u = arc length, v = height."""
    out: list[list[UV]] = []
    for f in faces:
        p = verts[list(f)] - center
        ang = np.arctan2(p[:, 0], p[:, 2])
        if float(ang.max() - ang.min()) > math.pi:
            ang = np.where(ang < 0, ang + 2 * math.pi, ang)
        r = max(float(np.linalg.norm(p[:, [0, 2]], axis=1).mean()), 0.03)
        out.append([(float(a * r), float(y)) for a, y in zip(ang, p[:, 1], strict=True)])
    return out


def _nearest(points: FloatArray, targets: FloatArray) -> NDArray[np.int64]:
    """Index of the nearest target for each point (brute force, chunked)."""
    out = np.empty(len(points), dtype=np.int64)
    for start in range(0, len(points), 512):
        chunk = points[start : start + 512]
        d = ((chunk[:, None, :] - targets[None, :, :]) ** 2).sum(axis=2)
        out[start : start + 512] = np.argmin(d, axis=1)
    return out


def transfer_morphs(
    points: FloatArray, body: Surface, candidates: NDArray[np.int64]
) -> dict[str, FloatArray]:
    """Morph deltas of the nearest candidate body vertex, for points built around the body."""
    idx = candidates[_nearest(points, body.verts[candidates])]
    return {m: body.morphs[m][idx].copy() for m in NPC_MORPHS}


def _bones_vertices(body: Surface, bones: set[str]) -> NDArray[np.int64]:
    dom = dominant_bones(body)
    keep = [i for i, b in enumerate(dom) if body.bones[int(b)] in bones]
    if not keep:
        raise ValueError(f"no body vertex dominated by {sorted(bones)}")
    return np.array(keep, dtype=np.int64)


# --------------------------------------------------------------------------- stylized body


def build_stylized_body(spec: StylizedNpcBody, rig: Rig, seed: int) -> BodySource:
    """Body from parametric parts; morph targets from age-style operations per morph."""
    joints = [
        Joint(b.name, b.parent, np.asarray(b.head, float), np.asarray(b.tail, float))
        for b in rig.bones
    ]
    by_name = {j.name: j for j in joints}
    pieces: list[Piece] = []
    for part in spec.parts:
        piece = build_piece(part, by_name)
        pieces.append(piece)
        if part.mirror:
            pieces.append(mirror_piece(piece))
    unknown = set(spec.morphs) - set(NPC_MORPHS)
    if unknown:
        raise ValueError(f"unknown NPC morphs {sorted(unknown)}")
    bones = rig.bone_names()
    index = {b: i for i, b in enumerate(bones)}
    verts: list[FloatArray] = []
    faces: Faces = []
    weights: list[FloatArray] = []
    mats: list[str] = []
    smooth: list[bool] = []
    uvs: list[list[UV]] = []
    parts: list[str] = []
    morphs: dict[str, list[FloatArray]] = {m: [] for m in NPC_MORPHS}
    offset = 0
    for piece in pieces:
        verts.append(piece.verts)
        faces += [tuple(i + offset for i in f) for f in piece.faces]
        w = np.zeros((len(piece.verts), len(bones)))
        for vi, wd in enumerate(piece.weights):
            for b, x in wd.items():
                w[vi, index[b]] = x
        weights.append(w)
        mats += piece.face_material or [piece.material] * len(piece.faces)
        smooth += [piece.smooth] * len(piece.faces)
        uvs += piece.face_uvs or [[(0.0, 0.0)] * len(f) for f in piece.faces]
        parts += [piece.part_id] * len(piece.faces)
        for m in NPC_MORPHS:
            ops = spec.morphs.get(m, [])
            morphs[m].append(_age_positions(ops, piece, m) - piece.verts)
        offset += len(piece.verts)
    w_all = np.vstack(weights)
    w_all /= w_all.sum(axis=1, keepdims=True)
    body = Surface(
        "body",
        np.vstack(verts),
        faces,
        w_all,
        bones,
        {m: np.vstack(v) for m, v in morphs.items()},
        mats,
        smooth,
        uvs,
        parts,
    )
    _ = seed
    return BodySource(joints, body)


# --------------------------------------------------------------------------- pieces


def build_shell(src: BodySource, spec: ShellSpec, material: str, name: str, seed: int) -> Surface:
    body = src.body
    joints = src.joint_map()
    bones_of, ts = face_bone_t(body, joints)
    fnorm = face_normals(body.verts, body.faces)
    select: list[int] = []
    for fi, f in enumerate(body.faces):
        part = body.face_part[fi] if body.face_part else "body"
        if not any(fnmatch.fnmatchcase(part, p) for p in spec.parts):
            continue
        if not _in_zones(bones_of[fi], ts[fi], spec.zones):
            continue
        if spec.front_only is not None and fnorm[fi, 2] < spec.front_only:
            continue
        if spec.exclude and _in_spheres(body.verts[list(f)].mean(axis=0), spec.exclude):
            continue
        select.append(fi)
    if not select:
        raise ValueError(f"{name}: shell selects no body faces")
    faces = [body.faces[fi] for fi in select]
    normals = vertex_normals(body.verts, body.faces)
    amount = np.full(len(body.verts), spec.offset)
    if spec.jitter > 0:
        rng = make_rng(seed, "npc_shell", name)
        amount *= 1.0 + spec.jitter * rng.uniform(-1.0, 1.0, len(body.verts))
    base = body.verts + normals * amount[:, None]
    morphed = {m: base + body.morphs[m] for m in NPC_MORPHS}
    if spec.relax:
        base = _relax(base, faces, spec.relax)
        morphed = {m: _relax(v, faces, spec.relax) for m, v in morphed.items()}
    if spec.edge_smooth:
        base = _relax_boundary(base, faces, spec.edge_smooth)
        morphed = {m: _relax_boundary(v, faces, spec.edge_smooth) for m, v in morphed.items()}
    morphs = {m: morphed[m] - base for m in NPC_MORPHS}
    center = np.array([0.0, 0.0, 0.0])
    uvs = _cylinder_uvs(base, faces, center)
    return _compact(name, base, faces, body.weights, body.bones, morphs, material, True, uvs)


def _cross_section(
    body: Surface, y: float, band: float, candidates: NDArray[np.int64]
) -> tuple[float, float, float]:
    """Half width (X), front and back extent (Z) of the body near height ``y``."""
    pts = body.verts[candidates]
    near = pts[np.abs(pts[:, 1] - y) < band]
    if len(near) == 0:
        return 0.05, 0.05, -0.05
    return float(np.abs(near[:, 0]).max()), float(near[:, 2].max()), float(near[:, 2].min())


def build_skirt(src: BodySource, spec: SkirtSpec, material: str, name: str) -> Surface:
    body = src.body
    bones = body.bones
    trunk = {"hips", "spine", "thigh_l", "thigh_r", "shin_l", "shin_r"}
    candidates = _bones_vertices(body, trunk)
    ys = np.linspace(spec.top, spec.bottom, spec.rings)
    full = spec.arc >= 359.999
    n_ang = spec.sides if full else spec.sides + 1
    half = math.radians(spec.arc) / 2
    angles = (
        np.linspace(0.0, 2 * math.pi, spec.sides, endpoint=False)
        if full
        else np.linspace(-half, half, n_ang)
    )
    verts: list[FloatArray] = []
    rx_prev = rz_prev = 0.0
    for k, y in enumerate(ys):
        s = k / max(spec.rings - 1, 1)
        hw, front, back = _cross_section(body, float(y), 0.03, candidates)
        margin = spec.top_margin + (spec.margin - spec.top_margin) * min(1.0, 3.0 * s)
        rx = max(hw + margin + spec.flare * s, rx_prev * 0.985)
        rz = max((front - back) / 2 + margin + spec.flare * s, rz_prev * 0.985)
        rx_prev, rz_prev = rx, rz
        cz = (front + back) / 2
        for a in angles:
            verts.append(np.array([rx * math.sin(a), y, cz + rz * math.cos(a)]))
    v = np.vstack(verts)
    faces: Faces = []
    for k in range(spec.rings - 1):
        for i in range(n_ang if full else n_ang - 1):
            a = k * n_ang + i
            b = k * n_ang + (i + 1) % n_ang
            faces.append((a, b, b + n_ang, a + n_ang))
    # Skinning: hips at the waist, blending toward the thigh on each side at the hem.
    w = np.zeros((len(v), len(bones)))
    hips, tl, tr = bones.index("hips"), bones.index("thigh_l"), bones.index("thigh_r")
    span = max(spec.top - spec.bottom, 1e-6)
    for i, p in enumerate(v):
        s = float(np.clip((spec.top - p[1]) / span, 0.0, 1.0))
        leg = spec.leg_follow * s * s
        side = float(np.clip(0.5 + p[0] / 0.24, 0.0, 1.0))
        w[i, hips] = 1.0 - leg
        w[i, tl] = leg * side
        w[i, tr] = leg * (1.0 - side)
    morphs = transfer_morphs(v, body, candidates)
    uvs = _cylinder_uvs(v, faces, np.array([0.0, 0.0, 0.0]))
    return Surface(
        name, v, faces, w, bones, morphs, [material] * len(faces), [True] * len(faces), uvs
    )


def build_rigid(
    src: BodySource, parts: list[Part], material: str, name: str, mat_override: bool = True
) -> Surface:
    body = src.body
    joints = src.joint_map()
    bones = body.bones
    index = {b: i for i, b in enumerate(bones)}
    pieces: list[Piece] = []
    for part in parts:
        piece = build_piece(part, joints)
        pieces.append(piece)
        if part.mirror:
            pieces.append(mirror_piece(piece))
    verts: list[FloatArray] = []
    faces: Faces = []
    weights: list[FloatArray] = []
    mats: list[str] = []
    smooth: list[bool] = []
    uvs: list[list[UV]] = []
    morphs: dict[str, list[FloatArray]] = {m: [] for m in NPC_MORPHS}
    offset = 0
    for piece in pieces:
        w = np.zeros((len(piece.verts), len(bones)))
        used: set[str] = set()
        for vi, wd in enumerate(piece.weights):
            for b, x in wd.items():
                w[vi, index[b]] = x
                used.add(b)
        candidates = _bones_vertices(body, used)
        for m, d in transfer_morphs(piece.verts, body, candidates).items():
            morphs[m].append(d)
        verts.append(piece.verts)
        faces += [tuple(i + offset for i in f) for f in piece.faces]
        weights.append(w)
        mats += [material if mat_override else piece.material] * len(piece.faces)
        smooth += [piece.smooth] * len(piece.faces)
        uvs += piece.face_uvs or [[(0.0, 0.0)] * len(f) for f in piece.faces]
        offset += len(piece.verts)
    return Surface(
        name,
        np.vstack(verts),
        faces,
        np.vstack(weights),
        bones,
        {m: np.vstack(v) for m, v in morphs.items()},
        mats,
        smooth,
        uvs,
    )


def cut_surface(surface: Surface, spheres: list[Sphere]) -> Surface:
    keep = [
        fi
        for fi, f in enumerate(surface.faces)
        if not _in_spheres(surface.verts[list(f)].mean(axis=0), spheres)
    ]
    return _compact(
        surface.name,
        surface.verts,
        [surface.faces[i] for i in keep],
        surface.weights,
        surface.bones,
        surface.morphs,
        [surface.face_material[i] for i in keep],
        [surface.face_smooth[i] for i in keep],
        [surface.face_uvs[i] for i in keep],
    )


def merge_surfaces(name: str, surfaces: list[Surface]) -> Surface:
    if not surfaces:
        raise ValueError(f"{name}: nothing to merge")
    offset = 0
    faces: Faces = []
    for s in surfaces:
        faces += [tuple(i + offset for i in f) for f in s.faces]
        offset += len(s.verts)
    return Surface(
        name,
        np.vstack([s.verts for s in surfaces]),
        faces,
        np.vstack([s.weights for s in surfaces]),
        surfaces[0].bones,
        {m: np.vstack([s.morphs[m] for s in surfaces]) for m in NPC_MORPHS},
        [x for s in surfaces for x in s.face_material],
        [x for s in surfaces for x in s.face_smooth],
        [x for s in surfaces for x in s.face_uvs],
    )


def asset_node_name(asset_id: str) -> str:
    """glTF node name for a wardrobe id (``garment.tunic`` -> ``garment_tunic``)."""
    return asset_id.replace(".", "_")


def build_piece_asset(
    src: BodySource, asset_id: str, spec: NpcPieceAsset, seed: int
) -> Surface | None:
    """The mesh of one wardrobe id, or ``None`` when it has no geometry (bald, painted
    facial hair)."""
    name = asset_node_name(asset_id)
    parts: list[Surface] = []
    if spec.mh is not None:
        if spec.mh not in src.mh_assets:
            raise KeyError(f"{asset_id}: MakeHuman asset {spec.mh!r} was not extracted")
        mh = src.mh_assets[spec.mh]
        mh = Surface(
            name,
            mh.verts,
            mh.faces,
            mh.weights,
            mh.bones,
            mh.morphs,
            [spec.material] * len(mh.faces),
            mh.face_smooth,
            mh.face_uvs,
        )
        parts.append(cut_surface(mh, spec.cut) if spec.cut else mh)
    for i, shell in enumerate(spec.shells):
        parts.append(build_shell(src, shell, spec.material, f"{name}_shell{i}", seed))
    for i, skirt in enumerate(spec.skirts):
        parts.append(build_skirt(src, skirt, spec.material, f"{name}_skirt{i}"))
    if spec.parts:
        parts.append(build_rigid(src, spec.parts, spec.material, f"{name}_parts"))
    if not parts:
        return None
    return merge_surfaces(name, parts)


def split_body(src: BodySource) -> list[Surface]:
    """Body region nodes (plus realistic eyes and brows in the head region)."""
    body = src.body
    bones_of, _ = face_bone_t(body, src.joint_map())
    groups: dict[str, list[int]] = {}
    for fi, bone in enumerate(bones_of):
        groups.setdefault(REGIONS[bone], []).append(fi)
    out: list[Surface] = []
    for region in sorted(groups):
        keep = groups[region]
        out.append(
            _compact(
                region,
                body.verts,
                [body.faces[i] for i in keep],
                body.weights,
                body.bones,
                body.morphs,
                [body.face_material[i] for i in keep],
                [body.face_smooth[i] for i in keep],
                [body.face_uvs[i] for i in keep],
            )
        )
    out += src.extras
    return out


@dataclass(frozen=True)
class NpcAssets:
    look: str
    body: list[Surface]
    pieces: dict[str, Surface]
    """Wardrobe id -> mesh (garments, hair styles, facial hair with geometry)."""
    categories: dict[str, str]
    """Wardrobe id -> garment | hair | facial_hair."""


def build_npc_assets(spec: NpcAssetSet, src: BodySource) -> NpcAssets:
    pieces: dict[str, Surface] = {}
    categories: dict[str, str] = {}
    for category, table in (
        ("garment", spec.garments),
        ("hair", spec.hair),
        ("facial_hair", spec.facial_hair),
    ):
        for asset_id, piece in sorted(table.items()):
            categories[asset_id] = category
            surface = build_piece_asset(src, asset_id, piece, spec.seed)
            if surface is not None:
                pieces[asset_id] = surface
    return NpcAssets(spec.look, split_body(src), pieces, categories)
