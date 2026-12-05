"""Sample keyframed animations into per-frame bone rotations and offsets (pure NumPy)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from turingard.tools.assets.schema import Animation, AnimationSet, Key, Rig, Vec3

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class SampledAnimation:
    name: str
    fps: int
    loop: bool
    rotations: dict[str, FloatArray]
    """bone -> (frames, 4) quaternions (w, x, y, z) in model axes, relative to the parent."""
    offsets: dict[str, FloatArray]
    """bone -> (frames, 3) translation offsets from the rest position, in model axes."""

    @property
    def frames(self) -> int:
        return next(iter(self.rotations.values())).shape[0]


def quat_from_euler(deg: FloatArray) -> FloatArray:
    """(n, 3) Euler degrees (Z first, then Y, then X) -> (n, 4) quaternions q = qx qy qz."""
    r = np.radians(deg) / 2
    cx, sx = np.cos(r[:, 0]), np.sin(r[:, 0])
    cy, sy = np.cos(r[:, 1]), np.sin(r[:, 1])
    cz, sz = np.cos(r[:, 2]), np.sin(r[:, 2])
    # qx * qy
    w1, x1, y1, z1 = cx * cy, sx * cy, cx * sy, sx * sy
    # (qx qy) * qz
    w = w1 * cz - z1 * sz
    x = x1 * cz + y1 * sz
    y = y1 * cz - x1 * sz
    z = z1 * cz + w1 * sz
    return np.stack([w, x, y, z], axis=1)


def _catmull_rom(keys: list[Key], times: FloatArray, duration: float, loop: bool) -> FloatArray:
    """Interpolate [t, x, y, z] keys at ``times`` with a Catmull-Rom spline."""
    if not keys:
        return np.zeros((len(times), 3))
    kt = np.array([k[0] for k in keys])
    kv = np.array([k[1:] for k in keys], dtype=np.float64)
    if len(keys) == 1:
        return np.tile(kv[0], (len(times), 1))
    if loop:
        # Treat the track as periodic; a final key at t=duration duplicates the first.
        if math.isclose(kt[-1], duration) and math.isclose(kt[0], 0.0):
            kt, kv = kt[:-1], kv[:-1]
        if len(kt) == 1:
            return np.tile(kv[0], (len(times), 1))
        ext_t = np.concatenate([kt[-2:] - duration, kt, kt[:2] + duration])
        ext_v = np.concatenate([kv[-2:], kv, kv[:2]])
    else:
        ext_t = np.concatenate([[kt[0] - 1.0], kt, [kt[-1] + 1.0]])
        ext_v = np.concatenate([kv[:1], kv, kv[-1:]])
    out = np.empty((len(times), 3))
    for idx, t in enumerate(times):
        tt = float(t)
        if not loop:
            tt = min(max(tt, float(kt[0])), float(kt[-1]))
        seg = int(np.searchsorted(ext_t, tt, side="right")) - 1
        seg = min(max(seg, 1), len(ext_t) - 3)
        t1, t2 = ext_t[seg], ext_t[seg + 1]
        p0, p1, p2, p3 = ext_v[seg - 1], ext_v[seg], ext_v[seg + 1], ext_v[seg + 2]
        u = 0.0 if t2 == t1 else (tt - t1) / (t2 - t1)
        # Non-uniform tangents scaled by segment length keep timing intuitive.
        m1 = (p2 - p0) / max(ext_t[seg + 1] - ext_t[seg - 1], 1e-9) * (t2 - t1)
        m2 = (p3 - p1) / max(ext_t[seg + 2] - ext_t[seg], 1e-9) * (t2 - t1)
        u2, u3 = u * u, u * u * u
        out[idx] = (
            (2 * u3 - 3 * u2 + 1) * p1
            + (u3 - 2 * u2 + u) * m1
            + (-2 * u3 + 3 * u2) * p2
            + (u3 - u2) * m2
        )
    return out


def sample_animation(anim: Animation, anim_set: AnimationSet, rig: Rig) -> SampledAnimation:
    names = rig.bone_names()
    for bone in anim.tracks:
        if bone not in names:
            raise ValueError(f"animation {anim.id!r}: unknown bone {bone!r}")
    base: dict[str, Vec3] = anim_set.poses[anim.base] if anim.base else {}
    for bone in base:
        if bone not in names:
            raise ValueError(f"pose {anim.base!r}: unknown bone {bone!r}")
    frames = round(anim.duration * anim_set.fps) + 1
    times = np.arange(frames, dtype=np.float64) / anim_set.fps
    rotations: dict[str, FloatArray] = {}
    offsets: dict[str, FloatArray] = {}
    for bone in names:
        track = anim.tracks.get(bone)
        euler = _catmull_rom(track.rot if track else [], times, anim.duration, anim.loop)
        euler = euler + np.asarray(base.get(bone, (0.0, 0.0, 0.0)), dtype=np.float64)
        rotations[bone] = quat_from_euler(euler)
        offsets[bone] = _catmull_rom(track.pos if track else [], times, anim.duration, anim.loop)
    return SampledAnimation(anim.id, anim_set.fps, anim.loop, rotations, offsets)


def sample_all(anim_set: AnimationSet, rig: Rig) -> list[SampledAnimation]:
    if anim_set.body_plan != rig.body_plan:
        raise ValueError("animation set and rig body plans differ")
    return [sample_animation(a, anim_set, rig) for a in anim_set.animations]
