"""Load catalog definitions and build a model end to end."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from turingard.tools.assets.animation import SampledAnimation, sample_all
from turingard.tools.assets.base_mesh import BaseData, load_base
from turingard.tools.assets.geometry import BuiltGeometry, build_geometry
from turingard.tools.assets.schema import AGE_MORPHS, AnimationSet, BaseRecipe, ModelDef, Rig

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
    """Extracted base meshes live beside the generated models (assets/bases/)."""
    return catalog.parent / "assets" / "bases" / f"{base_id}.npz"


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
        "body_plan": model.body_plan,
        "animations": [a.id for a in anim_set.animations],
        "loops": {a.id: a.loop for a in anim_set.animations},
        "age": age,
        "variants": variants,
        "hidden_by_default": hidden,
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
        path = base_path(catalog, model.base.id)
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing: run `extract-base {model.base.id}`")
        base = load_base(path)
    geo = build_geometry(model, rig, base)
    anims = sample_all(anim_set, rig)
    return BuildInput(model, rig, anim_set, geo, anims, build_meta(model, geo, anim_set))
