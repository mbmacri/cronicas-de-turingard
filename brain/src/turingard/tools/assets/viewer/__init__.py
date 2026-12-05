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
_SHA = re.compile(r"^[0-9a-f]{7,40}$")


def _fill(models: dict[str, str], gallery: dict[str, str] | None) -> str:
    html = TEMPLATE.read_text(encoding="utf-8")
    if _MODELS not in html or _GALLERY not in html:
        raise ValueError("viewer template is missing its placeholders")
    html = html.replace(_MODELS, json.dumps(models, separators=(",", ":")))
    return html.replace(_GALLERY, json.dumps(gallery))


def review_html(files: list[Path]) -> str:
    if not files:
        raise ValueError("no .glb files to embed")
    models = {f.stem: base64.b64encode(f.read_bytes()).decode("ascii") for f in files}
    return _fill(models, None)


def gallery_html(ref: str, repo: str = REPO) -> str:
    if not _SHA.match(ref):
        raise ValueError("gallery ref must be a commit hash, not a branch name")
    base = f"https://cdn.jsdelivr.net/gh/{repo}@{ref}/assets/models/"
    return _fill({}, {"base": base, "ref": ref})
