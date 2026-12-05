"""Fetch and prepare CC0 texture sets (catalog/textures.yaml) into the content store.

Sources: ambientCG materials (CC0) and MakeHuman assets (CC0). Preparation is
deterministic: resize, fold opacity into the base color alpha, optional grayscale (for
tintable hair) and procedural quilting (gambesons). Needs Pillow (``assets`` group).
"""

from __future__ import annotations

import importlib
import io
import math
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from turingard.core.rng import make_rng
from turingard.tools.assets.schema import Quilting, TextureCatalog, TextureSet
from turingard.tools.assets.store import AssetStore

FloatArray = NDArray[np.float64]
AMBIENTCG_URL = "https://ambientcg.com/get?file={asset}_{res}-JPG.zip"
DEFAULT_MAKEHUMAN_DATA = Path.home() / ".config/blender/5.3/extensions/.user/user_default/mpfb/data"


def texture_name(set_id: str, role: str, alpha: bool = False) -> str:
    """Logical store name of a prepared map."""
    ext = "png" if alpha else "jpg"
    return f"textures/{set_id}/{role}.{ext}"


def quilting_maps(size: int, q: Quilting) -> tuple[FloatArray, FloatArray]:
    """Return (normal_x, shade) for vertical quilted channels: puffy padding between
    stitch lines. ``normal_x`` is the tangent-space X slope; ``shade`` darkens seams."""
    x = (np.arange(size) + 0.5) / size * q.lines  # channels across U
    phase = x - np.floor(x)
    height = np.sin(np.pi * phase) ** 0.6  # 0 at the stitches, 1 at the puff
    slope = np.gradient(height) * size * q.depth / (q.lines * 10.0)
    shade = 1.0 - q.shade * (1.0 - height)
    return np.tile(slope, (size, 1)), np.tile(shade, (size, 1))


def strands_maps(size: int, seed: int) -> tuple[FloatArray, FloatArray]:
    """Seeded hair-strand pattern for beards: (luminance, height), tileable."""
    rng = make_rng(seed, "texture_strands")
    height = np.zeros((size, size))
    x = np.arange(size)
    for _ in range(size // 2):
        cx = rng.uniform(0, size)
        width = rng.uniform(0.6, 2.2)
        length = rng.uniform(0.25, 0.9) * size
        y0 = rng.uniform(0, size)
        amp = rng.uniform(0.4, 1.0)
        wave = rng.uniform(-3, 3)
        ys = (y0 + np.arange(int(length))) % size
        for k, y in enumerate(ys.astype(int)):
            c = cx + wave * math.sin(k / length * math.pi)
            dx = np.minimum(np.abs(x - c), size - np.abs(x - c))
            height[y] = np.maximum(height[y], amp * np.clip(1 - dx / width, 0, 1))
    lum = 0.55 + 0.45 * height
    return lum, height


def _pil() -> Any:
    return importlib.import_module("PIL.Image")


def _resample(image: Any, size: int) -> Any:
    pil = _pil()
    return image.resize((size, size), pil.Resampling.LANCZOS)


def _ambientcg_files(asset: str, size: int, cache: Path) -> dict[str, bytes]:
    res = "1K" if size <= 1024 else "2K"
    archive = cache / f"{asset}_{res}.zip"
    if not archive.exists():
        cache.mkdir(parents=True, exist_ok=True)
        url = AMBIENTCG_URL.format(asset=asset, res=res)
        request = urllib.request.Request(url, headers={"User-Agent": "turingard-asset-tool"})
        with urllib.request.urlopen(request, timeout=120) as response:
            archive.write_bytes(response.read())
    with zipfile.ZipFile(archive) as zf:
        return {n: zf.read(n) for n in zf.namelist() if n.lower().endswith((".jpg", ".png"))}


def _load(spec: TextureSet, role: str, cache: Path, mh_data: Path) -> Any:
    pil = _pil()
    name = spec.maps[role]  # type: ignore[index]
    if spec.source == "ambientcg":
        files = _ambientcg_files(str(spec.asset), spec.size, cache)
        match = [n for n in files if n.endswith(f"_{name}.jpg") or n.endswith(f"_{name}.png")]
        if not match:
            raise FileNotFoundError(f"{spec.asset}: no {name} map")
        return pil.open(io.BytesIO(files[match[0]]))
    return pil.open(mh_data / name)


def prepare_set(
    set_id: str, spec: TextureSet, out_dir: Path, cache: Path, mh_data: Path
) -> dict[str, Path]:
    """Write the prepared maps of one set into ``out_dir``; returns logical name -> file."""
    pil = _pil()
    written: dict[str, Path] = {}
    strand_height: FloatArray | None = None
    if spec.source == "procedural":
        lum, strand_height = strands_maps(spec.size, spec.seed)
        rgba = np.ones((spec.size, spec.size, 4))
        rgba[..., :3] = lum[..., None]
    else:
        color = _resample(_load(spec, "base_color", cache, mh_data).convert("RGBA"), spec.size)
        rgba = np.asarray(color, dtype=np.float64) / 255.0
    has_alpha = "opacity" in spec.maps or bool((rgba[..., 3] < 0.99).any())
    if "opacity" in spec.maps:
        opacity = _resample(_load(spec, "opacity", cache, mh_data).convert("L"), spec.size)
        rgba[..., 3] = np.asarray(opacity, dtype=np.float64) / 255.0
    if spec.grayscale:
        lum = rgba[..., :3] @ np.array([0.2126, 0.7152, 0.0722])
        lum = lum / max(
            float(np.percentile(lum[rgba[..., 3] > 0.5], 95)) if has_alpha else float(lum.max()),
            1e-6,
        )
        rgba[..., :3] = np.clip(lum, 0, 1)[..., None]
    if spec.quilting is not None:
        _, shade = quilting_maps(spec.size, spec.quilting)
        rgba[..., :3] *= shade[..., None]

    def save(role: str, array: FloatArray, alpha: bool) -> None:
        name = texture_name(set_id, role, alpha)
        path = out_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = np.clip(np.round(array * 255), 0, 255).astype(np.uint8)
        if alpha and spec.grayscale:
            pil.fromarray(data[..., [0, 3]], "LA").save(path, optimize=True)
        elif alpha:
            pil.fromarray(data, "RGBA").save(path, optimize=True)
        else:
            mode = "L" if data.ndim == 2 else "RGB"
            pil.fromarray(data, mode).save(path, quality=88, optimize=True)
        written[name] = path

    save("base_color", rgba if has_alpha else rgba[..., :3], has_alpha)
    normal: FloatArray | None = None
    if "normal" in spec.maps:
        n = _resample(_load(spec, "normal", cache, mh_data).convert("RGB"), spec.size)
        normal = np.asarray(n, dtype=np.float64) / 255.0
    if strand_height is not None:
        gy, gx = np.gradient(strand_height)
        vec = np.stack([-gx * 2.0, -gy * 2.0, np.ones_like(gx)], axis=-1)
        normal = (vec / np.linalg.norm(vec, axis=-1, keepdims=True) + 1) / 2
    if spec.quilting is not None:
        slope, _ = quilting_maps(spec.size, spec.quilting)
        base = normal if normal is not None else np.full((spec.size, spec.size, 3), [0.5, 0.5, 1.0])
        vec = base * 2 - 1
        vec[..., 0] -= slope
        vec /= np.linalg.norm(vec, axis=-1, keepdims=True)
        normal = (vec + 1) / 2
    if normal is not None:
        save("normal", normal, False)
    if "roughness" in spec.maps or "metallic" in spec.maps:
        # glTF metallicRoughness layout: G = roughness, B = metalness (R unused).
        mr = np.zeros((spec.size, spec.size, 3))
        mr[..., 1] = 1.0
        for role, channel in (("roughness", 1), ("metallic", 2)):
            if role in spec.maps:
                g = _resample(_load(spec, role, cache, mh_data).convert("L"), spec.size)
                mr[..., channel] = np.asarray(g, dtype=np.float64) / 255.0
        lo, hi = spec.roughness_range
        mr[..., 1] = lo + (hi - lo) * mr[..., 1]
        save("metallic_roughness", mr, False)
    return written


def fetch_textures(
    catalog: TextureCatalog,
    store: AssetStore,
    cache: Path,
    mh_data: Path,
    only: list[str] | None = None,
) -> list[str]:
    names: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        for set_id, spec in sorted(catalog.sets.items()):
            if only and set_id not in only:
                continue
            for name, path in sorted(prepare_set(set_id, spec, Path(tmp), cache, mh_data).items()):
                store.put(name, path)
                names.append(name)
    return names


def set_map_names(set_id: str, spec: TextureSet, store: AssetStore) -> dict[str, str]:
    """Role -> logical store name for the prepared maps of a set (as recorded)."""
    manifest = store.manifest()
    out: dict[str, str] = {}
    for role in ("base_color", "normal", "metallic_roughness"):
        for alpha in (True, False):
            name = texture_name(set_id, role, alpha)
            if name in manifest:
                out[role] = name
    if "base_color" not in out:
        raise KeyError(f"texture set {set_id!r} is not in the store: run fetch-textures")
    return out
