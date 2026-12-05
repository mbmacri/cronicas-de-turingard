"""Procedural coats of arms (humanario 5.5): data only; clients render the image.

A blazon is a partition of the field in one or two tinctures plus an optional charge.
The rule of tincture always holds: a partitioned field pairs one metal with one colour
and its charge is counterchanged; on a plain field the charge takes the other kind.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field

from turingard.core.i18n import Translations
from turingard.core.rng import make_rng

TinctureKind = Literal["metal", "colour"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Tincture(_Strict):
    kind: TinctureKind
    hex: str


class HeraldryCatalog(_Strict):
    tinctures: dict[str, Tincture]
    partitions: list[str]
    charges: list[str]


class HeraldryConfig(_Strict):
    partitions: dict[str, float]
    charges: dict[str, float]
    charge_probability: float = Field(ge=0.0, le=1.0)


class Blazon(_Strict):
    partition: str
    tinctures: tuple[str, str]
    """Field tinctures; equal for a plain field."""
    charge: str | None = None
    charge_tincture: str | None = None
    """Set on plain fields; partitioned fields counterchange the charge."""

    @property
    def counterchanged(self) -> bool:
        return self.charge is not None and self.partition != "plain"

    def key(self) -> str:
        """Stable id, usable as a texture name."""
        parts = [
            self.partition,
            *self.tinctures,
            self.charge or "none",
            self.charge_tincture or "x",
        ]
        return "_".join(parts)


def load_heraldry(catalog_dir: Path, config_dir: Path) -> tuple[HeraldryCatalog, HeraldryConfig]:
    cat = HeraldryCatalog.model_validate(
        yaml.safe_load((catalog_dir / "heraldry.yaml").read_text(encoding="utf-8"))
    )
    cfg = HeraldryConfig.model_validate(
        yaml.safe_load((config_dir / "heraldry.yaml").read_text(encoding="utf-8"))
    )
    return cat, cfg


def _pick(rng: np.random.Generator, weights: dict[str, float]) -> str:
    names = sorted(weights)
    p = np.array([weights[n] for n in names], dtype=np.float64)
    return names[int(rng.choice(len(names), p=p / p.sum()))]


def generate_blazon(
    cat: HeraldryCatalog, cfg: HeraldryConfig, world_seed: int, owner: str
) -> Blazon:
    """Arms of ``owner`` (a house, settlement, order or guild id); same owner, same arms."""
    rng = make_rng(world_seed, "heraldry", owner)
    metals = sorted(t for t, v in cat.tinctures.items() if v.kind == "metal")
    colours = sorted(t for t, v in cat.tinctures.items() if v.kind == "colour")
    partition = _pick(rng, {p: cfg.partitions[p] for p in cat.partitions})
    metal = metals[int(rng.integers(len(metals)))]
    colour = colours[int(rng.integers(len(colours)))]
    has_charge = bool(rng.random() < cfg.charge_probability) or partition == "plain"
    charge = _pick(rng, {c: cfg.charges[c] for c in cat.charges}) if has_charge else None
    if partition == "plain":
        field_is_metal = bool(rng.random() < 0.4)
        field = metal if field_is_metal else colour
        return Blazon(
            partition=partition,
            tinctures=(field, field),
            charge=charge,
            charge_tincture=colour if field_is_metal else metal,
        )
    first, second = (metal, colour) if rng.random() < 0.5 else (colour, metal)
    return Blazon(partition=partition, tinctures=(first, second), charge=charge)


def follows_rule_of_tincture(blazon: Blazon, cat: HeraldryCatalog) -> bool:
    kinds = [cat.tinctures[t].kind for t in blazon.tinctures]
    if blazon.partition == "plain":
        if blazon.charge is None:
            return True
        assert blazon.charge_tincture is not None
        return cat.tinctures[blazon.charge_tincture].kind != kinds[0]
    return kinds[0] != kinds[1] and blazon.charge_tincture is None


def describe_blazon(blazon: Blazon, t: Translations) -> str:
    a = t(f"heraldry.tincture.{blazon.tinctures[0]}")
    b = t(f"heraldry.tincture.{blazon.tinctures[1]}")
    partition = t(f"heraldry.partition.{blazon.partition}", a=a, b=b)
    if blazon.charge is None:
        return partition
    charge = t(f"heraldry.charge.{blazon.charge}")
    if blazon.counterchanged:
        return t("heraldry.charge_counterchanged", partition=partition, charge=charge)
    assert blazon.charge_tincture is not None
    tincture = t(f"heraldry.tincture.{blazon.charge_tincture}")
    return t("heraldry.charge", partition=partition, charge=charge, tincture=tincture)
