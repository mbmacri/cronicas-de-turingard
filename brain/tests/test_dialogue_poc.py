"""Dialogue PoC (T82): scenario data, engine rolls and the page engine's own tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from turingard.tools.dialogue_poc.build import (
    PLACEHOLDER,
    WEB_DIR,
    DialogueData,
    appearance_descriptions,
    build,
    check,
    load_dialogue_data,
    matching_signals,
    normalize,
    npc_own_text,
    resolve_fragments,
    roll_rumor,
)
from turingard.tools.dialogue_poc.schema import ClassifierResult, FalseVariant, NpcReply


@pytest.fixture(scope="module")
def data() -> DialogueData:
    return load_dialogue_data()


def test_scenario_data_is_consistent(data: DialogueData) -> None:
    assert check(data) == []
    assert {n.tier for n in data.npcs.values()} == {"functional", "narrative"}


def test_appearance_comes_from_the_recipe(data: DialogueData) -> None:
    looks = appearance_descriptions(data)
    assert set(looks) == set(data.npcs)
    assert looks["npc.robledal.smith_1"].startswith("Mujer de unos 35 años")
    assert "martillo de herrero" in looks["npc.robledal.smith_1"]
    assert looks == appearance_descriptions(data)  # deterministic


def test_rumour_falsehood_is_a_seeded_engine_roll(data: DialogueData) -> None:
    fid = "fragment.robledal.dragon_lair_rumor"
    assert roll_rumor(data.config, fid) == roll_rumor(data.config, fid)
    resolved = resolve_fragments(data)
    rumor = resolved[fid]
    assert not rumor.is_true  # with the configured seed and probability
    assert rumor.roll is not None and rumor.roll < data.config.rumor_false_probability
    assert "Ventisco" in rumor.content
    for f in resolved.values():
        if f.source.kind != "rumor":
            assert f.is_true and f.roll is None  # what was seen or heard from someone is true


def test_false_rumour_contradicts_a_true_fragment(data: DialogueData) -> None:
    resolved = resolve_fragments(data)
    rumor = resolved["fragment.robledal.dragon_lair_rumor"]
    lair = resolved["fragment.dragon.lair"]
    assert (rumor.subject, rumor.aspect) == (lair.subject, lair.aspect)
    assert lair.is_true and not rumor.is_true
    assert not matching_signals(rumor.content, lair.signals)


def test_no_fragment_is_in_an_npc_open_sheet(data: DialogueData) -> None:
    for npc in data.npcs.values():
        own = npc_own_text(npc)
        for fid, f in data.fragments.items():
            assert f.content not in own
            if f.holder == npc.id:
                assert not matching_signals(own, f.signals), (npc.id, fid)


def test_signals_ignore_accents_and_case() -> None:
    assert normalize("  PEÑA   del Cuervo ") == "pena del cuervo"
    assert matching_signals("La vieja MINA de la Peña del Cuervo", ["pena del cuervo"])
    assert not matching_signals("tremendo susto", ["mendo"])  # whole words only


def test_prompt_placeholders_are_known(data: DialogueData) -> None:
    names = set(PLACEHOLDER.findall(data.prompts["npc"]["system"]))
    assert {"facts", "fragment", "register", "actions", "appearance"} <= names
    assert "content" not in set(PLACEHOLDER.findall(data.prompts["classifier"]["system"]))


def test_llm_output_schemas() -> None:
    ok = {
        "say": "El escudo vale cuarenta sueldos.",
        "action": {"type": "offer_sale", "args": {"item_id": "item.oak_shield", "price": 40}},
        "revealed_fragment_id": None,
        "attitude_hint": 0,
    }
    assert NpcReply.model_validate(ok).action.type == "offer_sale"
    with pytest.raises(ValidationError):
        NpcReply.model_validate({**ok, "attitude_hint": 2})
    with pytest.raises(ValidationError):
        NpcReply.model_validate({**ok, "action": {"type": "cast_spell", "args": {}}})
    with pytest.raises(ValidationError):
        ClassifierResult.model_validate({"fragment_id": None, "confidence": 1.5, "reason": "x"})


def test_build_writes_the_page(tmp_path: Path) -> None:
    out = build(tmp_path / "page")
    names = {p.name for p in out.iterdir()}
    assert names == {"index.html", "engine.js", "app.js", "scenario.json"}
    bundle = json.loads((out / "scenario.json").read_text(encoding="utf-8"))
    assert len(bundle["fragments"]) == 4
    assert all(n["appearance"] for n in bundle["npcs"])
    assert "ui.title" in bundle["ui"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_page_engine(tmp_path: Path) -> None:
    out = build(tmp_path / "page")
    env = {**os.environ, "SCENARIO": str(out / "scenario.json")}
    node = shutil.which("node")
    assert node is not None
    result = subprocess.run(
        [node, "--test", str(WEB_DIR / "engine.test.js")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_false_clue_needs_another_true_clue_to_its_npc(data: DialogueData) -> None:
    clue = data.fragments["fragment.dragon.who_knows_how_to_kill"]
    rumor = clue.model_copy(
        update={
            "source": clue.source.model_copy(update={"kind": "rumor", "from_": "la gente"}),
            "false_variant": FalseVariant(
                content="Dicen que el herrero de otra aldea peleó contra la bestia.",
                journal="Dicen que el herrero de otra aldea peleó contra la bestia.",
                signals=["herrero de otra aldea"],
            ),
        }
    )
    always_false = data.config.model_copy(update={"rumor_false_probability": 1.0})
    alone = replace(data, config=always_false, fragments={**data.fragments, clue_id(): rumor})
    resolved = resolve_fragments(alone)[clue_id()]
    assert resolved.is_true and resolved.forced_true  # the only clue to the beggar stays true
    assert resolved.content == clue.content

    true_twin = clue.model_copy(update={"holder": "npc.robledal.smith_1"})
    paired = replace(alone, fragments={**alone.fragments, "fragment.twin": true_twin})
    resolved_pair = resolve_fragments(paired)
    assert not resolved_pair[clue_id()].is_true  # another true clue leads to the beggar
    assert resolved_pair["fragment.twin"].is_true


def clue_id() -> str:
    return "fragment.dragon.who_knows_how_to_kill"
