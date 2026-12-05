"""Fill the three.js viewer template (``viewer.html``) for review or gallery mode.

- Review mode embeds the .glb files as base64, so each iteration can be published as a
  standalone artifact without touching the repository.
- Gallery mode loads ``assets/models/index.json`` and the models from the public repository
  through jsDelivr, pinned to a commit hash (jsDelivr caches branch names such as ``main``).
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

TEMPLATE = Path(__file__).with_name("viewer.html")
REPO = "mbmacri/cronicas-de-turingard"
_MODELS = '"__TURINGARD_MODELS__"'
_GALLERY = '"__TURINGARD_GALLERY__"'
_ITEMS = '"__TURINGARD_ITEMS__"'
_SHA = re.compile(r"^[0-9a-f]{7,40}$")


def _item_entries(items: list[Path]) -> dict[str, object]:
    from turingard.tools.assets.glb import read_glb

    out: dict[str, object] = {}
    for path in items:
        meta = read_glb(path).meta()
        out[path.stem] = {
            "b64": base64.b64encode(path.read_bytes()).decode("ascii"),
            "item": meta["item"],
            "look": meta["look"],
            "slots": meta["slots"],
        }
    return out


def _fill(
    models: dict[str, object], gallery: dict[str, str] | None, items: list[Path] | None = None
) -> str:
    html = TEMPLATE.read_text(encoding="utf-8")
    if _MODELS not in html or _GALLERY not in html or _ITEMS not in html:
        raise ValueError("viewer template is missing its placeholders")
    html = html.replace(_ITEMS, json.dumps(_item_entries(items or []), separators=(",", ":")))
    html = html.replace(_MODELS, json.dumps(models, separators=(",", ":")))
    return html.replace(_GALLERY, json.dumps(gallery))


def review_html(
    files: list[Path],
    linked: dict[str, str] | None = None,
    embedded: dict[str, Path] | None = None,
    items: list[Path] | None = None,
) -> str:
    """Embed ``files`` as base64 and reference ``linked`` models (id -> relative URL) that
    are published beside the page, for models too large to embed."""
    if not files and not linked and not embedded:
        raise ValueError("no models for the viewer")
    models: dict[str, object] = {model_id: {"url": url} for model_id, url in (linked or {}).items()}
    for model_id, path in (embedded or {}).items():
        models[model_id] = base64.b64encode(path.read_bytes()).decode("ascii")
    for f in files:
        models[f.stem] = base64.b64encode(f.read_bytes()).decode("ascii")
    return _fill(models, None, items)


def gallery_html(ref: str, repo: str = REPO) -> str:
    if not _SHA.match(ref):
        raise ValueError("gallery ref must be a commit hash, not a branch name")
    base = f"https://cdn.jsdelivr.net/gh/{repo}@{ref}/assets/models/"
    return _fill({}, {"base": base, "ref": ref})
