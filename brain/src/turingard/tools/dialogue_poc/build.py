"""Build the dialogue PoC page: validate the scenario data and bundle it for the artifact.

Usage (from ``brain/``)::

    uv run python -m turingard.tools.dialogue_poc build [--out DIR]
    uv run python -m turingard.tools.dialogue_poc check

``build`` writes ``index.html``, ``engine.js``, ``app.js`` and ``scenario.json`` to ``DIR``
(default ``build/dialogue_poc``), ready to publish as an artifact. The engine work that needs
the real game code happens here: NPC appearance descriptions come from the appearance recipe
(humanario 5.6) and rumour falsehood is rolled with ``turingard.core.rng`` (dinamica 15).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml

from turingard.core.i18n import read_po
from turingard.core.rng import make_rng
from turingard.simulation.appearance import (
    AppearanceContext,
    describe,
    generate_recipe,
    load_appearance_data,
)
from turingard.tools.dialogue_poc.schema import (
    DialogueConfig,
    EvalSet,
    Fragment,
    NpcSheet,
    ResolvedFragment,
    Scenario,
)

REPO_ROOT = Path(__file__).resolve().parents[5]
WEB_DIR = Path(__file__).resolve().parent / "web"
WEB_FILES = ("index.html", "engine.js", "app.js")
LOCALE = "es_419"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


@dataclass(frozen=True)
class DialogueData:
    config: DialogueConfig
    scenario: Scenario
    npcs: dict[str, NpcSheet]
    fragments: dict[str, Fragment]
    prompts: dict[str, Any]
    eval_set: EvalSet
    ui: dict[str, str]


def _yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_dialogue_data(repo_root: Path = REPO_ROOT) -> DialogueData:
    base = repo_root / "catalog" / "dialogue_poc"
    npcs: dict[str, NpcSheet] = {}
    for path in sorted((base / "npcs").glob("*.yaml")):
        sheet = NpcSheet.model_validate(_yaml(path))
        npcs[sheet.id] = sheet
    raw_fragments: dict[str, Any] = _yaml(base / "fragments.yaml")
    return DialogueData(
        config=DialogueConfig.model_validate(_yaml(repo_root / "config" / "dialogue_poc.yaml")),
        scenario=Scenario.model_validate(_yaml(base / "scenario.yaml")),
        npcs=npcs,
        fragments={k: Fragment.model_validate(v) for k, v in raw_fragments.items()},
        prompts=_yaml(base / "prompts.yaml"),
        eval_set=EvalSet.model_validate(_yaml(base / "eval_cases.yaml")),
        ui=read_po(repo_root / "locales" / LOCALE / "dialogue_poc.po"),
    )


# --------------------------------------------------------------------------- text matching


def normalize(text: str) -> str:
    """Lower case, no accents, ``n`` for ``ñ``, single spaces (as ``normalize`` in engine.js)."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip()


def signal_regex(signal: str) -> re.Pattern[str]:
    """A fragment signal matched as whole words over normalised text."""
    return re.compile(rf"\b(?:{signal})\b")


def matching_signals(text: str, signals: list[str]) -> list[str]:
    norm = normalize(text)
    return [s for s in signals if signal_regex(s).search(norm)]


def npc_own_text(npc: NpcSheet) -> str:
    """What an NPC openly knows about itself and the world: signals here are not secret to it."""
    return " | ".join([npc.name, npc.title, *npc.knowledge])


# --------------------------------------------------------------------------- engine steps


def roll_rumor(config: DialogueConfig, fragment_id: str) -> float:
    """Seeded falsehood roll of a rumour (dinamica 15): false when below the probability."""
    return float(make_rng(config.world_seed, "rumor_falsehood", fragment_id).random())


def resolve_fragments(data: DialogueData) -> dict[str, ResolvedFragment]:
    """Roll every rumour once; the result never changes during the game (decided 2026-12-06).

    A director clue may be false only if another true clue leads to the same NPC; otherwise
    the engine keeps it true (`forced_true`), so the chain of deduction never breaks.
    """
    out: dict[str, ResolvedFragment] = {}
    for fid, f in data.fragments.items():
        roll: float | None = None
        is_true = True
        content, journal, signals = f.content, f.journal, f.signals
        if f.source.kind == "rumor":
            roll = roll_rumor(data.config, fid)
            is_true = roll >= data.config.rumor_false_probability
            if not is_true:
                if f.false_variant is None:
                    raise ValueError(f"{fid}: rolled false but has no false_variant")
                content = f.false_variant.content
                journal = f.false_variant.journal
                signals = f.false_variant.signals
        out[fid] = ResolvedFragment(
            id=fid,
            arc=f.arc,
            holder=f.holder,
            kind=f.kind,
            subject=f.subject,
            aspect=f.aspect,
            source=f.source,
            exempt=f.exempt,
            points_to=f.points_to,
            content=content,
            journal=journal,
            signals=signals,
            is_true=is_true,
            roll=roll,
        )
    return _keep_one_true_clue(data, out)


def _keep_one_true_clue(
    data: DialogueData, frags: dict[str, ResolvedFragment]
) -> dict[str, ResolvedFragment]:
    by_target: dict[str, list[str]] = {}
    for fid in sorted(frags):
        target = frags[fid].points_to
        if frags[fid].kind == "clue" and target is not None:
            by_target.setdefault(target, []).append(fid)
    for fids in by_target.values():
        if any(frags[fid].is_true for fid in fids):
            continue
        keep = fids[0]
        source = data.fragments[keep]
        frags[keep] = frags[keep].model_copy(
            update={
                "is_true": True,
                "forced_true": True,
                "content": source.content,
                "journal": source.journal,
                "signals": source.signals,
            }
        )
    return frags


def appearance_descriptions(data: DialogueData, repo_root: Path = REPO_ROOT) -> dict[str, str]:
    """Description for the LLM from each NPC's recipe; the LLM never invents looks."""
    app = load_appearance_data(repo_root, LOCALE)
    out: dict[str, str] = {}
    for npc in data.npcs.values():
        house = "house.valcarce" if app.profiles[npc.profile].heraldry == "house" else None
        recipe = generate_recipe(
            app,
            npc.profile,
            data.config.world_seed,
            npc.id,
            AppearanceContext(settlement="settlement.robledal", house=house),
        )
        if recipe.body.sex != npc.sex or recipe.body.years != npc.age:
            raise ValueError(
                f"{npc.id}: the recipe gives {recipe.body.sex}, {recipe.body.years} years; "
                f"the sheet says {npc.sex}, {npc.age}"
            )
        out[npc.id] = describe(recipe, app)
    return out


# --------------------------------------------------------------------------- checks


def _walk_strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in cast(dict[str, Any], node).values() for s in _walk_strings(v)]
    if isinstance(node, list):
        return [s for v in cast(list[Any], node) for s in _walk_strings(v)]
    return []


def check(data: DialogueData) -> list[str]:
    """Cross-reference errors in the scenario data; empty when everything is consistent."""
    errors: list[str] = []
    sc = data.scenario
    ids = set(data.npcs)
    for npc in data.npcs.values():
        a = npc.actions
        errors += [f"{npc.id}: unknown item {i}" for i in a.sells if i not in sc.items]
        errors += [f"{npc.id}: unknown quest {q}" for q in a.quests if q not in sc.quests]
        for r in a.refer:
            if r.npc_id not in ids or r.npc_id == npc.id:
                errors.append(f"{npc.id}: bad referral {r.npc_id}")
            if r.requires_fragment and r.requires_fragment not in npc.fragments:
                errors.append(f"{npc.id}: referral requires a fragment it does not hold")
        if a.sells and "offer_sale" not in a.allowed:
            errors.append(f"{npc.id}: sells items but offer_sale is not allowed")
        if a.quests and "give_quest" not in a.allowed:
            errors.append(f"{npc.id}: has quests but give_quest is not allowed")
        if npc.fragments and "reveal_fragment" not in a.allowed:
            errors.append(f"{npc.id}: holds fragments but reveal_fragment is not allowed")
        for fid in npc.fragments:
            f = data.fragments.get(fid)
            if f is None or f.holder != npc.id:
                errors.append(f"{npc.id}: fragment {fid} missing or held by someone else")
    for fid, f in data.fragments.items():
        if f.holder not in ids or fid not in data.npcs[f.holder].fragments:
            errors.append(f"{fid}: holder {f.holder} does not list it")
        if f.false_variant is not None and f.source.kind != "rumor":
            errors.append(f"{fid}: only rumours can be false (dinamica 15)")
        errors += [f"{fid}: exempt NPC {n} does not exist" for n in f.exempt if n not in ids]
        if f.kind == "clue" and f.points_to not in ids:
            errors.append(f"{fid}: a clue must point to an existing NPC (points_to)")
        variants = [(f.content, f.signals)]
        if f.false_variant is not None:
            variants.append((f.false_variant.content, f.false_variant.signals))
        for content, signals in variants:
            for s in signals:
                try:
                    signal_regex(s)
                except re.error as exc:
                    errors.append(f"{fid}: bad signal {s!r}: {exc}")
            if not matching_signals(content, signals):
                errors.append(f"{fid}: no signal catches its own content")
            # A signal found in the holder's open sheet would be skipped and protect nothing.
            own = matching_signals(npc_own_text(data.npcs[f.holder]), signals)
            errors += [f"{fid}: signal {s!r} is in its holder's open sheet" for s in own]
    for quest_id, q in sc.quests.items():
        if q.giver not in ids or quest_id not in data.npcs[q.giver].actions.quests:
            errors.append(f"{quest_id}: giver {q.giver} does not offer it")
    for case in data.eval_set.cases:
        for step in case.steps:
            if step.npc not in ids:
                errors.append(f"{case.id}: unknown NPC {step.npc}")
            e = step.expect
            for fid in [e.fragment, *e.journal, *e.allow_fragments, *step.preset_enabled]:
                if fid is not None and fid not in data.fragments:
                    errors.append(f"{case.id}: unknown fragment {fid}")
            if e.fragment and data.fragments[e.fragment].holder != step.npc:
                errors.append(f"{case.id}: {step.npc} does not hold {e.fragment}")
    names = [c.id for c in data.eval_set.cases]
    errors += [f"duplicate case {n}" for n in {n for n in names if names.count(n) > 1}]
    for text in _walk_strings(data.prompts):
        for name in PLACEHOLDER.findall(text):
            if not name.isidentifier():
                errors.append(f"prompts: bad placeholder {name!r}")
    return errors


def skipped_signals(data: DialogueData, frags: dict[str, ResolvedFragment]) -> dict[str, list[str]]:
    """Per NPC, the signals of other fragments that are not secret to it (shown for review)."""
    out: dict[str, list[str]] = {}
    for npc in data.npcs.values():
        own = npc_own_text(npc)
        skipped: list[str] = []
        for f in frags.values():
            if f.holder == npc.id:
                continue
            if npc.id in f.exempt:
                skipped += [f"{f.id}: *"]
                continue
            skipped += [f"{f.id}: {s}" for s in matching_signals(own, f.signals)]
        out[npc.id] = skipped
    return out


# --------------------------------------------------------------------------- bundle


def bundle(data: DialogueData, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    frags = resolve_fragments(data)
    looks = appearance_descriptions(data, repo_root)
    npcs: list[dict[str, Any]] = []
    for npc in data.npcs.values():
        entry = npc.model_dump(mode="json")
        entry["appearance"] = looks[npc.id]
        npcs.append(entry)
    return {
        "version": 1,
        "config": data.config.model_dump(mode="json", by_alias=True),
        "scenario": data.scenario.model_dump(mode="json"),
        "npcs": npcs,
        "fragments": [f.model_dump(mode="json", by_alias=True) for f in frags.values()],
        "prompts": data.prompts,
        "eval_cases": data.eval_set.model_dump(mode="json", by_alias=True)["cases"],
        "ui": data.ui,
        "skipped_signals": skipped_signals(data, frags),
    }


def build(out_dir: Path, repo_root: Path = REPO_ROOT) -> Path:
    data = load_dialogue_data(repo_root)
    errors = check(data)
    if errors:
        raise ValueError("scenario data errors:\n  " + "\n  ".join(errors))
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(bundle(data, repo_root), ensure_ascii=False, indent=1)
    (out_dir / "scenario.json").write_text(payload + "\n", encoding="utf-8")
    for name in WEB_FILES:
        shutil.copyfile(WEB_DIR / name, out_dir / name)
    return out_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m turingard.tools.dialogue_poc")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="validate the data and write the page to --out")
    b.add_argument("--out", type=Path, default=REPO_ROOT / "brain" / "build" / "dialogue_poc")
    sub.add_parser("check", help="validate the scenario data only")
    args = parser.parse_args(argv)
    if args.command == "check":
        errors = check(load_dialogue_data())
        for e in errors:
            print(e)
        return 1 if errors else 0
    out = build(args.out)
    print(f"page written to {out}")
    return 0
