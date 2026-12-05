"""Pydantic models for parametric asset definitions (catalog YAML).

Coordinate convention (same as glTF and Godot): meters, +Y up, the model faces +Z, and the
model's left side is +X. Bone and part names ending in ``_l`` / ``_r`` refer to the model's
own left and right.

Three kinds of files describe a model:

- A **rig** (``catalog/rigs/<body_plan>.yaml``): the standard skeleton of a body plan.
- An **animation set** (``catalog/animations/<body_plan>.yaml``): animations shared by every
  model that uses that rig.
- A **model** (``catalog/characters/*.yaml``, ``catalog/creatures/*.yaml``): parts, materials,
  age morphs and variants. It may move joints, but never renames or re-parents bones, so
  shared animations keep working.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Vec3 = tuple[float, float, float]
BodyPlan = Literal["humanoid", "quadruped", "winged", "serpentine"]
AGE_STAGES: tuple[str, ...] = ("young", "mature", "old")
AGE_MORPHS: tuple[str, ...] = ("age_mature", "age_old")

_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _check_id(value: str) -> str:
    if not _ID.match(value):
        raise ValueError(f"invalid identifier {value!r}: use lowercase snake_case")
    return value


# --------------------------------------------------------------------------- rigs


class Bone(_Strict):
    name: str
    parent: str | None = None
    head: Vec3
    tail: Vec3

    _name = field_validator("name")(_check_id)


class Rig(_Strict):
    """Standard skeleton of a body plan. Bones must be listed parents first."""

    body_plan: BodyPlan
    bones: list[Bone]

    @model_validator(mode="after")
    def _check_tree(self) -> Rig:
        seen: set[str] = set()
        roots = 0
        for bone in self.bones:
            if bone.name in seen:
                raise ValueError(f"duplicate bone {bone.name!r}")
            if bone.parent is None:
                roots += 1
            elif bone.parent not in seen:
                raise ValueError(f"bone {bone.name!r}: parent {bone.parent!r} must come first")
            seen.add(bone.name)
        if roots != 1:
            raise ValueError("a rig needs exactly one root bone")
        return self

    def bone_names(self) -> list[str]:
        return [b.name for b in self.bones]


# --------------------------------------------------------------------------- animations

# A key is [time_seconds, x, y, z]. Rotations are Euler degrees about the model axes
# (X = left, Y = up, Z = front), applied Z first, then Y, then X, relative to the parent's
# current pose. Positions are offsets in meters from the rest position, in model axes.
Key = tuple[float, float, float, float]


class Track(_Strict):
    rot: list[Key] = Field(default_factory=list[Key])
    pos: list[Key] = Field(default_factory=list[Key])


class Animation(_Strict):
    id: str
    duration: float = Field(gt=0)
    loop: bool = True
    base: str | None = None
    """Name of a pose (from the set's ``poses``) added to every frame."""
    tracks: dict[str, Track] = Field(default_factory=dict[str, Track])

    _id = field_validator("id")(_check_id)

    @model_validator(mode="after")
    def _check_keys(self) -> Animation:
        for bone, track in self.tracks.items():
            for keys in (track.rot, track.pos):
                times = [k[0] for k in keys]
                if times != sorted(times) or len(set(times)) != len(times):
                    raise ValueError(f"{self.id}/{bone}: key times must be strictly increasing")
                if any(t < 0 or t > self.duration for t in times):
                    raise ValueError(f"{self.id}/{bone}: key time outside [0, duration]")
        return self


class AnimationSet(_Strict):
    body_plan: BodyPlan
    fps: int = Field(default=30, ge=1, le=60)
    poses: dict[str, dict[str, Vec3]] = Field(default_factory=dict[str, dict[str, Vec3]])
    """Named static poses: bone -> Euler degrees, added to an animation's tracks."""
    animations: list[Animation]

    @model_validator(mode="after")
    def _check_bases(self) -> AnimationSet:
        ids = [a.id for a in self.animations]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate animation id")
        for anim in self.animations:
            if anim.base is not None and anim.base not in self.poses:
                raise ValueError(f"{anim.id}: unknown base pose {anim.base!r}")
        return self


# --------------------------------------------------------------------------- parts

# A loft ring is [t, r1, r2] or [t, r1, r2, o1, o2]. ``t`` runs along the part's bone path
# in bone units: 0 = head of the first bone, 1 = head of the second bone (tail of the
# first), and so on; values outside the path extrapolate. ``r1`` is the radius along X
# (or along Y when the path runs along X), ``r2`` the radius along the remaining axis;
# ``o1``/``o2`` shift the ring center along those same axes.
Ring = tuple[float, float, float] | tuple[float, float, float, float, float]
Cap = Literal["flat", "round", "none"]


class _PartBase(_Strict):
    id: str
    node: str
    """glTF node the part belongs to. Variants show and hide whole nodes. Must not reuse
    a bone name (three.js would rename one of them)."""
    material: str
    mirror: bool = False
    """Also build a mirrored copy (x -> -x, ``_l`` <-> ``_r`` in id, node and bones)."""
    smooth: bool = False
    """Smooth shading. Default is flat (faceted low-poly look)."""
    jitter: float = Field(default=0.0, ge=0.0, le=0.5)
    """Seeded random radial noise per vertex, as a fraction of the radius."""

    _id = field_validator("id", "node", "material")(_check_id)


class LoftPart(_PartBase):
    kind: Literal["loft"]
    path: list[str] = Field(min_length=1)
    rings: list[Ring] = Field(min_length=2)
    sides: int = Field(default=8, ge=3, le=32)
    cap_start: Cap = "round"
    cap_end: Cap = "round"
    blend: float = Field(default=0.3, ge=0.0, le=0.5)
    """Width (bone units) of the skinning blend around each joint of the path."""

    @field_validator("rings")
    @classmethod
    def _sorted_rings(cls, rings: list[Ring]) -> list[Ring]:
        ts = [r[0] for r in rings]
        if ts != sorted(ts):
            raise ValueError("loft rings must be sorted by t")
        return rings


class EllipsoidPart(_PartBase):
    kind: Literal["ellipsoid"]
    bone: str
    center: Vec3
    radii: Vec3
    rot: Vec3 = (0.0, 0.0, 0.0)
    segments: int = Field(default=8, ge=3, le=32)
    rings: int = Field(default=6, ge=2, le=24)
    lat: tuple[float, float] = (-90.0, 90.0)
    """Latitude range in degrees; less than the full sphere leaves a flat cap."""
    weights: dict[str, float] | None = None
    """Explicit skin weights for every vertex (default: 1.0 on ``bone``)."""


class BoxPart(_PartBase):
    kind: Literal["box"]
    bone: str
    center: Vec3
    size: Vec3
    rot: Vec3 = (0.0, 0.0, 0.0)
    taper: tuple[float, float] = (1.0, 1.0)
    """Scale of the top (+Y) face along X and Z; (0, 0) makes a pyramid."""
    weights: dict[str, float] | None = None


Part = Annotated[LoftPart | EllipsoidPart | BoxPart, Field(discriminator="kind")]


# --------------------------------------------------------------------------- age morphs


class _OpBase(_Strict):
    parts: list[str] = Field(default_factory=lambda: ["*"])
    """Glob patterns on part ids the operation applies to."""


class ScaleOp(_OpBase):
    op: Literal["scale"]
    factor: Vec3
    pivot: Vec3


class RadialOp(_OpBase):
    """Scale each vertex's distance to its part axis (thinner or thicker limbs)."""

    op: Literal["radial"]
    factor: float = Field(gt=0)


class BendOp(_OpBase):
    """Rotate everything above ``y_start`` about an X axis through ``pivot`` (a hunch)."""

    op: Literal["bend"]
    pivot: Vec3
    angle: float
    y_start: float
    y_full: float


class InflateOp(_OpBase):
    """Push vertices away from ``center`` with a smooth falloff (belly, cheeks...)."""

    op: Literal["inflate"]
    center: Vec3
    radius: float = Field(gt=0)
    amount: float
    axis_weights: Vec3 = (1.0, 1.0, 1.0)


AgeOp = Annotated[ScaleOp | RadialOp | BendOp | InflateOp, Field(discriminator="op")]


class AgeSpec(_Strict):
    """Age as two morph targets. The continuous age value a in [0, 1] maps to weights:
    a <= 0.5 -> age_mature = 2a; a > 0.5 -> age_mature = 2 - 2a, age_old = 2a - 1."""

    mature: list[AgeOp] = Field(default_factory=list[AgeOp])
    old: list[AgeOp] = Field(default_factory=list[AgeOp])
    tints: dict[str, dict[str, str]] = Field(default_factory=dict[str, dict[str, str]])
    """material -> {young|mature|old: '#rrggbb'}; clients blend colors by age."""

    @field_validator("tints")
    @classmethod
    def _check_tints(cls, tints: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        for material, stages in tints.items():
            if set(stages) != set(AGE_STAGES):
                raise ValueError(f"tint {material!r} needs exactly {AGE_STAGES}")
            for color in stages.values():
                if not _HEX.match(color):
                    raise ValueError(f"tint {material!r}: bad color {color!r}")
        return tints


# --------------------------------------------------------------------------- textures

TextureRole = Literal["base_color", "opacity", "normal", "roughness", "metallic"]


class Quilting(_Strict):
    """Procedural quilted channels baked into normal and color maps (gambesons)."""

    lines: int = Field(default=4, ge=1, le=32)
    """Stitched channels per texture tile, running along V."""
    depth: float = Field(default=1.5, gt=0)
    shade: float = Field(default=0.25, ge=0, le=1)


class TextureSet(_Strict):
    """A material's texture maps: where they come from and how they are prepared."""

    source: Literal["ambientcg", "makehuman", "procedural"]
    asset: str | None = None
    """ambientCG asset id (e.g. Chainmail004)."""
    maps: dict[TextureRole, str] = Field(default_factory=dict[TextureRole, str])
    """role -> ambientCG map suffix (Color, NormalGL...) or MakeHuman data path."""
    pattern: Literal["strands"] | None = None
    """Procedural pattern (source: procedural), generated with the seeded RNG."""
    seed: int = 0
    size: int = Field(default=512, ge=64, le=4096)
    grayscale: bool = False
    """Store the color as neutral gray so clients tint it (hair that turns white)."""
    quilting: Quilting | None = None
    roughness_range: tuple[float, float] = (0.0, 1.0)
    """Remap the roughness map into [lo, hi] (scanned metals are often too glossy)."""
    license: str = "CC0-1.0"

    @model_validator(mode="after")
    def _check(self) -> TextureSet:
        if self.source == "ambientcg" and not self.asset:
            raise ValueError("ambientCG texture sets need an asset id")
        if self.source == "procedural":
            if self.pattern is None:
                raise ValueError("procedural texture sets need a pattern")
        elif "base_color" not in self.maps:
            raise ValueError("a texture set needs a base_color map")
        return self


class TextureCatalog(_Strict):
    sets: dict[str, TextureSet]


# --------------------------------------------------------------------------- base meshes


class BaseAsset(_Strict):
    subdir: str
    file: str
    type: str


class BaseRecipe(_Strict):
    """How to extract a realistic base mesh (catalog/bases/<id>.yaml)."""

    id: str
    generator: Literal["mpfb"]
    storage: Literal["git", "store"] = "git"
    """Where the extracted .npz goes: assets/bases/ in git, or the content store."""
    rig: str
    macro: dict[str, float]
    ages: dict[str, dict[str, float]]
    assets: dict[str, BaseAsset]

    _id = field_validator("id")(_check_id)

    @model_validator(mode="after")
    def _check_ages(self) -> BaseRecipe:
        if set(self.ages) != set(AGE_STAGES):
            raise ValueError(f"base ages must be exactly {AGE_STAGES}")
        if "body" not in self.assets:
            raise ValueError("a base needs a 'body' asset")
        return self


class Region(_Strict):
    """Paint body faces whose dominant bone matches ``bones`` (globs) and whose position
    along that bone (0 = head, 1 = tail) is within ``t``. First matching region wins."""

    bones: list[str]
    material: str
    t: tuple[float, float] = (-10.0, 10.0)


class Zone(_Strict):
    """Body faces whose dominant bone matches ``bones`` (globs), within ``t`` along it."""

    bones: list[str]
    t: tuple[float, float] = (-10.0, 10.0)


class Garment(_Strict):
    """A clothing layer built from the body faces it covers, pushed out by ``offset``,
    with a closed rim and metric cylindrical UVs (so tiling textures keep real scale)."""

    id: str
    material: str
    zones: list[Zone]
    offset: float = Field(gt=0, le=0.1)
    covers_body: bool = True
    """Remove the body faces underneath (false for see-through layers like mail)."""
    relax: int = Field(default=0, ge=0, le=50)
    """Laplacian smoothing passes, to soften body detail."""
    hide: list[Zone] = Field(default_factory=list[Zone])
    """Extra body zones removed without a shell, when a part replaces them (boot feet)."""

    _id = field_validator("id")(_check_id)


class Ellipsoid(_Strict):
    center: Vec3
    radii: Vec3


class PaintStage(_Strict):
    color: str
    amount: float = Field(ge=0, le=1)

    @field_validator("color")
    @classmethod
    def _hex(cls, value: str) -> str:
        if not _HEX.match(value):
            raise ValueError(f"bad color {value!r}")
        return value


class SkinPaint(_Strict):
    """Paint into the age textures of a base material (a beard that grows with age).
    The zone is a 3D ellipsoid in model space (T-pose); ``exclude`` keeps lips or nose
    clean; ``grain`` breaks the color into stubble-like specks (seeded)."""

    id: str
    material: str
    zone: Ellipsoid
    exclude: list[Ellipsoid] = Field(default_factory=list[Ellipsoid])
    feather: float = Field(default=0.35, gt=0, le=1)
    grain: float = Field(default=0.5, ge=0, le=1)
    stages: dict[str, PaintStage]
    seed: int = 0

    _id = field_validator("id")(_check_id)

    @field_validator("stages")
    @classmethod
    def _stages(cls, stages: dict[str, PaintStage]) -> dict[str, PaintStage]:
        if set(stages) != set(AGE_STAGES):
            raise ValueError(f"skin paint needs exactly {AGE_STAGES}")
        return stages


class BaseRef(_Strict):
    """Use an extracted base mesh (assets/bases/<id>.npz) as the model's body."""

    id: str
    regions: list[Region]
    default_material: str
    offsets: dict[str, float] = Field(default_factory=dict[str, float])
    """material -> push along the normal in meters (clothes thickness)."""
    split: dict[str, str] = Field(default_factory=dict[str, str])
    """dominant bone -> node: body faces moved to their own node (for amputations)."""
    assets: dict[str, str] = Field(default_factory=dict[str, str])
    """extra base asset (eyes, eyebrows, hair) -> material; eyes split into eye_l/eye_r."""
    asset_nodes: dict[str, str] = Field(default_factory=dict[str, str])
    """extra base asset -> node (default: body)."""
    finger_curl: float = Field(default=0.0, ge=0.0, le=100.0)
    """Degrees each finger joint bends toward the palm (about 70-80 makes a fist)."""
    eye_iris: str | None = "pupil"
    """Material painted on the front of each eyeball; ``None`` keeps the eyes material
    (textured eyes carry their own iris)."""
    garments: list[Garment] = Field(default_factory=list[Garment])
    age_textures: dict[str, dict[str, str]] = Field(default_factory=dict[str, dict[str, str]])
    """material -> {young|mature|old: texture set}; clients blend the base color by age."""
    skin_paint: list[SkinPaint] = Field(default_factory=list[SkinPaint])


# --------------------------------------------------------------------------- model


class Variant(_Strict):
    id: str
    group: str | None = None
    """Variants sharing a group are mutually exclusive (e.g. one left-hand state)."""
    show: list[str] = Field(default_factory=list[str])
    hide: list[str] = Field(default_factory=list[str])
    default: bool = False

    _id = field_validator("id")(_check_id)


class Material(_Strict):
    color: str
    """Base color, or the tint multiplied with the texture when ``textures`` is set."""
    roughness: float = Field(default=0.85, ge=0.0, le=1.0)
    metallic: float = Field(default=0.0, ge=0.0, le=1.0)
    emissive: float = Field(default=0.0, ge=0.0, le=10.0)
    textures: str | None = None
    """Texture set id from catalog/textures.yaml."""
    tile: float = Field(default=0.25, gt=0)
    """Meters covered by one texture repeat on surfaces with metric UVs (garments, lofts)."""
    alpha: Literal["opaque", "mask"] = "opaque"
    double_sided: bool = False

    @field_validator("color")
    @classmethod
    def _hex(cls, value: str) -> str:
        if not _HEX.match(value):
            raise ValueError(f"bad color {value!r}")
        return value


Look = Literal["stylized", "realistic"]


class Socket(_Strict):
    """Attachment point: a frame glued to ``bone``. Items are authored with their grip at
    the origin, pointing +Z (blade, shield face) with +Y up; equipping places the item's
    origin and axes on the socket. Each look of a character tunes its own sockets, so the
    same items fit every look."""

    bone: str
    position: Vec3
    """Model space, rest (T) pose."""
    rotation: Vec3 = (0.0, 0.0, 0.0)
    """Euler degrees (Z, then Y, then X) taking item axes to model axes in the rest pose."""


class ItemDef(_Strict):
    """An equippable object (catalog/items/*.yaml), built as its own static .glb."""

    id: str
    item: str | None = None
    """Game item this model depicts (defaults to ``id``); one per look."""
    look: Look = "stylized"
    slots: list[str] = Field(min_length=1)
    """Sockets it can attach to, preferred first."""
    materials: dict[str, Material]
    parts: list[Part]
    """Parts use the single bone ``item`` (origin = grip, running along +Z, t in meters)."""

    _id = field_validator("id")(_check_id)

    @model_validator(mode="after")
    def _check_refs(self) -> ItemDef:
        for part in self.parts:
            if part.material not in self.materials:
                raise ValueError(f"item part {part.id!r}: unknown material {part.material!r}")
        return self


class ModelDef(_Strict):
    id: str
    character: str | None = None
    """Game entity this model depicts (defaults to ``id``). Every look of a character must
    honor the same visual contract: rig, animations, variants and age morphs."""
    look: Look = "stylized"
    body_plan: BodyPlan
    seed: int = 0
    storage: Literal["git", "store"] = "git"
    """Where the generated .glb goes: assets/models/ in git, or the content store."""
    joints: dict[str, tuple[Vec3, Vec3]] = Field(default_factory=dict[str, tuple[Vec3, Vec3]])
    """Per-bone [head, tail] overrides of the standard rig (names and parents stay)."""
    materials: dict[str, Material]
    sockets: dict[str, Socket] = Field(default_factory=dict[str, Socket])
    base: BaseRef | None = None
    parts: list[Part] = Field(default_factory=list[Part])
    age: AgeSpec | None = None
    variants: list[Variant] = Field(default_factory=list[Variant])

    _id = field_validator("id")(_check_id)

    @model_validator(mode="after")
    def _check_refs(self) -> ModelDef:
        ids = [p.id for p in self.parts]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate part id")
        for part in self.parts:
            if part.material not in self.materials:
                raise ValueError(f"part {part.id!r}: unknown material {part.material!r}")
        if self.base is not None:
            used = [r.material for r in self.base.regions] + [self.base.default_material]
            used += list(self.base.assets.values()) + list(self.base.offsets)
            if self.base.eye_iris is not None and "eyes" in self.base.assets:
                used.append(self.base.eye_iris)
            used += [g.material for g in self.base.garments] + list(self.base.age_textures)
            for material in used:
                if material not in self.materials:
                    raise ValueError(f"base: unknown material {material!r}")
        for name, material in self.materials.items():
            if material.alpha == "mask" and material.textures is None:
                raise ValueError(f"material {name!r}: alpha mask needs a texture")
        if self.age is not None:
            for material in self.age.tints:
                if material not in self.materials:
                    raise ValueError(f"age tint for unknown material {material!r}")
        variant_ids = [v.id for v in self.variants]
        if len(set(variant_ids)) != len(variant_ids):
            raise ValueError("duplicate variant id")
        return self


# --------------------------------------------------------------------------- NPC crowds

NPC_FACE_COMPONENTS = 12
NPC_MORPHS: tuple[str, ...] = (
    "female",
    "age_mature",
    "age_old",
    "weight_plus",
    "weight_minus",
    "muscle_plus",
    "muscle_minus",
    *(f"face_{i:02d}" for i in range(NPC_FACE_COMPONENTS)),
)
"""Morph targets shared by every NPC asset (body, garments, hair) of every look. Clients
set them by name from the appearance recipe; face_XX take signed weights in [-1, 1]."""


class Sphere(_Strict):
    center: Vec3
    radius: float = Field(gt=0)


class ShellSpec(_Strict):
    """Layer pushed out from the body faces in ``zones``: it inherits the body's skinning
    and morph targets vertex by vertex, so one mesh fits every NPC."""

    zones: list[Zone]
    offset: float = Field(gt=0, le=0.2)
    parts: list[str] = Field(default_factory=lambda: ["*"])
    """Glob patterns on the body part ids the faces come from (realistic bodies: body)."""
    relax: int = Field(default=0, ge=0, le=20)
    edge_smooth: int = Field(default=0, ge=0, le=40)
    """Passes smoothing the open outline (zigzags left by cutting body faces)."""
    exclude: list[Sphere] = Field(default_factory=list[Sphere])
    """Faces whose center falls in any sphere are left out (face opening, tonsure)."""
    front_only: float | None = None
    """Keep faces whose normal has at least this +Z component (apron, beard)."""
    jitter: float = Field(default=0.0, ge=0.0, le=1.0)
    """Seeded noise as a fraction of ``offset`` (messy hair)."""


class SkirtSpec(_Strict):
    """Loose tube hanging from ``top`` to ``bottom`` (model Y), sized from the body's
    cross-sections; skinned to hips and thighs, morphs copied from the nearest body vertex."""

    top: float
    bottom: float
    margin: float = Field(default=0.02, ge=0)
    """Clearance over the body at the hem."""
    top_margin: float = Field(default=0.013, ge=0)
    """Clearance at the waist: just over the shell it hangs from, so no gap shows."""
    flare: float = Field(default=0.0, ge=0)
    rings: int = Field(default=6, ge=2, le=24)
    sides: int = Field(default=16, ge=4, le=64)
    arc: float = Field(default=360.0, gt=0, le=360)
    """Degrees around the front; less than 360 leaves an open panel (apron)."""
    leg_follow: float = Field(default=0.5, ge=0, le=1)
    """How much the hem follows the thighs (0 rigid on the hips)."""


class NpcPieceAsset(_Strict):
    """One shared asset (garment, headwear, hair style, facial hair) for one look."""

    material: str
    shells: list[ShellSpec] = Field(default_factory=list[ShellSpec])
    skirts: list[SkirtSpec] = Field(default_factory=list[SkirtSpec])
    parts: list[Part] = Field(default_factory=list[Part])
    """Rigid pieces on rig bones (hat, ponytail); morphs from the nearest body vertex."""
    covers: list[str] = Field(default_factory=list[str])
    """Body region nodes hidden while this asset is worn (no skin poking through)."""
    hides_hair: bool = False
    mh: str | None = None
    """Realistic look: MakeHuman asset key in the extracted NPC base."""
    cut: list[Sphere] = Field(default_factory=list[Sphere])
    """Faces of an ``mh`` asset removed inside these spheres (tonsure)."""
    mask: tuple[float, float, float] | None = None
    """Realistic facial hair: weights of the shared beard mask channels (painted, no mesh)."""
    texture: str | None = None
    """Texture set (catalog/textures.yaml) clients apply to this piece (hair styles)."""


class StylizedNpcBody(_Strict):
    kind: Literal["parts"]
    parts: list[Part]
    morphs: dict[str, list[AgeOp]]


class RealisticNpcBody(_Strict):
    kind: Literal["mpfb"]
    base: str
    """Extracted base id (catalog/bases/<id>.yaml, kind npc)."""
    finger_curl: float = 0.0


class MaskZone(_Strict):
    zone: Ellipsoid
    exclude: list[Ellipsoid] = Field(default_factory=list[Ellipsoid])
    feather: float = Field(default=0.35, gt=0, le=1)


class NpcTextures(_Strict):
    """Shared textures of a look; clients pick them per instance (no texture per NPC)."""

    skin: dict[str, dict[str, str]] = Field(default_factory=dict[str, dict[str, str]])
    """sex -> age stage -> texture set."""
    skin_tint: dict[str, str] = Field(default_factory=dict[str, str])
    """sex -> color multiplied into its skin textures so both sets match at the same tone."""
    materials: dict[str, str] = Field(default_factory=dict[str, str])
    """Wardrobe material (linen, wool...) or asset material (eye, eyebrows) -> texture set."""
    tiles: dict[str, float] = Field(default_factory=dict[str, float])
    """Texture repeat in meters per wardrobe material (metric UVs)."""
    beard_mask: list[MaskZone] = Field(default_factory=list[MaskZone])
    """Up to three zones (RGB channels) painted into the skin UVs: moustache, chin, cheeks."""


class NpcAssetSet(_Strict):
    """catalog/npc_assets/<look>.yaml: how one art direction draws the wardrobe ids."""

    id: str
    look: Look
    seed: int = 0
    materials: dict[str, Material]
    body: Annotated[StylizedNpcBody | RealisticNpcBody, Field(discriminator="kind")]
    sockets: dict[str, Socket]
    garments: dict[str, NpcPieceAsset]
    hair: dict[str, NpcPieceAsset]
    facial_hair: dict[str, NpcPieceAsset]
    accessories: dict[str, str]
    """Wardrobe accessory id -> item id in catalog/items/."""
    textures: NpcTextures = Field(default_factory=NpcTextures)


class FaceSampling(_Strict):
    """Random MakeHuman face-target combinations reduced by PCA to the NPC face morphs."""

    samples: int = Field(ge=NPC_FACE_COMPONENTS + 1)
    sd: float = Field(gt=0, le=1)
    seed: int = 0
    folders: list[str] = Field(min_length=1)
    """Target folders under MPFB's data/targets (head, nose, mouth...)."""
    sigmas: float = Field(default=2.0, gt=0)
    """A face morph at weight 1 is this many standard deviations of its component."""


class NpcBaseRecipe(_Strict):
    """catalog/bases/<id>.yaml with ``kind: npc``: one neutral MakeHuman body plus every
    NPC morph target (body macros and PCA face components), and the hair meshes fitted by
    MakeHuman to each of them."""

    id: str
    kind: Literal["npc"]
    generator: Literal["mpfb"]
    storage: Literal["git", "store"] = "store"
    rig: str
    macro: dict[str, float]
    morphs: dict[str, dict[str, float]]
    """Body morph -> macro values that differ from the neutral ``macro``."""
    face: FaceSampling
    assets: dict[str, BaseAsset]

    @model_validator(mode="after")
    def _check_morphs(self) -> NpcBaseRecipe:
        body = [m for m in NPC_MORPHS if not m.startswith("face_")]
        if sorted(self.morphs) != sorted(body):
            raise ValueError(f"npc base needs exactly the body morphs {body}")
        return self
