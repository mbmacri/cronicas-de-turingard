"""Render a blazon (``turingard.simulation.heraldry``) as a PNG for garments and banners.

The image is the whole field (a tabard or surcoat panel), not a shield outline. Needs
Pillow (``uv sync --group assets``); imported dynamically like ``bpy``.
"""

from __future__ import annotations

import importlib
import io
import math
from typing import Any

from turingard.simulation.heraldry import Blazon, HeraldryCatalog

SIZE = (128, 160)


def _hex(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _field(image_mod: Any, draw_mod: Any, blazon: Blazon, a: str, b: str) -> Any:
    w, h = SIZE
    img = image_mod.new("RGB", SIZE, _hex(a))
    d = draw_mod.Draw(img)
    p = blazon.partition
    if p == "per_pale":
        d.rectangle([w // 2, 0, w, h], fill=_hex(b))
    elif p == "per_fess":
        d.rectangle([0, h // 2, w, h], fill=_hex(b))
    elif p == "per_bend":
        d.polygon([(0, 0), (w, h), (0, h)], fill=_hex(b))
    elif p == "quarterly":
        d.rectangle([w // 2, 0, w, h // 2], fill=_hex(b))
        d.rectangle([0, h // 2, w // 2, h], fill=_hex(b))
    return img


def _charge_mask(image_mod: Any, draw_mod: Any, charge: str) -> Any:
    w, h = SIZE
    mask = image_mod.new("L", SIZE, 0)
    d = draw_mod.Draw(mask)
    cx, cy, r = w / 2, h * 0.46, w * 0.27
    if charge == "mullet":
        pts: list[tuple[float, float]] = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.42
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(pts, fill=255)
    elif charge == "roundel":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    elif charge == "lozenge":
        d.polygon(
            [(cx, cy - r * 1.25), (cx + r * 0.8, cy), (cx, cy + r * 1.25), (cx - r * 0.8, cy)],
            fill=255,
        )
    elif charge == "crescent":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        d.ellipse([cx - r * 0.8, cy - r * 1.25, cx + r * 0.8, cy + r * 0.35], fill=0)
    elif charge == "cross":
        t = r * 0.36
        d.rectangle([cx - t, cy - r * 1.2, cx + t, cy + r * 1.2], fill=255)
        d.rectangle([cx - r * 1.1, cy - t, cx + r * 1.1, cy + t], fill=255)
    elif charge == "tower":
        top, bottom = cy - r * 0.9, cy + r * 1.1
        d.rectangle([cx - r * 0.7, top, cx + r * 0.7, bottom], fill=255)
        merlon = r * 1.4 / 5
        for i in (0, 2, 4):
            x0 = cx - r * 0.7 + i * merlon
            d.rectangle([x0, top - r * 0.3, x0 + merlon, top], fill=255)
        d.rectangle([cx - r * 0.2, cy + r * 0.45, cx + r * 0.2, bottom], fill=0)
        d.ellipse([cx - r * 0.2, cy + r * 0.25, cx + r * 0.2, cy + r * 0.65], fill=0)
    else:
        raise ValueError(f"unknown charge {charge!r}")
    return mask


def render_blazon(blazon: Blazon, cat: HeraldryCatalog) -> bytes:
    """PNG bytes of the blazon's field (128 x 160)."""
    image_mod: Any = importlib.import_module("PIL.Image")
    draw_mod: Any = importlib.import_module("PIL.ImageDraw")
    a = cat.tinctures[blazon.tinctures[0]].hex
    b = cat.tinctures[blazon.tinctures[1]].hex
    img = _field(image_mod, draw_mod, blazon, a, b)
    if blazon.charge is not None:
        mask = _charge_mask(image_mod, draw_mod, blazon.charge)
        if blazon.counterchanged:
            swapped = _field(image_mod, draw_mod, blazon, b, a)
            img = image_mod.composite(swapped, img, mask)
        else:
            assert blazon.charge_tincture is not None
            solid = image_mod.new("RGB", SIZE, _hex(cat.tinctures[blazon.charge_tincture].hex))
            img = image_mod.composite(solid, img, mask)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
