"""NPC appearance recipes (humanario 5): profile + seed -> deterministic recipe.

The engine decides how an NPC looks; clients compose the recipe from shared assets (no
model per NPC) and the LLM only receives the short description built here. The recipe is
the same for every art direction (stylized now, realistic later).

Coherence rules (humanario 5.3) are enforced while rolling, never patched afterwards:
rank and wealth pick materials, colors and wear; the profile's signature always appears;
trade marks come from the profile.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field

from turingard.core.i18n import Translations
from turingard.core.rng import derive_seed, make_rng
from turingard.simulation.heraldry import (
    Blazon,
    HeraldryCatalog,
    HeraldryConfig,
    describe_blazon,
    generate_blazon,
    load_heraldry,
)

Sex = Literal["male", "female"]
Relation = Literal["parent", "sibling", "child"]
RECIPE_VERSION = 1
HERALDIC = "heraldic"
"""Color of a garment that shows the NPC's arms (clients draw the blazon texture)."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- catalog


class WealthRange(_Strict):
    min: int = Field(ge=0, le=10)
    max: int = Field(ge=0, le=10)


class NpcProfile(_Strict):
    """Schema of ``catalog/npc_profiles/*.yaml`` (humanario 4)."""

    id: str
    group: Literal[
        "nobility",
        "arms",
        "court",
        "clergy",
        "learning",
        "trade",
        "crafts",
        "rural",
        "road",
        "creatures",
        "service",
        "margins",
    ]
    social_rank: int = Field(ge=0, le=10)
    rank_jitter: int = Field(default=1, ge=0, le=2)
    locations: list[str]
    default_tier: Literal["background", "functional", "narrative"]
    gender_weights: dict[Sex, float]
    age_range: tuple[int, int]
    wealth: WealthRange
    actions: list[str]
    knowledge_topics: list[str]
    companion_eligible: bool = False
    outfit_sets: list[str] = Field(min_length=1)
    signature: list[str] = Field(min_length=1)
    """Ids that always appear: garments, accessories or a hair style (e.g. tonsure)."""
    heraldry: Literal["settlement", "house"] | None = None
    """Whose arms the heraldic garments show (extension of humanario 4)."""
    marks: dict[str, float] = Field(default_factory=dict[str, float])
    narrative_tags: list[str] = Field(default_factory=list[str])


class MaterialDef(_Strict):
    quality: int = Field(ge=0, le=10)
    min_rank: int = Field(default=0, ge=0, le=10)
    min_wealth: int = Field(default=0, ge=0, le=10)
    fine: bool = False


class ColorDef(_Strict):
    hex: str
    tier: Literal["plain", "dull", "vivid", "sumptuous"]


class GarmentDef(_Strict):
    slot: str
    materials: list[str] = Field(min_length=1)
    colors: list[str] | None = None
    heraldic: bool = False


class HexColor(_Strict):
    hex: str


class AccessoryDef(_Strict):
    socket: str


class Wardrobe(_Strict):
    materials: dict[str, MaterialDef]
    colors: dict[str, ColorDef]
    garments: dict[str, GarmentDef]
    hair_styles: dict[str, dict[str, object]]
    hair_colors: dict[str, HexColor]
    grey_hair: str
    skin_tones: list[str] = Field(min_length=2)
    facial_hair: list[str]
    accessories: dict[str, AccessoryDef]
    dirt: dict[str, HexColor]
    skin_marks: list[str]
    postures: list[str]


class OutfitChoice(_Strict):
    item: str | None
    weight: float = Field(default=1.0, gt=0)
    sex: Sex | None = None


class OutfitSet(_Strict):
    slots: dict[str, list[OutfitChoice]]
    accessories: list[OutfitChoice] = Field(default_factory=list[OutfitChoice])


# --------------------------------------------------------------------------- config


class Gauss(_Strict):
    mean: float
    sd: float = Field(ge=0)


class BodyConfig(_Strict):
    weight: Gauss
    muscle: Gauss
    height: Gauss
    weight_per_wealth: float
    muscle_bias: dict[str, float] = Field(default_factory=dict[str, float])
    old_age_muscle_loss: float


class FaceConfig(_Strict):
    components: int = Field(ge=1)
    sd: float = Field(gt=0)


class SkinMarksConfig(_Strict):
    freckles: float
    pox_scars: float
    sunburn_outdoor: float
    scar: float


class SkinConfig(_Strict):
    tone: Gauss
    marks: SkinMarksConfig


class GreyConfig(_Strict):
    start: float
    full: float


class BaldnessConfig(_Strict):
    start: float
    max_probability: float


class HairConfig(_Strict):
    colors: dict[str, float]
    styles: dict[Sex, dict[str, float]]
    grey: GreyConfig
    baldness: BaldnessConfig
    facial_hair: dict[str, dict[str, float]]


class TierRule(_Strict):
    min_rank: int | None = None
    min_wealth: int | None = None


class ClothingConfig(_Strict):
    color_tiers: dict[str, TierRule]
    tier_preference: float = Field(gt=0)
    material_spread: float = Field(gt=0)
    wear_by_wealth: list[tuple[float, float]]
    wear_jitter: float
    patched_max_rank: int
    dirt_amount: tuple[float, float]


class FamilyConfig(_Strict):
    face_mutation_sd: float
    tone_mutation_sd: float
    hair_color_keep: float
    resemblance_margin: float
    tone_margin: float
    age_gap_years: dict[str, tuple[int, int]]


class AgeConfig(_Strict):
    years_to_value: list[tuple[float, float]]


class AppearanceConfig(_Strict):
    version: int
    gender_override: dict[Sex, float] | None = None
    age: AgeConfig
    body: BodyConfig
    face: FaceConfig
    skin: SkinConfig
    hair: HairConfig
    clothing: ClothingConfig
    family: FamilyConfig
    height_scale: tuple[float, float]


# --------------------------------------------------------------------------- recipe


class BodyRecipe(_Strict):
    sex: Sex
    years: int
    age: float
    """Continuous age for the age morphs: 0 young, 0.5 mature, 1 old."""
    weight: float
    muscle: float
    height: float


class SkinRecipe(_Strict):
    tone: float
    marks: list[str]


class HairRecipe(_Strict):
    style: str
    color: str
    grey: float


class OutfitPiece(_Strict):
    slot: str
    item: str
    material: str
    color: str
    """Color id from the wardrobe, or ``heraldic`` (draw the NPC's arms)."""
    wear: float
    patched: bool = False
    dirt: str | None = None
    dirt_amount: float = 0.0


class AccessoryPiece(_Strict):
    item: str
    socket: str


class AppearanceRecipe(_Strict):
    """Humanario 5.6. Travels to the client and into the canon for persistent NPCs."""

    version: int = RECIPE_VERSION
    seed: int
    profile: str
    social_rank: int
    wealth: int
    body: BodyRecipe
    face: list[float]
    skin: SkinRecipe
    hair: HairRecipe
    facial_hair: str
    outfit: list[OutfitPiece]
    accessories: list[AccessoryPiece]
    heraldry: Blazon | None = None
    heraldry_owner: str | None = None
    posture: str


class AppearanceContext(_Strict):
    """Where the NPC lives and which family it belongs to (owners of the arms)."""

    settlement: str = "settlement.0"
    house: str | None = None


# --------------------------------------------------------------------------- loading


@dataclass(frozen=True)
class AppearanceData:
    profiles: dict[str, NpcProfile]
    wardrobe: Wardrobe
    outfits: dict[str, OutfitSet]
    config: AppearanceConfig
    heraldry: HeraldryCatalog
    heraldry_config: HeraldryConfig
    texts: Translations


def _yaml(path: Path) -> object:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_appearance_data(repo_root: Path, locale: str = "es_419") -> AppearanceData:
    catalog, config = repo_root / "catalog", repo_root / "config"
    profiles: dict[str, NpcProfile] = {}
    for path in sorted((catalog / "npc_profiles").glob("*.yaml")):
        profile = NpcProfile.model_validate(_yaml(path))
        profiles[profile.id] = profile
    outfits_raw = cast(dict[str, object], _yaml(catalog / "outfits.yaml"))
    outfits = {k: OutfitSet.model_validate(v) for k, v in outfits_raw.items()}
    heraldry, heraldry_config = load_heraldry(catalog, config)
    data = AppearanceData(
        profiles=profiles,
        wardrobe=Wardrobe.model_validate(_yaml(catalog / "wardrobe.yaml")),
        outfits=outfits,
        config=AppearanceConfig.model_validate(_yaml(config / "appearance.yaml")),
        heraldry=heraldry,
        heraldry_config=heraldry_config,
        texts=Translations.load(repo_root / "locales", locale, "appearance"),
    )
    validate_references(data)
    return data


def validate_references(data: AppearanceData) -> None:
    """Every id a profile or outfit names must exist in the wardrobe."""
    w = data.wardrobe
    known = set(w.garments) | set(w.accessories) | set(w.hair_styles)
    for profile in data.profiles.values():
        for sig in profile.signature:
            if sig not in known:
                raise ValueError(f"{profile.id}: unknown signature {sig!r}")
        for name in profile.outfit_sets:
            if name not in data.outfits:
                raise ValueError(f"{profile.id}: unknown outfit set {name!r}")
        for mark in profile.marks:
            if mark not in w.dirt and mark not in w.skin_marks:
                raise ValueError(f"{profile.id}: unknown mark {mark!r}")
    for name, outfit in data.outfits.items():
        for slot, choices in outfit.slots.items():
            for c in choices:
                if c.item is not None and (
                    c.item not in w.garments or w.garments[c.item].slot != slot
                ):
                    raise ValueError(f"{name}: {c.item!r} does not fit slot {slot!r}")
        for c in outfit.accessories:
            if c.item is not None and c.item not in w.accessories:
                raise ValueError(f"{name}: unknown accessory {c.item!r}")
    for g in w.garments.values():
        for m in g.materials:
            if m not in w.materials:
                raise ValueError(f"unknown material {m!r}")
        for c in g.colors or []:
            if c not in w.colors:
                raise ValueError(f"unknown color {c!r}")


# --------------------------------------------------------------------------- rolling helpers


def _pick(rng: np.random.Generator, weights: Mapping[str, float]) -> str:
    names = sorted(n for n, v in weights.items() if v > 0)
    if not names:
        raise ValueError("nothing to pick from")
    p = np.array([weights[n] for n in names], dtype=np.float64)
    return names[int(rng.choice(len(names), p=p / p.sum()))]


def _clip01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def _interp(points: Sequence[tuple[float, float]], x: float) -> float:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return float(np.interp(x, xs, ys))


def age_value(cfg: AppearanceConfig, years: float) -> float:
    return _clip01(_interp(cfg.age.years_to_value, years))


def grey_amount(cfg: AppearanceConfig, age: float) -> float:
    g = cfg.hair.grey
    return round(_clip01((age - g.start) / max(g.full - g.start, 1e-6)), 3)


def tier_allowed(cfg: AppearanceConfig, tier: str, rank: int, wealth: int) -> bool:
    rule = cfg.clothing.color_tiers[tier]
    by_rank = rule.min_rank is not None and rank >= rule.min_rank
    by_wealth = rule.min_wealth is not None and wealth >= rule.min_wealth
    return by_rank or by_wealth


def material_allowed(m: MaterialDef, rank: int, wealth: int) -> bool:
    return rank >= m.min_rank and wealth >= m.min_wealth


_TIERS = ["plain", "dull", "vivid", "sumptuous"]


def _roll_material(
    rng: np.random.Generator, data: AppearanceData, g: GarmentDef, rank: int, wealth: int
) -> str:
    w = data.wardrobe
    spread = data.config.clothing.material_spread
    options = {
        m: math.exp(-abs(w.materials[m].quality - wealth) / spread)
        for m in g.materials
        if material_allowed(w.materials[m], rank, wealth)
    }
    if not options:  # the cheapest option is always allowed
        cheapest = min(g.materials, key=lambda m: w.materials[m].quality)
        return cheapest
    return _pick(rng, options)


def _roll_color(
    rng: np.random.Generator, data: AppearanceData, g: GarmentDef, rank: int, wealth: int
) -> str:
    w, cfg = data.wardrobe, data.config
    candidates = g.colors if g.colors is not None else sorted(w.colors)
    allowed = [
        c for c in candidates if tier_allowed(cfg, w.colors[c].tier, rank, wealth)
    ] or candidates[:1]
    pref = cfg.clothing.tier_preference
    return _pick(rng, {c: pref ** _TIERS.index(w.colors[c].tier) for c in allowed})


# --------------------------------------------------------------------------- recipe


def _roll_hair_style(
    rng: np.random.Generator, data: AppearanceData, profile: NpcProfile, sex: Sex, age: float
) -> str:
    for sig in profile.signature:
        if sig in data.wardrobe.hair_styles:
            return sig
    bald = data.config.hair.baldness
    if sex == "male":
        p = bald.max_probability * _clip01((age - bald.start) / max(1.0 - bald.start, 1e-6))
        if rng.random() < p:
            return "hair.bald"
    return _pick(rng, data.config.hair.styles[sex])


def _roll_outfit(
    rng: np.random.Generator,
    data: AppearanceData,
    profile: NpcProfile,
    sex: Sex,
    rank: int,
    wealth: int,
) -> list[OutfitPiece]:
    w, cfg = data.wardrobe, data.config
    outfit = data.outfits[profile.outfit_sets[int(rng.integers(len(profile.outfit_sets)))]]
    chosen: dict[str, str] = {}
    for slot in sorted(outfit.slots):
        choices = [c for c in outfit.slots[slot] if c.sex in (None, sex)]
        if not choices:
            continue
        weights = {str(i): c.weight for i, c in enumerate(choices)}
        item = choices[int(_pick(rng, weights))].item
        if item is not None:
            chosen[slot] = item
    for sig in profile.signature:
        if sig in w.garments:
            chosen[w.garments[sig].slot] = sig
    dirt: str | None = None
    for mark in sorted(profile.marks):
        if mark in w.dirt and rng.random() < profile.marks[mark]:
            dirt = mark
            break
    wear_base = _interp(cfg.clothing.wear_by_wealth, wealth)
    patched = rank <= cfg.clothing.patched_max_rank
    pieces: list[OutfitPiece] = []
    for slot in sorted(chosen):
        item = chosen[slot]
        g = w.garments[item]
        material = _roll_material(rng, data, g, rank, wealth)
        color = (
            HERALDIC if g.heraldic and profile.heraldry else _roll_color(rng, data, g, rank, wealth)
        )
        wear = _clip01(wear_base + float(rng.normal(0.0, cfg.clothing.wear_jitter)))
        dirty = dirt is not None and slot in ("body", "body_outer", "legs")
        lo, hi = cfg.clothing.dirt_amount
        pieces.append(
            OutfitPiece(
                slot=slot,
                item=item,
                material=material,
                color=color,
                wear=round(wear, 3),
                patched=patched,
                dirt=dirt if dirty else None,
                dirt_amount=round(float(rng.uniform(lo, hi)), 3) if dirty else 0.0,
            )
        )
    return pieces


def _roll_posture(rank: int, age: float, muscle: float) -> str:
    if age > 0.8:
        return "posture.stooped"
    if rank >= 7:
        return "posture.proud"
    if rank <= 1:
        return "posture.humble"
    if muscle > 0.65:
        return "posture.sturdy"
    return "posture.upright"


def generate_recipe(
    data: AppearanceData,
    profile_id: str,
    world_seed: int,
    npc_id: str,
    context: AppearanceContext | None = None,
) -> AppearanceRecipe:
    """Deterministic: the same world seed, profile and NPC id give the same recipe."""
    context = context or AppearanceContext()
    profile = data.profiles[profile_id]
    cfg, w = data.config, data.wardrobe
    rng = make_rng(world_seed, "appearance", npc_id)

    j = profile.rank_jitter
    rank = int(np.clip(profile.social_rank + int(rng.integers(-j, j + 1)), 0, 10))
    wealth = int(rng.integers(profile.wealth.min, profile.wealth.max + 1))
    sex: Sex = (
        "male"
        if _pick(
            rng, {str(k): v for k, v in (cfg.gender_override or profile.gender_weights).items()}
        )
        == "male"
        else "female"
    )
    years = int(rng.integers(profile.age_range[0], profile.age_range[1] + 1))
    age = age_value(cfg, years)
    b = cfg.body
    weight = _clip01(
        rng.normal(b.weight.mean + b.weight_per_wealth * max(wealth - 5, 0), b.weight.sd)
    )
    bias = b.muscle_bias.get(profile.id, 0.0)
    muscle = _clip01(rng.normal(b.muscle.mean + bias - b.old_age_muscle_loss * age, b.muscle.sd))
    height = _clip01(rng.normal(b.height.mean, b.height.sd))
    face = [
        round(float(np.clip(v, -1.0, 1.0)), 3)
        for v in rng.normal(0.0, cfg.face.sd, cfg.face.components)
    ]

    sk = cfg.skin
    tone = _clip01(rng.normal(sk.tone.mean, sk.tone.sd))
    marks: list[str] = []
    if rng.random() < sk.marks.freckles:
        marks.append("freckles")
    if rng.random() < sk.marks.pox_scars:
        marks.append("pox_scars")
    if profile.group in ("rural", "arms") and rng.random() < sk.marks.sunburn_outdoor:
        marks.append("sunburn")
    if rng.random() < sk.marks.scar:
        marks.append("scar_cheek" if rng.random() < 0.5 else "scar_brow")
    for mark in sorted(profile.marks):
        if mark in w.skin_marks and mark not in marks and rng.random() < profile.marks[mark]:
            marks.append(mark)

    hair = HairRecipe(
        style=_roll_hair_style(rng, data, profile, sex, age),
        color=_pick(rng, cfg.hair.colors),
        grey=grey_amount(cfg, age),
    )
    if sex == "female":
        facial_hair = "none"
    else:
        table = "clergy" if profile.group == "clergy" else "male"
        facial_hair = _pick(rng, cfg.hair.facial_hair[table])

    outfit = _roll_outfit(rng, data, profile, sex, rank, wealth)
    accessories: list[AccessoryPiece] = []
    taken: set[str] = set()
    for sig in profile.signature:
        if sig in w.accessories:
            accessories.append(AccessoryPiece(item=sig, socket=w.accessories[sig].socket))
            taken.add(w.accessories[sig].socket)
    outfit_set = data.outfits[profile.outfit_sets[0]]
    for choice in outfit_set.accessories:
        if choice.item is None or choice.sex not in (None, sex):
            continue
        socket = w.accessories[choice.item].socket
        if socket not in taken and rng.random() < choice.weight:
            accessories.append(AccessoryPiece(item=choice.item, socket=socket))
            taken.add(socket)

    owner: str | None = None
    blazon: Blazon | None = None
    if profile.heraldry == "settlement":
        owner = context.settlement
    elif profile.heraldry == "house":
        owner = context.house or f"house.{npc_id}"
    if owner is not None:
        blazon = generate_blazon(data.heraldry, data.heraldry_config, world_seed, owner)

    return AppearanceRecipe(
        seed=derive_seed(world_seed, "appearance", npc_id) & 0xFFFFFFFF,
        profile=profile.id,
        social_rank=rank,
        wealth=wealth,
        body=BodyRecipe(
            sex=sex,
            years=years,
            age=round(age, 3),
            weight=round(weight, 3),
            muscle=round(muscle, 3),
            height=round(height, 3),
        ),
        face=face,
        skin=SkinRecipe(tone=round(tone, 3), marks=marks),
        hair=hair,
        facial_hair=facial_hair,
        outfit=outfit,
        accessories=accessories,
        heraldry=blazon,
        heraldry_owner=owner,
        posture=_roll_posture(rank, age, muscle),
    )


# --------------------------------------------------------------------------- families


def face_distance(a: Sequence[float], b: Sequence[float]) -> float:
    """RMS difference between two face vectors (0 = identical)."""
    d = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    return float(np.sqrt(np.mean(d * d)))


def generate_relative(
    data: AppearanceData,
    base: AppearanceRecipe,
    world_seed: int,
    relative_id: str,
    relation: Relation,
    profile_id: str | None = None,
) -> AppearanceRecipe:
    """An adult relative of ``base``: inherits face, skin tone and hair color (with a small
    mutation) and the family's arms; everything else is rolled as for any NPC."""
    cfg = data.config
    fam = cfg.family
    context = AppearanceContext(house=base.heraldry_owner) if base.heraldry_owner else None
    if base.heraldry_owner and base.heraldry_owner.startswith("settlement."):
        context = AppearanceContext(settlement=base.heraldry_owner)
    own = generate_recipe(data, profile_id or base.profile, world_seed, relative_id, context)
    rng = make_rng(world_seed, "appearance", relative_id, "inherit")

    lo, hi = fam.age_gap_years["parent" if relation != "sibling" else "sibling"]
    gap = int(rng.integers(lo, hi + 1))
    years = base.body.years + (
        gap if relation == "parent" else -gap if relation == "child" else gap
    )
    years = int(np.clip(years, 16, 90))
    age = age_value(cfg, years)
    face = [
        round(float(np.clip(v + rng.normal(0.0, fam.face_mutation_sd), -1.0, 1.0)), 3)
        for v in base.face
    ]
    tone = _clip01(base.skin.tone + float(rng.normal(0.0, fam.tone_mutation_sd)))
    hair_color = base.hair.color if rng.random() < fam.hair_color_keep else own.hair.color
    style = own.hair.style
    if own.body.sex == "male" and style != "hair.tonsure":
        bald = cfg.hair.baldness
        p = bald.max_probability * _clip01((age - bald.start) / max(1.0 - bald.start, 1e-6))
        if style == "hair.bald" and rng.random() >= p:
            style = _pick(rng, cfg.hair.styles["male"])
    return own.model_copy(
        update={
            "body": own.body.model_copy(update={"years": years, "age": round(age, 3)}),
            "face": face,
            "skin": own.skin.model_copy(update={"tone": round(tone, 3)}),
            "hair": HairRecipe(style=style, color=hair_color, grey=grey_amount(cfg, age)),
            "posture": _roll_posture(own.social_rank, age, own.body.muscle),
        }
    )


# --------------------------------------------------------------------------- coherence


def coherence_errors(recipe: AppearanceRecipe, data: AppearanceData) -> list[str]:
    """Violations of humanario 5.3 (empty when the recipe is coherent)."""
    w, cfg = data.wardrobe, data.config
    profile = data.profiles[recipe.profile]
    errors: list[str] = []
    present = {p.item for p in recipe.outfit} | {a.item for a in recipe.accessories}
    present.add(recipe.hair.style)
    for sig in profile.signature:
        if sig not in present:
            errors.append(f"missing signature {sig}")
    for p in recipe.outfit:
        m = w.materials[p.material]
        if not material_allowed(m, recipe.social_rank, recipe.wealth):
            errors.append(f"{p.item}: {p.material} not allowed at rank {recipe.social_rank}")
        if p.material not in w.garments[p.item].materials:
            errors.append(f"{p.item}: {p.material} is not a material of this garment")
        if p.color != HERALDIC:
            tier = w.colors[p.color].tier
            if not tier_allowed(cfg, tier, recipe.social_rank, recipe.wealth) and tier != "plain":
                errors.append(f"{p.item}: {p.color} ({tier}) not allowed")
    if (profile.heraldry is None) != (recipe.heraldry is None):
        errors.append("heraldry does not match the profile")
    return errors


# --------------------------------------------------------------------------- description


def _gender_index(code: str) -> int:
    return {"m": 0, "f": 1, "mp": 2, "fp": 3}[code]


def _adjective(t: Translations, key: str, code: str) -> str:
    forms = t(key).split("|")
    return forms[_gender_index(code)] if len(forms) == 4 else forms[0]


def _join(t: Translations, items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return t("appearance.list.and", a=", ".join(items[:-1]), b=items[-1])


_VISIBLE_SLOTS = ("body_outer", "body", "head")


def describe(recipe: AppearanceRecipe, data: AppearanceData) -> str:
    """Short description for the LLM (humanario 5.6). The LLM never invents looks."""
    t = data.texts
    sex = recipe.body.sex
    code = "m" if sex == "male" else "f"
    style = recipe.hair.style
    color = t(f"appearance.hair_color.{recipe.hair.color}")
    grey = recipe.hair.grey > 0.6
    if style == "hair.bald":
        hair = _adjective(t, f"appearance.hair.bald.{code}", "m")
    elif style == "hair.tonsure":
        hair = t("appearance.hair.tonsure_grey" if grey else "appearance.hair.tonsure", color=color)
    else:
        style_text = t(f"appearance.hair_style.{style}")
        hair = (
            t("appearance.hair.grey", style=style_text)
            if grey
            else t("appearance.hair.with_color", color=color, style=style_text)
        )
    facial = (
        "" if recipe.facial_hair == "none" else t(f"appearance.facial_hair.{recipe.facial_hair}")
    )
    b = recipe.body
    if b.muscle > 0.68:
        build = t("appearance.build.strong")
    elif b.weight > 0.7:
        build = t("appearance.build.heavy")
    elif b.weight < 0.3:
        build = t("appearance.build.thin")
    else:
        build = t("appearance.build.average")
    if b.height > 0.8:
        build += ", " + t("appearance.build.tall")
    elif b.height < 0.2:
        build += ", " + t("appearance.build.short")

    garments: list[str] = []
    order = {s: i for i, s in enumerate(_VISIBLE_SLOTS)}
    visible = sorted((p for p in recipe.outfit if p.slot in order), key=lambda p: order[p.slot])
    for p in visible:
        noun, gcode = t(f"appearance.garment.{p.item}").split("|")
        words = [t(f"appearance.article.{gcode}"), noun]
        if p.material not in ("leather", "straw"):
            words.append(t(f"appearance.material.{p.material}"))
        if p.color == HERALDIC and recipe.heraldry is not None and recipe.heraldry_owner:
            kind = "settlement" if recipe.heraldry_owner.startswith("settlement.") else "house"
            words.append(
                t(f"appearance.heraldry.{kind}", blazon=describe_blazon(recipe.heraldry, t).lower())
            )
        elif p.color != HERALDIC:
            words.append(_adjective(t, f"appearance.color.{p.color}", gcode))
        if p.patched:
            words.append(_adjective(t, "appearance.wear.patched", gcode))
        elif p.wear > 0.6:
            words.append(_adjective(t, "appearance.wear.worn", gcode))
        elif p.wear < 0.15:
            words.append(_adjective(t, "appearance.wear.new", gcode))
        if p.dirt is not None:
            words.append(_adjective(t, f"appearance.dirt.{p.dirt}", gcode))
        garments.append(" ".join(x for x in words if x))
    accessories = [t(f"appearance.accessory.{a.item}") for a in recipe.accessories]
    marks = [t(f"appearance.mark.{m}") for m in recipe.skin.marks]
    return t(
        "appearance.sentence",
        person=t(f"appearance.person.{sex}"),
        years=max(5, round(b.years / 5.0) * 5),
        hair=hair,
        facial_hair=facial,
        build=build,
        outfit=_join(t, garments),
        accessories=t("appearance.accessories", items=_join(t, accessories)) if accessories else "",
        marks=t("appearance.marks", marks=_join(t, marks)) if marks else "",
    )


def height_scale(cfg: AppearanceConfig, height: float) -> float:
    lo, hi = cfg.height_scale
    return lo + (hi - lo) * height
