"""Minimal pure-Python reader for binary glTF (.glb): JSON chunk plus size statistics.

Used by tests and tooling to inspect generated models without Blender or a 3D library.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

GLB_MAGIC = 0x46546C67  # b"glTF"
JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942


@dataclass(frozen=True)
class Glb:
    json: dict[str, Any]
    bin_size: int

    def node_names(self) -> list[str]:
        return [str(n.get("name", "")) for n in self.json.get("nodes", [])]

    def joint_names(self) -> list[str]:
        nodes = self.json.get("nodes", [])
        names: list[str] = []
        for skin in self.json.get("skins", []):
            names += [str(nodes[i].get("name", "")) for i in skin["joints"]]
        return names

    def animation_names(self) -> list[str]:
        return [str(a.get("name", "")) for a in self.json.get("animations", [])]

    def morph_target_names(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for mesh in self.json.get("meshes", []):
            names = mesh.get("extras", {}).get("targetNames")
            if names:
                out[str(mesh.get("name", ""))] = [str(n) for n in names]
        return out

    def meta(self) -> dict[str, Any]:
        """The ``turingard`` metadata stored as JSON in the scene extras."""
        scene = self.json["scenes"][self.json.get("scene", 0)]
        raw = scene.get("extras", {}).get("turingard")
        if raw is None:
            raise KeyError("no turingard metadata in scene extras")
        return cast(dict[str, Any], json.loads(raw) if isinstance(raw, str) else raw)

    def triangle_count(self) -> int:
        accessors = self.json.get("accessors", [])
        total = 0
        for mesh in self.json.get("meshes", []):
            for prim in mesh["primitives"]:
                if "indices" in prim:
                    total += int(accessors[prim["indices"]]["count"]) // 3
                else:
                    total += int(accessors[prim["attributes"]["POSITION"]]["count"]) // 3
        return total

    def bytes_by_usage(self) -> dict[str, int]:
        """Approximate binary size split into geometry, morphs, skin and animation."""
        views = self.json.get("bufferViews", [])
        accessors = self.json.get("accessors", [])
        usage: dict[int, str] = {}

        def mark(acc: int, kind: str) -> None:
            usage.setdefault(acc, kind)

        for mesh in self.json.get("meshes", []):
            for prim in mesh["primitives"]:
                for name, acc in prim["attributes"].items():
                    mark(acc, "skin" if name.startswith(("JOINTS", "WEIGHTS")) else "geometry")
                if "indices" in prim:
                    mark(prim["indices"], "geometry")
                for target in prim.get("targets", []):
                    for acc in target.values():
                        mark(acc, "morphs")
        for skin in self.json.get("skins", []):
            if "inverseBindMatrices" in skin:
                mark(skin["inverseBindMatrices"], "skin")
        for anim in self.json.get("animations", []):
            for sampler in anim["samplers"]:
                mark(sampler["input"], "animation")
                mark(sampler["output"], "animation")

        sizes: dict[str, int] = {}
        seen_views: set[int] = set()
        for i, acc in enumerate(accessors):
            kind = usage.get(i, "other")
            for view_index in [acc.get("bufferView")] + [
                acc.get("sparse", {}).get(k, {}).get("bufferView") for k in ("indices", "values")
            ]:
                if view_index is None or view_index in seen_views:
                    continue
                seen_views.add(view_index)
                sizes[kind] = sizes.get(kind, 0) + int(views[view_index]["byteLength"])
        return sizes


def read_glb(path: Path) -> Glb:
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != 2 or length != len(data):
        raise ValueError(f"{path} is not a valid glTF 2.0 binary file")
    offset = 12
    doc: dict[str, Any] | None = None
    bin_size = 0
    while offset < length:
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        body = data[offset + 8 : offset + 8 + chunk_len]
        if chunk_type == JSON_CHUNK:
            doc = cast(dict[str, Any], json.loads(body.decode("utf-8")))
        elif chunk_type == BIN_CHUNK:
            bin_size = chunk_len
        offset += 8 + chunk_len
    if doc is None:
        raise ValueError(f"{path} has no JSON chunk")
    return Glb(doc, bin_size)
