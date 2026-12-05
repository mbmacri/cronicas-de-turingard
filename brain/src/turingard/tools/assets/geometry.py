"""Pure geometry: turn a model definition into skinned, morphable meshes (no Blender).

Everything here is deterministic NumPy. The Blender backend only assembles the result
and writes the glTF file, so most of the generator is testable without ``bpy``.
"""

from __future__ import annotations

import fnmatch
import math
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from turingard.core.rng import make_rng
from turingard.tools.assets.base_mesh import BaseData, build_base_pieces
from turingard.tools.assets.schema import (
    AGE_MORPHS,
    AgeOp,
    BendOp,
    BoxPart,
    EllipsoidPart,
    InflateOp,
    ItemDef,
    LoftPart,
    ModelDef,
    Part,
    RadialOp,
    Rig,
    ScaleOp,
    Vec3,
)

FloatArray = NDArray[np.float64]
Weights = dict[str, float]


@dataclass(frozen=True)
class Joint:
    name: str
    parent: str | None
    head: FloatArray
    tail: FloatArray


@dataclass
class Piece:
    """Geometry of one part, before it is merged into its node."""

    part_id: str
    node: str
    material: str
    smooth: bool
    verts: FloatArray
    anchors: FloatArray
    """Per-vertex point on the part axis (used by radial age ops and jitter)."""
    faces: list[tuple[int, ...]]
    weights: list[Weights]
    face_material: list[str] | None = None
    """Per-face materials (base meshes); ``None`` means ``material`` everywhere."""
    morph_base: dict[str, FloatArray] = field(default_factory=dict[str, FloatArray])
    """age stage -> starting positions before age ops (base meshes bring their own)."""
    face_uvs: list[list[tuple[float, float]]] | None = None
    uv_space: str = "metric"
    """"metric": UVs in meters, divided by the material's ``tile``; "texture": final UVs."""


@dataclass
class NodeMesh:
    name: str
    verts: FloatArray
    faces: list[tuple[int, ...]]
    face_material: list[str]
    face_smooth: list[bool]
    weights: list[Weights]
    morphs: dict[str, FloatArray] = field(default_factory=dict[str, FloatArray])
    face_uvs: list[list[tuple[float, float]]] | None = None


@dataclass
class BuiltGeometry:
    joints: list[Joint]
    nodes: list[NodeMesh]


# --------------------------------------------------------------------------- helpers


def _v(x: Vec3 | tuple[float, ...]) -> FloatArray:
    return np.asarray(x, dtype=np.float64)


def _unit(x: FloatArray) -> FloatArray:
    n = float(np.linalg.norm(x))
    if n < 1e-12:
        raise ValueError("zero-length vector")
    return x / n


def euler_matrix(deg: Vec3) -> FloatArray:
    """Rotation matrix for Euler degrees applied Z first, then Y, then X (R = Rx Ry Rz)."""
    x, y, z = (math.radians(a) for a in deg)
    cx, sx, cy, sy, cz, sz = (
        math.cos(x),
        math.sin(x),
        math.cos(y),
        math.sin(y),
        math.cos(z),
        math.sin(z),
    )
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float64)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float64)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float64)
    return rx @ ry @ rz


def mirror_name(name: str) -> str:
    if name.endswith("_l"):
        return name[:-2] + "_r"
    if name.endswith("_r"):
        return name[:-2] + "_l"
    return name.replace("_l_", "_r_") if "_l_" in name else name.replace("_r_", "_l_")


def resolve_joints(
    rig: Rig, model: ModelDef, base_joints: dict[str, tuple[FloatArray, FloatArray]] | None = None
) -> list[Joint]:
    """Joint positions: the rig's defaults, replaced by the base mesh's skeleton (if any),
    replaced by the model's own ``joints`` overrides."""
    names = set(rig.bone_names())
    unknown = set(model.joints) - names
    if unknown:
        raise ValueError(f"{model.id}: joint overrides for unknown bones {sorted(unknown)}")
    joints: list[Joint] = []
    for bone in rig.bones:
        head, tail = _v(bone.head), _v(bone.tail)
        if base_joints and bone.name in base_joints:
            head, tail = base_joints[bone.name]
        if bone.name in model.joints:
            head, tail = (_v(x) for x in model.joints[bone.name])
        joints.append(Joint(bone.name, bone.parent, head, tail))
    return joints


# --------------------------------------------------------------------------- lofts


def _path_point(
    segs: list[tuple[FloatArray, FloatArray]], t: float
) -> tuple[FloatArray, int, float]:
    i = min(max(math.floor(t), 0), len(segs) - 1)
    u = t - i
    head, tail = segs[i]
    return head + u * (tail - head), i, u


def _path_dir(segs: list[tuple[FloatArray, FloatArray]], i: int, u: float) -> FloatArray:
    d = _unit(segs[i][1] - segs[i][0])
    # Smooth the direction across joints to avoid twisting seams.
    if u < 0.15 and i > 0:
        prev = _unit(segs[i - 1][1] - segs[i - 1][0])
        k = 0.5 + 0.5 * max(u, 0.0) / 0.15
        d = _unit(k * d + (1 - k) * prev)
    elif u > 0.85 and i < len(segs) - 1:
        nxt = _unit(segs[i + 1][1] - segs[i + 1][0])
        k = 0.5 + 0.5 * (1 - min(u, 1.0)) / 0.15
        d = _unit(k * d + (1 - k) * nxt)
    return d


def _loft_weights(path: list[str], i: int, u: float, blend: float) -> Weights:
    w: Weights = {path[i]: 1.0}
    if blend <= 0:
        return w
    if i > 0 and u < blend:
        prev = 0.5 * (1 - max(u, 0.0) / blend)
        w = {path[i - 1]: prev, path[i]: 1 - prev}
    elif i < len(path) - 1 and u > 1 - blend:
        nxt = 0.5 * (1 - (1 - min(u, 1.0)) / blend)
        w = {path[i]: 1 - nxt, path[i + 1]: nxt}
    return w


def build_loft(part: LoftPart, joints: dict[str, Joint]) -> Piece:
    for name in part.path:
        if name not in joints:
            raise ValueError(f"part {part.id!r}: unknown bone {name!r}")
    segs = [(joints[n].head, joints[n].tail) for n in part.path]
    overall = _unit(segs[-1][1] - segs[0][0]) if len(segs) > 1 else _unit(segs[0][1] - segs[0][0])
    ref = _v((1, 0, 0)) if abs(float(overall[0])) < 0.9 else _v((0, 1, 0))
    # The second ring axis must point front (+Z), or up (+Y) for paths along Z. When the
    # right-handed frame points it the other way, flip it and reverse the winding.
    front = _v((0, 0, 1)) if abs(float(overall[2])) < 0.9 else _v((0, 1, 0))
    flip = float(np.cross(overall, _unit(ref - float(ref @ overall) * overall)) @ front) < 0
    sign = -1.0 if flip else 1.0

    n = part.sides
    angles = [2 * math.pi * (j + 0.5) / n for j in range(n)]
    verts: list[FloatArray] = []
    anchors: list[FloatArray] = []
    weights: list[Weights] = []
    for ring in part.rings:
        t, r1, r2 = ring[0], ring[1], ring[2]
        o1, o2 = (ring[3], ring[4]) if len(ring) == 5 else (0.0, 0.0)
        center, i, u = _path_point(segs, t)
        d = _path_dir(segs, i, u)
        a1 = _unit(ref - float(ref @ d) * d)
        a2 = sign * np.cross(d, a1)
        c = center + o1 * a1 + o2 * a2
        w = _loft_weights(part.path, i, u, part.blend)
        for ang in angles:
            verts.append(c + r1 * math.cos(ang) * a1 + r2 * math.sin(ang) * a2)
            anchors.append(c)
            weights.append(w)

    faces: list[tuple[int, ...]] = []
    for k in range(len(part.rings) - 1):
        b0, b1 = k * n, (k + 1) * n
        for j in range(n):
            j1 = (j + 1) % n
            faces.append((b0 + j, b0 + j1, b1 + j1, b1 + j))

    def cap(kind: str, ring_index: int, sign: float) -> None:
        if kind == "none":
            return
        base = ring_index * n
        idx = list(range(base, base + n))
        if kind == "flat":
            faces.append(tuple(idx) if sign > 0 else tuple(reversed(idx)))
            return
        ring = part.rings[ring_index]
        center, i, u = _path_point(segs, ring[0])
        d = _path_dir(segs, i, u)
        ring_center = anchors[base]
        bulge = 0.6 * min(ring[1], ring[2])
        verts.append(ring_center + sign * bulge * d)
        anchors.append(ring_center)
        weights.append(weights[base])
        tip = len(verts) - 1
        for j in range(n):
            a, b = idx[j], idx[(j + 1) % n]
            faces.append((a, b, tip) if sign > 0 else (b, a, tip))
        del center

    cap(part.cap_start, 0, -1.0)
    cap(part.cap_end, len(part.rings) - 1, 1.0)
    if flip:
        faces = [tuple(reversed(f)) for f in faces]
    return Piece(
        part.id,
        part.node,
        part.material,
        part.smooth,
        np.array(verts),
        np.array(anchors),
        faces,
        weights,
        face_uvs=_loft_uvs(part, faces, np.array(anchors), len(part.rings) * n),
    )


def _loft_uvs(
    part: LoftPart, faces: list[tuple[int, ...]], anchors: FloatArray, n_ring_verts: int
) -> list[list[tuple[float, float]]]:
    """Metric UVs: U around the loft (mean circumference), V along it (meters)."""
    n = part.sides
    centers = anchors[0:n_ring_verts:n]
    v_ring = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(centers, axis=0), axis=1))])
    circumference = float(np.mean([math.pi * (r[1] + r[2]) for r in part.rings]))
    out: list[list[tuple[float, float]]] = []
    for f in faces:
        ring_corners = [i for i in f if i < n_ring_verts]
        js = [i % n for i in ring_corners]
        wrap = bool(js) and max(js) - min(js) > n // 2
        uv: list[tuple[float, float]] = []
        for i in f:
            if i < n_ring_verts:
                j = i % n
                if wrap and j < n // 2:
                    j += n
                uv.append(((j + 0.5) / n * circumference, float(v_ring[i // n])))
            else:  # cap tip: average of the ring corners
                ring_uv = [
                    (((k % n) + 0.5) / n * circumference, float(v_ring[k // n]))
                    for k in ring_corners
                ]
                uv.append(
                    (
                        sum(a for a, _ in ring_uv) / len(ring_uv),
                        sum(b for _, b in ring_uv) / len(ring_uv),
                    )
                )
        out.append(uv)
    return out


# --------------------------------------------------------------------------- primitives


def _bone_weights(part: EllipsoidPart | BoxPart, joints: dict[str, Joint]) -> Weights:
    w = part.weights or {part.bone: 1.0}
    for name in w:
        if name not in joints:
            raise ValueError(f"part {part.id!r}: unknown bone {name!r}")
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}


def build_ellipsoid(part: EllipsoidPart, joints: dict[str, Joint]) -> Piece:
    lat0, lat1 = (math.radians(a) for a in part.lat)
    rot = euler_matrix(part.rot)
    radii = _v(part.radii)
    center = _v(part.center)
    seg = part.segments
    south_pole = part.lat[0] <= -90.0
    north_pole = part.lat[1] >= 90.0
    lats = [lat0 + (lat1 - lat0) * k / part.rings for k in range(part.rings + 1)]
    ring_lats = lats[1 if south_pole else 0 : len(lats) - 1 if north_pole else len(lats)]

    local: list[FloatArray] = []
    for lat in ring_lats:
        for j in range(seg):
            lon = 2 * math.pi * (j + 0.5) / seg
            local.append(
                _v((math.cos(lat) * math.sin(lon), math.sin(lat), math.cos(lat) * math.cos(lon)))
            )
    faces: list[tuple[int, ...]] = []
    nr = len(ring_lats)
    for k in range(nr - 1):
        for j in range(seg):
            j1 = (j + 1) % seg
            a, b = k * seg + j, k * seg + j1
            c, d = (k + 1) * seg + j1, (k + 1) * seg + j
            faces.append((a, b, c, d))
    bottom = list(range(seg))
    top = list(range((nr - 1) * seg, nr * seg))
    if south_pole:
        local.append(_v((0, -1, 0)))
        p = len(local) - 1
        faces.extend((bottom[(j + 1) % seg], bottom[j], p) for j in range(seg))
    else:
        faces.append(tuple(reversed(bottom)))
    if north_pole:
        local.append(_v((0, 1, 0)))
        p = len(local) - 1
        faces.extend((top[j], top[(j + 1) % seg], p) for j in range(seg))
    else:
        faces.append(tuple(top))

    verts = np.array([center + rot @ (q * radii) for q in local])
    w = _bone_weights(part, joints)
    # Metric UVs: longitude around Y (seam at the back), latitude up, scaled by the radii.
    r_h = float((radii[0] + radii[2]) / 2)
    face_uvs: list[list[tuple[float, float]]] = []
    for f in faces:
        lon = np.array([math.atan2(local[i][0], local[i][2]) for i in f])
        lat = np.array([math.asin(max(-1.0, min(1.0, float(local[i][1])))) for i in f])
        if float(lon.max() - lon.min()) > math.pi:
            lon = np.where(lon < 0, lon + 2 * math.pi, lon)
        face_uvs.append(
            [(float(a * r_h), float(b * radii[1])) for a, b in zip(lon, lat, strict=True)]
        )
    return Piece(
        part.id,
        part.node,
        part.material,
        part.smooth,
        verts,
        np.tile(center, (len(verts), 1)),
        faces,
        [w] * len(verts),
        face_uvs=face_uvs,
    )


def build_box(part: BoxPart, joints: dict[str, Joint]) -> Piece:
    sx, sy, sz = (s / 2 for s in part.size)
    tx, tz = part.taper
    rot = euler_matrix(part.rot)
    center = _v(part.center)
    bottom = [(-sx, -sy, -sz), (sx, -sy, -sz), (sx, -sy, sz), (-sx, -sy, sz)]
    local: list[tuple[float, float, float]] = list(bottom)
    faces: list[tuple[int, ...]] = [(0, 1, 2, 3)]
    if tx == 0 and tz == 0:
        local.append((0.0, sy, 0.0))
        faces += [(1, 0, 4), (2, 1, 4), (3, 2, 4), (0, 3, 4)]
    else:
        local += [
            (-sx * tx, sy, -sz * tz),
            (sx * tx, sy, -sz * tz),
            (sx * tx, sy, sz * tz),
            (-sx * tx, sy, sz * tz),
        ]
        faces += [(7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    verts = np.array([center + rot @ _v(p) for p in local])
    w = _bone_weights(part, joints)
    return Piece(
        part.id,
        part.node,
        part.material,
        part.smooth,
        verts,
        np.tile(center, (len(verts), 1)),
        faces,
        [w] * len(verts),
    )


def build_piece(part: Part, joints: dict[str, Joint]) -> Piece:
    if isinstance(part, LoftPart):
        return build_loft(part, joints)
    if isinstance(part, EllipsoidPart):
        return build_ellipsoid(part, joints)
    return build_box(part, joints)


def mirror_piece(piece: Piece) -> Piece:
    flip = _v((-1, 1, 1))
    return Piece(
        mirror_name(piece.part_id),
        mirror_name(piece.node),
        piece.material,
        piece.smooth,
        piece.verts * flip,
        piece.anchors * flip,
        [tuple(reversed(f)) for f in piece.faces],
        [{mirror_name(k): v for k, v in w.items()} for w in piece.weights],
    )


def apply_jitter(piece: Piece, amount: float, seed: int, model_id: str) -> None:
    if amount <= 0:
        return
    rng = make_rng(seed, "asset_jitter", model_id, piece.part_id)
    k = 1.0 + rng.uniform(-amount, amount, size=(len(piece.verts), 1))
    piece.verts = piece.anchors + (piece.verts - piece.anchors) * k


# --------------------------------------------------------------------------- age ops


def _matches(part_id: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(part_id, p) for p in patterns)


def _smoothstep(x: FloatArray) -> FloatArray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def apply_op(op: AgeOp, verts: FloatArray, anchors: FloatArray) -> FloatArray:
    if isinstance(op, ScaleOp):
        pivot = _v(op.pivot)
        return pivot + (verts - pivot) * _v(op.factor)
    if isinstance(op, RadialOp):
        return anchors + (verts - anchors) * op.factor
    if isinstance(op, BendOp):
        pivot = _v(op.pivot)
        span = max(op.y_full - op.y_start, 1e-6)
        k = _smoothstep((verts[:, 1] - op.y_start) / span)
        ang = np.radians(op.angle) * k
        rel = verts - pivot
        c, s = np.cos(ang), np.sin(ang)
        y = rel[:, 1] * c - rel[:, 2] * s
        z = rel[:, 1] * s + rel[:, 2] * c
        out = verts.copy()
        out[:, 1] = pivot[1] + y
        out[:, 2] = pivot[2] + z
        return out
    assert isinstance(op, InflateOp)
    center = _v(op.center)
    rel = verts - center
    dist = np.linalg.norm(rel, axis=1, keepdims=True)
    fall = _smoothstep(1.0 - dist / op.radius)
    direction = rel / np.maximum(dist, 1e-9)
    return verts + direction * fall * op.amount * _v(op.axis_weights)


def _age_positions(ops: list[AgeOp], piece: Piece, stage: str) -> FloatArray:
    verts = piece.morph_base.get(stage, piece.verts).copy()
    anchors = verts.copy() if stage in piece.morph_base else piece.anchors.copy()
    for op in ops:
        if _matches(piece.part_id, op.parts):
            new = apply_op(op, verts, anchors)
            if not isinstance(op, RadialOp):
                anchors = apply_op(op, anchors, anchors)
            verts = new
    return verts


# --------------------------------------------------------------------------- assembly


def _base_pieces(
    model: ModelDef, rig: Rig, base: BaseData | None
) -> tuple[dict[str, tuple[FloatArray, FloatArray]] | None, list[Piece]]:
    if model.base is None:
        return None, []
    if base is None:
        raise ValueError(f"{model.id}: base mesh {model.base.id!r} was not loaded")
    base_joints, raw = build_base_pieces(model.base, base, rig)
    pieces = [
        Piece(
            p.part_id,
            p.node,
            p.face_material[0],
            True,
            p.verts["young"],
            p.verts["young"].copy(),
            p.faces,
            p.weights,
            face_material=p.face_material,
            morph_base={"age_mature": p.verts["mature"], "age_old": p.verts["old"]},
            face_uvs=p.face_uvs,
            uv_space=p.uv_space,
        )
        for p in raw
    ]
    return base_joints, pieces


def build_geometry(model: ModelDef, rig: Rig, base: BaseData | None = None) -> BuiltGeometry:
    if model.body_plan != rig.body_plan:
        raise ValueError(
            f"{model.id}: body plan {model.body_plan} does not match rig {rig.body_plan}"
        )
    base_joints, base_pieces = _base_pieces(model, rig, base)
    joints = resolve_joints(rig, model, base_joints)
    by_name = {j.name: j for j in joints}

    pieces: list[tuple[Piece, float]] = [(p, 0.0) for p in base_pieces]
    for part in model.parts:
        piece = build_piece(part, by_name)
        pieces.append((piece, part.jitter))
        if part.mirror:
            mirrored = mirror_piece(piece)
            for w in mirrored.weights:
                for bone in w:
                    if bone not in by_name:
                        raise ValueError(f"part {part.id!r}: mirrored bone {bone!r} not in rig")
            pieces.append((mirrored, part.jitter))
    for piece, amount in pieces:
        apply_jitter(piece, amount, model.seed, model.id)

    ids = [p.part_id for p, _ in pieces]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{model.id}: duplicate part ids after mirroring")

    clashes = sorted({p.node for p, _ in pieces} & set(by_name))
    if clashes:
        raise ValueError(f"{model.id}: node names must differ from bone names: {clashes}")

    node_order: list[str] = []
    grouped: dict[str, list[Piece]] = {}
    for piece, _ in pieces:
        if piece.node not in grouped:
            node_order.append(piece.node)
            grouped[piece.node] = []
        grouped[piece.node].append(piece)

    nodes: list[NodeMesh] = []
    for name in node_order:
        group = grouped[name]
        verts: list[FloatArray] = []
        faces: list[tuple[int, ...]] = []
        mats: list[str] = []
        smooth: list[bool] = []
        weights: list[Weights] = []
        morphs: dict[str, list[FloatArray]] = {m: [] for m in AGE_MORPHS}
        uvs: list[list[tuple[float, float]]] = []
        offset = 0
        for piece in group:
            verts.append(piece.verts)
            faces += [tuple(i + offset for i in f) for f in piece.faces]
            piece_mats = piece.face_material or [piece.material] * len(piece.faces)
            mats += piece_mats
            for fi, f in enumerate(piece.faces):
                if piece.face_uvs is None:
                    uvs.append([(0.0, 0.0)] * len(f))
                    continue
                corner = piece.face_uvs[fi]
                if piece.uv_space == "metric":
                    tile = model.materials[piece_mats[fi]].tile
                    corner = [(u / tile, v / tile) for u, v in corner]
                uvs.append(corner)
            smooth += [piece.smooth] * len(piece.faces)
            weights += piece.weights
            if model.age is not None:
                morphs["age_mature"].append(_age_positions(model.age.mature, piece, "age_mature"))
                morphs["age_old"].append(_age_positions(model.age.old, piece, "age_old"))
            offset += len(piece.verts)
        node = NodeMesh(name, np.vstack(verts), faces, mats, smooth, weights, face_uvs=uvs)
        if model.age is not None:
            node.morphs = {m: np.vstack(v) for m, v in morphs.items()}
        nodes.append(node)
    return BuiltGeometry(joints, nodes)


ITEM_BONE = "item"


def build_item_geometry(item: ItemDef) -> list[NodeMesh]:
    """Static meshes of an equippable item. Parts reference the virtual bone ``item``:
    origin at the grip, running along +Z, so loft ``t`` is meters along the item."""
    joints = {ITEM_BONE: Joint(ITEM_BONE, None, _v((0.0, 0.0, 0.0)), _v((0.0, 0.0, 1.0)))}
    grouped: dict[str, list[Piece]] = {}
    order: list[str] = []
    for part in item.parts:
        piece = build_piece(part, joints)
        if piece.node not in grouped:
            grouped[piece.node] = []
            order.append(piece.node)
        grouped[piece.node].append(piece)
    nodes: list[NodeMesh] = []
    for name in order:
        verts: list[FloatArray] = []
        faces: list[tuple[int, ...]] = []
        mats: list[str] = []
        smooth: list[bool] = []
        weights: list[Weights] = []
        uvs: list[list[tuple[float, float]]] = []
        offset = 0
        for piece in grouped[name]:
            verts.append(piece.verts)
            faces += [tuple(i + offset for i in f) for f in piece.faces]
            mats += [piece.material] * len(piece.faces)
            smooth += [piece.smooth] * len(piece.faces)
            weights += piece.weights
            tile = item.materials[piece.material].tile
            for fi, f in enumerate(piece.faces):
                corner = piece.face_uvs[fi] if piece.face_uvs is not None else [(0.0, 0.0)] * len(f)
                uvs.append([(u / tile, v / tile) for u, v in corner])
            offset += len(piece.verts)
        nodes.append(NodeMesh(name, np.vstack(verts), faces, mats, smooth, weights, face_uvs=uvs))
    return nodes
