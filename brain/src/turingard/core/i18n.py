"""Minimal gettext ``.po`` reader: player-visible text lives in ``locales/``, never in code.

Supports ``msgid``/``msgstr`` with continuation lines and the usual escapes, which is all
the game's catalogs use. Plural forms and contexts are not needed yet.
"""

from __future__ import annotations

from pathlib import Path

_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def _unquote(text: str) -> str:
    text = text.strip()
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        raise ValueError(f"expected a quoted string: {text!r}")
    out: list[str] = []
    i = 1
    while i < len(text) - 1:
        ch = text[i]
        if ch == "\\":
            i += 1
            out.append(_ESCAPES.get(text[i], text[i]))
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def read_po(path: Path) -> dict[str, str]:
    """``msgid -> msgstr`` for every translated entry (the header is skipped)."""
    entries: dict[str, str] = {}
    msgid: str | None = None
    msgstr: str | None = None
    field: str | None = None

    def flush() -> None:
        if msgid and msgstr is not None:
            entries[msgid] = msgstr

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("msgid "):
            flush()
            msgid, msgstr, field = _unquote(line[6:]), None, "id"
        elif line.startswith("msgstr "):
            msgstr, field = _unquote(line[7:]), "str"
        elif line.startswith('"'):
            if field == "id" and msgid is not None:
                msgid += _unquote(line)
            elif field == "str" and msgstr is not None:
                msgstr += _unquote(line)
        else:
            raise ValueError(f"{path}: unsupported line {raw!r}")
    flush()
    return entries


class Translations:
    """Lookup with Python ``str.format`` placeholders: ``t("key", name=...)``."""

    def __init__(self, entries: dict[str, str], locale: str) -> None:
        self.entries = entries
        self.locale = locale

    @classmethod
    def load(cls, locales_dir: Path, locale: str, domain: str) -> Translations:
        return cls(read_po(locales_dir / locale / f"{domain}.po"), locale)

    def __call__(self, key: str, **values: object) -> str:
        if key not in self.entries:
            raise KeyError(f"missing translation {key!r} ({self.locale})")
        return self.entries[key].format(**values) if values else self.entries[key]

    def has(self, key: str) -> bool:
        return key in self.entries
