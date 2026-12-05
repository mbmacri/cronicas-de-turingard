"""Turn an extracted realistic base mesh (assets/bases/<id>.npz) into generator pieces.

Pure NumPy, deterministic. Steps:

1. Map the MPFB ``game_engine`` skin weights onto the standard humanoid rig.
2. Derive the standard rig's joints from the MPFB skeleton.
3. Pose everything into the standard T-pose (MPFB rests in an A-pose), so the shared
   humanoid animations work unchanged.
4. Paint body faces with clothing materials by region, push clothes outward, and split
   faces into nodes (forearm, hand, lower leg) so amputations can hide them.
"""

from __future__ import annotations

import fnmatch
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from turingard.tools.assets.schema import AGE_STAGES, BaseRef, Garment, Rig, Zone

FloatArray = NDArray[np.float64]
Faces = list[tuple[int, ...]]

# MPFB game_engine bone -> standard humanoid bone(s) with weight share.
_SIDES = ("l", "r")


def map_bone(name: str) -> list[tuple[str, float]]:
    direct = {
        "Root": "root",
        "pelvis": "hips",
        "spine_01": "spine",
        "spine_03": "chest",
        "neck_01": "neck",
        "head": "head",
    }
    if name in direct:
        return [(direct[name], 1.0)]
    if name == "spine_02":
        return [("spine", 0.5), ("chest", 0.5)]
    for side in _SIDES:
        limb = {
            f"clavicle_{side}": f"shoulder_{side}",
            f"upperarm_{side}": f"upperarm_{side}",
            f"lowerarm_{side}": f"forearm_{side}",
            f"hand_{side}": f"hand_{side}",
            f"thigh_{side}": f"thigh_{side}",
            f"calf_{side}": f"shin_{side}",
            f"foot_{side}": f"foot_{side}",
            f"ball_{side}": f"foot_{side}",
        }
        if name in limb:
            return [(limb[name], 1.0)]
        fingers = ("thumb", "index", "middle", "ring", "pinky")
        if name.endswith(f"_{side}") and name.split("_")[0] in fingers:
            return [(f"hand_{side}", 1.0)]
    if "twist" in name:
        base = name.replace("_twist_01", "").replace("_twist", "")
        return map_bone(base)
    raise ValueError(f"no humanoid mapping for MPFB bone {name!r}")


def to_gltf(v: NDArray[Any]) -> FloatArray:
    """Blender axes (Z up, -Y front) -> glTF axes (Y up, +Z front)."""
    a = np.asarray(v, dtype=np.float64)
    return np.stack([a[..., 0], a[..., 2], -a[..., 1]], axis=-1)


@dataclass(frozen=True)
class BaseObject:
    faces: Faces
    verts: dict[str, FloatArray]
    weights: FloatArray
    bones: list[str]
    face_uvs: list[list[tuple[float, float]]] | None = None
    """Per-face corner UVs in texture space (MakeHuman layouts), if extracted."""


@dataclass(frozen=True)
class BaseData:
    objects: dict[str, BaseObject]
    rig: dict[str, tuple[str, FloatArray, FloatArray]]
    """MPFB bone -> (parent, head, tail) in glTF axes."""


def load_base(path: Path) -> BaseData:
    with np.load(path) as npz:
        d = {k: npz[k] for k in npz.files}
    keys = sorted({k.split("/")[0] for k in d} - {"rig"})
    objects: dict[str, BaseObject] = {}
    for key in keys:
        flat, counts = d[f"{key}/face_verts"], d[f"{key}/face_counts"]
        faces: Faces = []
        uvs: list[list[tuple[float, float]]] | None = [] if f"{key}/loop_uvs" in d else None
        loop_uvs = d.get(f"{key}/loop_uvs")
        k = 0
        for n in counts:
            faces.append(tuple(int(i) for i in flat[k : k + int(n)]))
            if uvs is not None and loop_uvs is not None:
                uvs.append([(float(u), float(v)) for u, v in loop_uvs[k : k + int(n)]])
            k += int(n)
        objects[key] = BaseObject(
            faces,
            {s: to_gltf(d[f"{key}/verts_{s}"]) for s in AGE_STAGES},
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
    return BaseData(objects, rig)


# --------------------------------------------------------------------------- joints and T-pose


def apose_joints(base: BaseData, rig: Rig) -> dict[str, tuple[FloatArray, FloatArray]]:
    """Standard humanoid joints (head, tail) derived from the MPFB skeleton, in its A-pose."""
    h = {n: v[1] for n, v in base.rig.items()}
    t = {n: v[2] for n, v in base.rig.items()}
    joints: dict[str, tuple[FloatArray, FloatArray]] = {
        "hips": (h["pelvis"], h["spine_01"]),
        "spine": (h["spine_01"], h["spine_03"]),
        "chest": (h["spine_03"], h["neck_01"]),
        "neck": (h["neck_01"], h["head"]),
        "head": (h["head"], t["head"]),
    }
    for s in _SIDES:
        joints[f"shoulder_{s}"] = (h[f"clavicle_{s}"], h[f"upperarm_{s}"])
        joints[f"upperarm_{s}"] = (h[f"upperarm_{s}"], h[f"lowerarm_{s}"])
        joints[f"forearm_{s}"] = (h[f"lowerarm_{s}"], h[f"hand_{s}"])
        joints[f"hand_{s}"] = (h[f"hand_{s}"], t[f"middle_01_{s}"])
        joints[f"thigh_{s}"] = (h[f"thigh_{s}"], h[f"calf_{s}"])
        joints[f"shin_{s}"] = (h[f"calf_{s}"], h[f"foot_{s}"])
        joints[f"foot_{s}"] = (h[f"foot_{s}"], t[f"ball_{s}"])
    for bone in rig.bones:
        joints.setdefault(bone.name, (np.asarray(bone.head, float), np.asarray(bone.tail, float)))
    return joints


def _min_rotation(a: FloatArray, b: FloatArray) -> FloatArray:
    """Smallest rotation matrix taking direction ``a`` onto direction ``b``."""
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(a @ b)
    if c > 1 - 1e-12:
        return np.eye(3)
    if c < -1 + 1e-12:
        axis = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0])
        axis /= np.linalg.norm(axis)
        return 2 * np.outer(axis, axis) - np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


@dataclass(frozen=True)
class BoneXform:
    rotation: FloatArray
    rest_head: FloatArray
    posed_head: FloatArray


def tpose(
    joints: dict[str, tuple[FloatArray, FloatArray]],
) -> tuple[dict[str, tuple[FloatArray, FloatArray]], dict[str, BoneXform]]:
    """Straighten both arms along the X axis (T-pose). Returns posed joints and per-bone
    world transforms for linear blend skinning."""
    posed = dict(joints)
    xforms = {b: BoneXform(np.eye(3), h, h) for b, (h, _) in joints.items()}
    for s, sign in (("l", 1.0), ("r", -1.0)):
        target = np.array([sign, 0.0, 0.0])
        rot = np.eye(3)
        start = joints[f"upperarm_{s}"][0]
        cursor = start
        for bone in (f"upperarm_{s}", f"forearm_{s}", f"hand_{s}"):
            head, tail = joints[bone]
            direction = rot @ (tail - head)
            rot = _min_rotation(direction, target) @ rot
            new_tail = cursor + rot @ (tail - head)
            posed[bone] = (cursor, new_tail)
            xforms[bone] = BoneXform(rot, head, cursor)
            cursor = new_tail
    return posed, xforms


def skin(
    verts: FloatArray, weights: FloatArray, bones: list[str], xforms: dict[str, BoneXform]
) -> FloatArray:
    out = np.zeros_like(verts)
    for j, bone in enumerate(bones):
        x = xforms[bone]
        moved = (verts - x.rest_head) @ x.rotation.T + x.posed_head
        out += weights[:, j : j + 1] * moved
    return out


def _axis_rotation(axis: FloatArray, degrees: float) -> FloatArray:
    a = axis / np.linalg.norm(axis)
    x, y, z = a
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    cc = 1 - c
    return np.array(
        [
            [c + x * x * cc, x * y * cc - z * s, x * z * cc + y * s],
            [y * x * cc + z * s, c + y * y * cc, y * z * cc - x * s],
            [z * x * cc - y * s, z * y * cc + x * s, c + z * z * cc],
        ]
    )


def finger_xforms(base: BaseData, degrees: float) -> dict[str, BoneXform]:
    """Per-MPFB-bone transforms that curl the four fingers of each hand toward the palm
    (each joint bends ``degrees`` about the knuckle line)."""
    h = {n: v[1] for n, v in base.rig.items()}
    t = {n: v[2] for n, v in base.rig.items()}
    xforms: dict[str, BoneXform] = {}
    if degrees <= 0:
        return xforms
    for s in _SIDES:
        axis = h[f"index_01_{s}"] - h[f"pinky_01_{s}"]
        target = h[f"thumb_02_{s}"]
        tip = t[f"middle_03_{s}"]
        # Pick the bending direction that brings the fingertips toward the thumb.
        sign = 1.0
        knuckle = h[f"middle_01_{s}"]
        if np.linalg.norm(
            _axis_rotation(axis, -20) @ (tip - knuckle) + knuckle - target
        ) < np.linalg.norm(_axis_rotation(axis, 20) @ (tip - knuckle) + knuckle - target):
            sign = -1.0
        for finger in ("index", "middle", "ring", "pinky"):
            rot = np.eye(3)
            cursor = h[f"{finger}_01_{s}"]
            for joint in ("01", "02", "03"):
                name = f"{finger}_{joint}_{s}"
                rot = _axis_rotation(axis, sign * degrees) @ rot
                xforms[name] = BoneXform(rot, h[name], cursor)
                cursor = cursor + rot @ (t[name] - h[name])
    return xforms


def humanoid_weights(
    obj: BaseObject, rig: Rig, max_influences: int = 4
) -> tuple[FloatArray, list[str]]:
    """Mapped, pruned (top ``max_influences``) and normalized weights over the rig bones."""
    names = rig.bone_names()
    index = {n: i for i, n in enumerate(names)}
    w = np.zeros((obj.weights.shape[0], len(names)))
    for j, mpfb_bone in enumerate(obj.bones):
        for bone, share in map_bone(mpfb_bone):
            w[:, index[bone]] += share * obj.weights[:, j]
    if max_influences < len(names):
        # Keep exactly the strongest ``max_influences`` bones per vertex (stable on ties).
        order = np.argsort(-w, axis=1, kind="stable")[:, max_influences:]
        np.put_along_axis(w, order, 0.0, axis=1)
    total = w.sum(axis=1, keepdims=True)
    if np.any(total <= 0):
        raise ValueError("base mesh vertex without skin weights")
    return w / total, names


# --------------------------------------------------------------------------- pieces


UV = tuple[float, float]


@dataclass
class BasePiece:
    part_id: str
    node: str
    verts: dict[str, FloatArray]
    """stage -> positions (T-posed, clothes offsets applied)."""
    faces: Faces
    face_material: list[str]
    weights: list[dict[str, float]]
    face_uvs: list[list[UV]] | None = None
    uv_space: str = "texture"
    """"texture": UVs are final (MakeHuman layouts); "metric": meters, scaled per material."""


def _vertex_normals(verts: FloatArray, faces: Faces) -> FloatArray:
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


def _weight_dicts(
    w: FloatArray, names: list[str], rows: NDArray[np.int64]
) -> list[dict[str, float]]:
    out: list[dict[str, float]] = []
    for r in rows:
        nz = np.nonzero(w[r])[0]
        out.append({names[int(i)]: float(w[r, i]) for i in nz})
    return out


@dataclass
class _Mesh:
    """Working mesh: all stages share faces, weights and UVs."""

    verts: dict[str, FloatArray]
    faces: Faces
    mats: list[str]
    uvs: list[list[UV]] | None
    w: FloatArray


def _subset(
    part_id: str, node: str, mesh: _Mesh, keep: list[int], names: list[str], uv_space: str
) -> BasePiece:
    used = sorted({i for fi in keep for i in mesh.faces[fi]})
    remap = {old: new for new, old in enumerate(used)}
    rows = np.array(used, dtype=np.int64)
    return BasePiece(
        part_id,
        node,
        {s: v[rows] for s, v in mesh.verts.items()},
        [tuple(remap[i] for i in mesh.faces[fi]) for fi in keep],
        [mesh.mats[fi] for fi in keep],
        _weight_dicts(mesh.w, names, rows),
        [mesh.uvs[fi] for fi in keep] if mesh.uvs is not None else None,
        uv_space,
    )


def _face_bone_t(
    mesh: _Mesh, names: list[str], joints: dict[str, tuple[FloatArray, FloatArray]]
) -> tuple[list[str], list[float]]:
    dominant: list[str] = []
    ts: list[float] = []
    for f in mesh.faces:
        bone = names[int(np.argmax(mesh.w[list(f)].sum(axis=0)))]
        head, tail = joints[bone]
        axis = tail - head
        center = mesh.verts["young"][list(f)].mean(axis=0)
        ts.append(float((center - head) @ axis / max(float(axis @ axis), 1e-12)))
        dominant.append(bone)
    return dominant, ts


def _in_zones(bone: str, t: float, zones: list[Zone]) -> bool:
    return any(
        any(fnmatch.fnmatchcase(bone, g) for g in z.bones) and z.t[0] <= t < z.t[1] for z in zones
    )


def _uv_axis(
    bone: str, joints: dict[str, tuple[FloatArray, FloatArray]]
) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    """Cylinder for metric UVs: (origin, axis, angle reference a, angle reference b)."""
    up, front = np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])
    side = bone[-1] if bone[-2:] in ("_l", "_r") else ""
    if bone.startswith(("upperarm", "forearm", "hand")):
        o = joints[f"upperarm_{side}"][0]
        axis = joints[f"hand_{side}"][1] - o
        return o, axis / np.linalg.norm(axis), front, up  # seam under the arm
    if bone.startswith(("thigh", "shin", "foot")):
        o = joints[f"thigh_{side}"][0]
        axis = joints[f"shin_{side}"][1] - o
        return o, axis / np.linalg.norm(axis), np.array([1.0, 0.0, 0.0]), front
    o = joints["hips"][0]
    return o, up, np.array([1.0, 0.0, 0.0]), front  # torso: seam at the back


def _metric_uvs(
    verts: FloatArray,
    faces: Faces,
    bones: list[str],
    joints: dict[str, tuple[FloatArray, FloatArray]],
) -> list[list[UV]]:
    """Cylindrical UVs in meters around each body part (arm, leg, torso)."""
    out: list[list[UV]] = []
    radius_cache: dict[str, float] = {}
    for f, bone in zip(faces, bones, strict=True):
        o, axis, ra, rb = _uv_axis(bone, joints)
        key = f"{o.tobytes().hex()}"
        p = verts[list(f)] - o
        along = p @ axis
        radial = p - np.outer(along, axis)
        ang = np.arctan2(radial @ ra, radial @ rb)
        if float(ang.max() - ang.min()) > math.pi:
            ang = np.where(ang < 0, ang + 2 * math.pi, ang)
        if key not in radius_cache:
            radius_cache[key] = max(float(np.linalg.norm(radial, axis=1).mean()), 0.03)
        r = radius_cache[key]
        out.append([(float(a * r), float(v)) for a, v in zip(ang, along, strict=True)])
    return out


def _relax(verts: FloatArray, faces: Faces, passes: int) -> FloatArray:
    """Laplacian smoothing restricted to the vertices of ``faces`` (boundary kept)."""
    neighbors: dict[int, set[int]] = {}
    edge_count: dict[tuple[int, int], int] = {}
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            neighbors.setdefault(a, set()).add(b)
            neighbors.setdefault(b, set()).add(a)
            key = (min(a, b), max(a, b))
            edge_count[key] = edge_count.get(key, 0) + 1
    boundary = {i for (a, b), c in edge_count.items() if c == 1 for i in (a, b)}
    movable = sorted(set(neighbors) - boundary)
    out = verts.copy()
    for _ in range(passes):
        nxt = out.copy()
        for i in movable:
            nb = list(neighbors[i])
            nxt[i] = 0.5 * out[i] + 0.5 * out[nb].mean(axis=0)
        out = nxt
    return out


def _garment(
    g: Garment,
    body: _Mesh,
    select: list[int],
    normals: FloatArray,
    names: list[str],
    joints: dict[str, tuple[FloatArray, FloatArray]],
    dominant: list[str],
    split: dict[str, str],
) -> list[BasePiece]:
    """Shell over the selected body faces, with a rim closing the open edges."""
    faces = [body.faces[fi] for fi in select]
    bones = [dominant[fi] for fi in select]
    n_body = len(body.verts["young"])
    shell = {s: v + normals * g.offset for s, v in body.verts.items()}
    if g.relax:
        shell = {s: _relax(v, faces, g.relax) for s, v in shell.items()}
    inner = {s: v + normals * min(0.003, g.offset / 2) for s, v in body.verts.items()}
    verts = {s: np.vstack([shell[s], inner[s]]) for s in body.verts}
    w = np.vstack([body.w, body.w])
    uvs = _metric_uvs(verts["young"], faces, bones, joints)
    # Boundary edges appear once among the selected faces (as directed edges a->b).
    edges: dict[tuple[int, int], int] = {}
    for fi, f in enumerate(faces):
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            edges[(a, b)] = fi
    rim_faces: Faces = []
    rim_bones: list[str] = []
    rim_uvs: list[list[UV]] = []
    for (a, b), fi in edges.items():
        if (b, a) in edges:
            continue
        rim_faces.append((b, a, a + n_body, b + n_body))
        rim_bones.append(bones[fi])
        ua = next(uv for k, uv in zip(faces[fi], uvs[fi], strict=True) if k == a)
        ub = next(uv for k, uv in zip(faces[fi], uvs[fi], strict=True) if k == b)
        rim_uvs.append([ub, ua, (ua[0], ua[1] - g.offset), (ub[0], ub[1] - g.offset)])
    all_faces = faces + rim_faces
    all_bones = bones + rim_bones
    mesh = _Mesh(verts, all_faces, [g.material] * len(all_faces), uvs + rim_uvs, w)
    nodes: dict[str, list[int]] = {}
    for fi, bone in enumerate(all_bones):
        nodes.setdefault(split.get(bone, "body"), []).append(fi)
    return [
        _subset(f"garment_{g.id}_{node}", node, mesh, keep, names, "metric")
        for node, keep in sorted(nodes.items())
    ]


def build_base_pieces(
    ref: BaseRef, base: BaseData, rig: Rig
) -> tuple[dict[str, tuple[FloatArray, FloatArray]], list[BasePiece]]:
    joints, xforms = tpose(apose_joints(base, rig))
    pieces: list[BasePiece] = []
    for key, obj in base.objects.items():
        if key != "body" and key not in ref.assets:
            continue
        w, names = humanoid_weights(obj, rig)
        stage_verts = obj.verts
        curl = finger_xforms(base, ref.finger_curl)
        if curl:
            raw_w = obj.weights / np.maximum(obj.weights.sum(axis=1, keepdims=True), 1e-12)
            ident = {b: BoneXform(np.eye(3), base.rig[b][1], base.rig[b][1]) for b in obj.bones}
            stage_verts = {
                s: skin(v, raw_w, obj.bones, {**ident, **curl}) for s, v in obj.verts.items()
            }
        verts = {s: skin(v, w, names, xforms) for s, v in stage_verts.items()}
        mesh = _Mesh(verts, obj.faces, [], obj.face_uvs, w)
        n_faces = len(obj.faces)
        if key == "body":
            dominant, ts = _face_bone_t(mesh, names, joints)
            mats: list[str] = []
            for fi in range(n_faces):
                material = ref.default_material
                for region in ref.regions:
                    if _in_zones(dominant[fi], ts[fi], [Zone(bones=region.bones, t=region.t)]):
                        material = region.material
                        break
                mats.append(material)
            mesh.mats = mats
            normals = _vertex_normals(verts["young"], obj.faces)
            covered: set[int] = set()
            for g in ref.garments:
                select = [fi for fi in range(n_faces) if _in_zones(dominant[fi], ts[fi], g.zones)]
                if not select:
                    raise ValueError(f"garment {g.id!r} covers no body faces")
                pieces += _garment(g, mesh, select, normals, names, joints, dominant, ref.split)
                if g.covers_body:
                    covered.update(select)
                covered.update(
                    fi for fi in range(n_faces) if _in_zones(dominant[fi], ts[fi], g.hide)
                )
            offset = np.zeros(len(verts["young"]))
            for fi, f in enumerate(obj.faces):
                o = ref.offsets.get(mats[fi], 0.0)
                for i in f:
                    offset[i] = max(offset[i], o)
            mesh.verts = {s: v + normals * offset[:, None] for s, v in verts.items()}
            nodes: dict[str, list[int]] = {}
            for fi in range(n_faces):
                if fi not in covered:
                    nodes.setdefault(ref.split.get(dominant[fi], "body"), []).append(fi)
            for node, keep in sorted(nodes.items()):
                pieces.append(_subset(f"base_body_{node}", node, mesh, keep, names, "texture"))
        elif key == "eyes":
            mesh.mats = [ref.assets["eyes"]] * n_faces
            centers = np.array([verts["young"][list(f)].mean(axis=0) for f in obj.faces])
            for side, sign in (("l", 1.0), ("r", -1.0)):
                keep = [fi for fi in range(n_faces) if centers[fi, 0] * sign > 0]
                if ref.eye_iris is not None:
                    eye_center = verts["young"][
                        sorted({i for fi in keep for i in obj.faces[fi]})
                    ].mean(axis=0)
                    for fi in keep:
                        d: FloatArray = centers[fi] - eye_center
                        if float(d[2]) / max(float(np.linalg.norm(d)), 1e-12) > math.cos(
                            math.radians(38)
                        ):
                            mesh.mats[fi] = ref.eye_iris
                pieces.append(
                    _subset(f"base_eye_{side}", f"eye_{side}", mesh, keep, names, "texture")
                )
        else:
            mesh.mats = [ref.assets[key]] * n_faces
            node = ref.asset_nodes.get(key, "body")
            pieces.append(
                _subset(f"base_{key}", node, mesh, list(range(n_faces)), names, "texture")
            )
    return joints, pieces
