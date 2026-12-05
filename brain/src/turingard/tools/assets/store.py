"""Content-addressed store for large asset files kept out of git.

Git versions only ``assets/manifest.json``: logical path -> sha256 and size. The bytes live
in a store under ``sha256/<first two hex>/<hash>``. Today the store is a local folder
(``$TURINGARD_ASSET_STORE`` or ``<repo>/.asset-store/``, ignored by git); the plan is an S3
bucket with exactly the same keys, served through a CDN. Because keys are content hashes,
every version is immutable and cacheable forever, and the manifest pins which one each
commit uses.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

MANIFEST_VERSION = 1


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def object_key(sha: str) -> str:
    """Store key for a content hash (identical layout in the local folder and in S3)."""
    return f"sha256/{sha[:2]}/{sha}"


@dataclass(frozen=True)
class Entry:
    sha256: str
    bytes: int


class AssetStore:
    def __init__(self, repo_root: Path, store_root: Path | None = None) -> None:
        self.manifest_path = repo_root / "assets" / "manifest.json"
        env = os.environ.get("TURINGARD_ASSET_STORE")
        self.root = store_root or (Path(env) if env else repo_root / ".asset-store")

    # ------------------------------------------------------------------ manifest

    def manifest(self) -> dict[str, Entry]:
        if not self.manifest_path.exists():
            return {}
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if data.get("version") != MANIFEST_VERSION:
            raise ValueError("unsupported asset manifest version")
        return {name: Entry(e["sha256"], int(e["bytes"])) for name, e in data["files"].items()}

    def _write_manifest(self, entries: dict[str, Entry]) -> None:
        files = {n: {"sha256": e.sha256, "bytes": e.bytes} for n, e in sorted(entries.items())}
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"version": MANIFEST_VERSION, "files": files}, indent=2) + "\n"
        self.manifest_path.write_text(text, encoding="utf-8")

    # ------------------------------------------------------------------ objects

    def object_path(self, sha: str) -> Path:
        return self.root / object_key(sha)

    def put(self, name: str, source: Path) -> Entry:
        """Copy ``source`` into the store and record it in the manifest as ``name``."""
        sha = sha256_file(source)
        target = self.object_path(sha)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".tmp")
            shutil.copyfile(source, tmp)
            tmp.replace(target)
        entry = Entry(sha, source.stat().st_size)
        entries = self.manifest()
        entries[name] = entry
        self._write_manifest(entries)
        return entry

    def has(self, name: str) -> bool:
        return name in self.manifest()

    def resolve(self, name: str) -> Path:
        """Local path of the stored bytes for ``name``, verified against the manifest."""
        entries = self.manifest()
        if name not in entries:
            raise KeyError(f"{name!r} is not in {self.manifest_path}")
        path = self.object_path(entries[name].sha256)
        if not path.exists():
            raise FileNotFoundError(
                f"{name!r} ({entries[name].sha256[:12]}) is missing from the store {self.root}; "
                "fetch or rebuild it"
            )
        if path.stat().st_size != entries[name].bytes:
            raise ValueError(f"{name!r}: stored size does not match the manifest")
        return path

    def named(self, name: str) -> Path:
        """The stored bytes under a readable file name with the right extension (tools such
        as Blender detect formats by extension). Hard link when possible, else a copy."""
        source = self.resolve(name)
        sha = self.manifest()[name].sha256
        target = self.root / "named" / f"{name.replace('/', '__')}.{sha[:12]}{Path(name).suffix}"
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(source, target)
            except OSError:
                shutil.copyfile(source, target)
        return target

    def export(self, names: list[str], out_dir: Path) -> list[Path]:
        """Copy stored files to ``out_dir`` under their logical names (for publishing)."""
        written: list[Path] = []
        for name in names:
            target = out_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.resolve(name), target)
            written.append(target)
        return written
