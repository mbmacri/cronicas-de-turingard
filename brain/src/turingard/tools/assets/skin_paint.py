"""Bake paint (e.g. a growing beard) into a base material's age textures.

The zone is a 3D ellipsoid on the T-posed body; its soft mask is rasterized into the
material's UV space and mixed into each age stage's texture with that stage's color and
amount. Because clients already blend the age textures, the beard grows with age.
Deterministic (seeded grain). Needs Pillow for image I/O.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from turingard.core.rng import make_rng
from turingard.tools.assets.geometry import NodeMesh
from turingard.tools.assets.schema import Ellipsoid, SkinPaint

FloatArray = NDArray[np.float64]


def _zone_weight(p: FloatArray, zone: Ellipsoid, feather: float) -> FloatArray:
    d = np.linalg.norm((p - np.asarray(zone.center)) / np.asarray(zone.radii), axis=-1)
    x = np.clip((1.0 - d) / feather, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def vertex_weights(verts: FloatArray, paint: SkinPaint) -> FloatArray:
    w = _zone_weight(verts, paint.zone, paint.feather)
    for ex in paint.exclude:
        w *= 1.0 - _zone_weight(verts, ex, paint.feather)
    return w


def rasterize_mask(nodes: list[NodeMesh], paint: SkinPaint, size: int) -> FloatArray:
    """Soft mask (size x size, image rows top-down) of the zone in the material's UVs."""
    mask = np.zeros((size, size))
    for node in nodes:
        if node.face_uvs is None:
            continue
        w = vertex_weights(node.verts, paint)
        for f, mat, uvs in zip(node.faces, node.face_material, node.face_uvs, strict=True):
            if mat != paint.material or not any(w[i] > 0 for i in f):
                continue
            pts = np.array([(u * size, (1.0 - v) * size) for u, v in uvs])
            vals = np.array([w[i] for i in f])
            for k in range(1, len(f) - 1):  # fan triangulation
                _fill_triangle(mask, pts[[0, k, k + 1]], vals[[0, k, k + 1]])
    return mask


def _fill_triangle(mask: FloatArray, pts: FloatArray, vals: FloatArray) -> None:
    size = mask.shape[0]
    lo = np.floor(pts.min(axis=0))
    hi = np.ceil(pts.max(axis=0))
    x0, y0 = max(int(lo[0]), 0), max(int(lo[1]), 0)
    x1, y1 = min(int(hi[0]), size - 1), min(int(hi[1]), size - 1)
    if x1 < x0 or y1 < y0:
        return
    grid_x = np.arange(x0, x1 + 1, dtype=np.float64) + 0.5
    grid_y = np.arange(y0, y1 + 1, dtype=np.float64) + 0.5
    xs: FloatArray = np.broadcast_to(grid_x[None, :], (len(grid_y), len(grid_x)))
    ys: FloatArray = np.broadcast_to(grid_y[:, None], (len(grid_y), len(grid_x)))
    ax, ay = float(pts[0, 0]), float(pts[0, 1])
    bx, by = float(pts[1, 0]), float(pts[1, 1])
    cx, cy = float(pts[2, 0]), float(pts[2, 1])
    det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(det) < 1e-12:
        return
    l1: FloatArray = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / det
    l2: FloatArray = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / det
    l3: FloatArray = 1 - l1 - l2
    inside: NDArray[np.bool_] = (l1 >= -0.02) & (l2 >= -0.02) & (l3 >= -0.02)
    value: FloatArray = l1 * vals[0] + l2 * vals[1] + l3 * vals[2]
    region = mask[y0 : y1 + 1, x0 : x1 + 1]
    region[inside] = np.maximum(region[inside], value[inside])


def _hex_rgb(color: str) -> FloatArray:
    return np.array([int(color[i : i + 2], 16) / 255.0 for i in (1, 3, 5)])


def bake(
    paint: SkinPaint, mask: FloatArray, sources: dict[str, Path], out_dir: Path
) -> dict[str, Path]:
    """Mix the painted color into each stage texture; returns stage -> written JPEG."""
    pil: Any = importlib.import_module("PIL.Image")
    filt: Any = importlib.import_module("PIL.ImageFilter")
    out: dict[str, Path] = {}
    for stage, source in sorted(sources.items()):
        img = pil.open(source).convert("RGB")
        size = img.size[0]
        m = mask
        if m.shape[0] != size:
            m = (
                np.asarray(
                    pil.fromarray((mask * 255).astype(np.uint8)).resize((size, size)),
                    dtype=np.float64,
                )
                / 255
            )
        # Grow the mask a little across UV seams and soften it.
        blurred = pil.fromarray(np.clip(m * 255, 0, 255).astype(np.uint8)).filter(filt.MaxFilter(5))
        blurred = blurred.filter(filt.GaussianBlur(size / 512))
        m = np.asarray(blurred, dtype=np.float64) / 255
        rng = make_rng(paint.seed, "skin_paint", paint.id)
        coarse = rng.random((size // 2, size // 2))
        noise = np.repeat(np.repeat(coarse, 2, axis=0), 2, axis=1)  # 2 px specks, like hairs
        spec = paint.stages[stage]
        alpha = spec.amount * m * (1.0 - paint.grain + paint.grain * noise)
        rgb = np.asarray(img, dtype=np.float64) / 255
        mixed = rgb * (1 - alpha[..., None]) + _hex_rgb(spec.color) * alpha[..., None]
        path = out_dir / f"{paint.id}_{stage}.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        pil.fromarray(np.clip(np.round(mixed * 255), 0, 255).astype(np.uint8)).save(
            path, quality=88, optimize=True
        )
        out[stage] = path
    return out
