"""Load catalog definitions and build a model end to end."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from turingard.tools.assets.animation import SampledAnimation, sample_all
from turingard.tools.assets.base_mesh import BaseData, load_base
from turingard.tools.assets.geometry import (
    BuiltGeometry,
    NodeMesh,
    build_geometry,
    build_item_geometry,
)
from turingard.tools.assets.schema import (
    AGE_MORPHS,
    AnimationSet,
    BaseRecipe,
    ItemDef,
    Material,
    ModelDef,
    Rig,
    TextureCatalog,
)
from turingard.tools.assets.store import AssetStore

META_FORMAT = 1
MODEL_DIRS = ("characters", "creatures")


def find_repo_root(start: Path | None = None) -> Path:
    here = (start or Path(__file__)).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "catalog").is_dir() and (candidate / "brain").is_dir():
            return candidate
    raise FileNotFoundError("repository root (with catalog/ and brain/) not found")


def _load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_rig(catalog: Path, body_plan: str) -> Rig:
    return Rig.model_validate(_load_yaml(catalog / "rigs" / f"{body_plan}.yaml"))


def load_animation_set(catalog: Path, body_plan: str) -> AnimationSet:
    return AnimationSet.model_validate(_load_yaml(catalog / "animations" / f"{body_plan}.yaml"))


def load_base_recipe(catalog: Path, base_id: str) -> BaseRecipe:
    return BaseRecipe.model_validate(_load_yaml(catalog / "bases" / f"{base_id}.yaml"))


def base_path(catalog: Path, base_id: str) -> Path:
    """Extracted base meshes in git live beside the generated models (assets/bases/)."""
    return catalog.parent / "assets" / "bases" / f"{base_id}.npz"


def base_store_name(base_id: str) -> str:
    return f"bases/{base_id}.npz"


def resolve_base(catalog: Path, base_id: str) -> Path:
    """A base mesh from git (assets/bases/) or, if it is large, from the content store."""
    path = base_path(catalog, base_id)
    if path.exists():
        return path
    store = AssetStore(catalog.parent)
    if store.has(base_store_name(base_id)):
        return store.resolve(base_store_name(base_id))
    raise FileNotFoundError(f"base mesh {base_id!r} not found: run `extract-base {base_id}`")


def load_texture_catalog(catalog: Path) -> TextureCatalog:
    path = catalog / "textures.yaml"
    if not path.exists():
        return TextureCatalog(sets={})
    return TextureCatalog.model_validate(_load_yaml(path))


def model_path(catalog: Path, model_id: str) -> Path:
    for sub in MODEL_DIRS:
        path = catalog / sub / f"{model_id}.yaml"
        if path.exists():
            return path
    raise FileNotFoundError(f"no catalog definition for model {model_id!r}")


def list_models(catalog: Path) -> list[str]:
    return sorted(p.stem for sub in MODEL_DIRS for p in (catalog / sub).glob("*.yaml"))


def load_model(catalog: Path, model_id: str) -> ModelDef:
    return ModelDef.model_validate(_load_yaml(model_path(catalog, model_id)))


@dataclass(frozen=True)
class BuildInput:
    model: ModelDef
    rig: Rig
    anim_set: AnimationSet
    geometry: BuiltGeometry
    animations: list[SampledAnimation]
    meta: dict[str, object]
    textures: dict[str, dict[str, Path]]
    """material -> role -> prepared image (from the content store)."""
    extra_files: list[str]
    """Store files the model needs beside the .glb (e.g. age skin textures)."""


def material_textures(catalog: Path, materials: dict[str, Material]) -> dict[str, dict[str, Path]]:
    """material -> role -> prepared image path, for materials with a texture set."""
    textured = {n: m.textures for n, m in materials.items() if m.textures}
    if not textured:
        return {}
    from turingard.tools.assets.textures import set_map_names

    sets = load_texture_catalog(catalog).sets
    store = AssetStore(catalog.parent)
    files: dict[str, dict[str, Path]] = {}
    for material, set_id in textured.items():
        if set_id not in sets:
            raise ValueError(f"material {material!r}: unknown texture set {set_id!r}")
        names = set_map_names(set_id, sets[set_id], store)
        files[material] = {role: store.named(name) for role, name in names.items()}
    return files


ITEMS_DIR = "items"


def list_items(catalog: Path) -> list[str]:
    return sorted(p.stem for p in (catalog / ITEMS_DIR).glob("*.yaml"))


def load_item(catalog: Path, item_id: str) -> ItemDef:
    return ItemDef.model_validate(_load_yaml(catalog / ITEMS_DIR / f"{item_id}.yaml"))


@dataclass(frozen=True)
class ItemInput:
    item: ItemDef
    nodes: list[NodeMesh]
    meta: dict[str, object]
    textures: dict[str, dict[str, Path]]


def prepare_item(catalog: Path, item_id: str) -> ItemInput:
    item = load_item(catalog, item_id)
    meta: dict[str, object] = {
        "format": META_FORMAT,
        "kind": "item",
        "id": item.id,
        "item": item.item or item.id,
        "look": item.look,
        "slots": list(item.slots),
    }
    return ItemInput(
        item, build_item_geometry(item), meta, material_textures(catalog, item.materials)
    )


def resolve_textures(
    catalog: Path, model: ModelDef
) -> tuple[dict[str, dict[str, Path]], dict[str, dict[str, str]]]:
    """Material texture files and, for age blending, stage -> base color store names."""
    textured = {n: m.textures for n, m in model.materials.items() if m.textures}
    age_textures = model.base.age_textures if model.base else {}
    if not textured and not age_textures:
        return {}, {}
    from turingard.tools.assets.textures import set_map_names

    sets = load_texture_catalog(catalog).sets
    store = AssetStore(catalog.parent)
    files: dict[str, dict[str, Path]] = {}
    for material, set_id in textured.items():
        if set_id not in sets:
            raise ValueError(f"material {material!r}: unknown texture set {set_id!r}")
        files[material] = {
            role: store.named(name)
            for role, name in set_map_names(set_id, sets[set_id], store).items()
        }
    stages: dict[str, dict[str, str]] = {}
    for material, by_stage in age_textures.items():
        stages[material] = {
            stage: set_map_names(set_id, sets[set_id], store)["base_color"]
            for stage, set_id in by_stage.items()
        }
    return files, stages


def apply_skin_paint(
    catalog: Path,
    model: ModelDef,
    geo: BuiltGeometry,
    textures: dict[str, dict[str, Path]],
    age_textures: dict[str, dict[str, str]],
) -> None:
    """Bake skin paint (a growing beard) into derived age textures in the content store and
    point the material and the age metadata at them. Idempotent: same inputs, same hashes."""
    import tempfile

    from turingard.tools.assets.skin_paint import bake, rasterize_mask

    assert model.base is not None
    store = AssetStore(catalog.parent)
    painted: set[str] = set()
    for paint in model.base.skin_paint:
        if paint.material in painted:
            raise ValueError(f"only one skin paint per material ({paint.material!r})")
        painted.add(paint.material)
        stages = age_textures.get(paint.material)
        if stages is None:
            raise ValueError(f"skin paint {paint.id!r}: material has no age textures")
        sources = {stage: store.named(name) for stage, name in stages.items()}
        mask = rasterize_mask(geo.nodes, paint, 1024)
        with tempfile.TemporaryDirectory() as tmp:
            for stage, path in bake(paint, mask, sources, Path(tmp)).items():
                name = f"textures/derived/{model.id}/{paint.id}_{stage}.jpg"
                store.put(name, path)
                stages[stage] = name
        textures.setdefault(paint.material, {})["base_color"] = store.named(stages["young"])


def build_meta(model: ModelDef, geo: BuiltGeometry, anim_set: AnimationSet) -> dict[str, object]:
    """Metadata stored as JSON in the glTF scene extras (``turingard``), read by the viewer
    and by Godot to drive age and variants."""
    node_names = {n.name for n in geo.nodes}
    variants: list[dict[str, object]] = []
    for v in model.variants:
        for name in (*v.show, *v.hide):
            if name not in node_names:
                raise ValueError(f"variant {v.id!r}: unknown node {name!r}")
        variants.append(
            {
                "id": v.id,
                "group": v.group,
                "show": list(v.show),
                "hide": list(v.hide),
                "default": v.default,
            }
        )
    groups: dict[str, int] = {}
    for v in model.variants:
        if v.group is not None and v.default:
            groups[v.group] = groups.get(v.group, 0) + 1
            if groups[v.group] > 1:
                raise ValueError(f"variant group {v.group!r} has more than one default")
    hidden = sorted({n for v in model.variants if not v.default for n in v.show})
    age: dict[str, object] | None = None
    if model.age is not None:
        age = {
            "morphs": list(AGE_MORPHS),
            "tints": {k: dict(v) for k, v in model.age.tints.items()},
        }
    return {
        "format": META_FORMAT,
        "id": model.id,
        "character": model.character or model.id,
        "look": model.look,
        "body_plan": model.body_plan,
        "animations": [a.id for a in anim_set.animations],
        "loops": {a.id: a.loop for a in anim_set.animations},
        "age": age,
        "variants": variants,
        "hidden_by_default": hidden,
        "sockets": {name: {"bone": sk.bone} for name, sk in sorted(model.sockets.items())},
    }


def hidden_nodes(model: ModelDef, active: set[str]) -> set[str]:
    """Nodes hidden for a set of active variant ids. Same rule as the viewer and Godot: a
    node in some variant's ``show`` is visible only while one of those variants is active;
    an active variant's ``hide`` hides a node."""
    hidden = {n for v in model.variants if v.id in active for n in v.hide}
    for v in model.variants:
        for n in v.show:
            owners = {o.id for o in model.variants if n in o.show}
            if not owners & active:
                hidden.add(n)
    return hidden


def prepare(catalog: Path, model_id: str) -> BuildInput:
    model = load_model(catalog, model_id)
    rig = load_rig(catalog, model.body_plan)
    anim_set = load_animation_set(catalog, model.body_plan)
    base: BaseData | None = None
    if model.base is not None:
        base = load_base(resolve_base(catalog, model.base.id))
    geo = build_geometry(model, rig, base)
    anims = sample_all(anim_set, rig)
    textures, age_textures = resolve_textures(catalog, model)
    if model.base is not None and model.base.skin_paint:
        apply_skin_paint(catalog, model, geo, textures, age_textures)
    meta = build_meta(model, geo, anim_set)
    extra: list[str] = []
    if age_textures:
        age = meta["age"]
        if isinstance(age, dict):
            age["textures"] = age_textures
        extra = sorted({n for by_stage in age_textures.values() for n in by_stage.values()})
    return BuildInput(model, rig, anim_set, geo, anims, meta, textures, extra)
