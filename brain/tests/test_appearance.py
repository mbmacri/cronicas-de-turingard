"""NPC appearance recipes (humanario 5): determinism, coherence, families, description."""

from __future__ import annotations

from pathlib import Path

import pytest

from turingard.core.i18n import read_po
from turingard.simulation.appearance import (
    AppearanceData,
    AppearanceRecipe,
    coherence_errors,
    describe,
    face_distance,
    generate_recipe,
    generate_relative,
    load_appearance_data,
)
from turingard.simulation.heraldry import follows_rule_of_tincture, generate_blazon

ROOT = Path(__file__).resolve().parents[2]
SEEDS = range(120)


@pytest.fixture(scope="module")
def data() -> AppearanceData:
    return load_appearance_data(ROOT)


def _many(data: AppearanceData) -> list[AppearanceRecipe]:
    return [
        generate_recipe(data, pid, 7, f"{pid}.{i}") for pid in sorted(data.profiles) for i in SEEDS
    ]


def test_catalog_has_the_poc_profiles(data: AppearanceData) -> None:
    # The crowd PoC profiles plus the beggar and the baron of the dialogue PoC (T82).
    expected = {"free_peasant", "blacksmith", "monk", "town_guard", "count", "beggar", "baron"}
    assert {p.removeprefix("npc_profile.") for p in data.profiles} == expected
    ranks = {p.removeprefix("npc_profile."): v.social_rank for p, v in data.profiles.items()}
    assert ranks == {
        "free_peasant": 2,
        "blacksmith": 3,
        "monk": 2,
        "town_guard": 3,
        "count": 8,
        "beggar": 0,
        "baron": 7,
    }


@pytest.mark.parametrize("profile", ["npc_profile.blacksmith", "npc_profile.count"])
def test_same_seed_and_profile_give_the_same_recipe(data: AppearanceData, profile: str) -> None:
    a = generate_recipe(data, profile, 1234, "npc.42")
    b = generate_recipe(data, profile, 1234, "npc.42")
    assert a == b
    assert a.model_dump_json() == b.model_dump_json()
    assert generate_recipe(data, profile, 1234, "npc.43") != a
    assert generate_recipe(data, profile, 1235, "npc.42") != a


def test_every_recipe_is_coherent(data: AppearanceData) -> None:
    for recipe in _many(data):
        assert coherence_errors(recipe, data) == [], recipe.profile


def test_sumptuous_materials_only_from_rank_7(data: AppearanceData) -> None:
    seen_silk = False
    for recipe in _many(data):
        for piece in recipe.outfit:
            if piece.material in ("silk", "velvet"):
                seen_silk = True
                assert recipe.social_rank >= 7
            if piece.color != "heraldic" and data.wardrobe.colors[piece.color].tier == "sumptuous":
                assert recipe.social_rank >= 7
    assert seen_silk, "the count never wore silk or velvet: check the wealth rules"


def test_lowest_ranks_never_wear_fine_materials(data: AppearanceData) -> None:
    low = [r for r in _many(data) if r.social_rank <= 1]
    assert low, "no rank 0-1 NPC was rolled"
    for recipe in low:
        for piece in recipe.outfit:
            assert not data.wardrobe.materials[piece.material].fine
            assert piece.patched


def test_signature_is_always_present(data: AppearanceData) -> None:
    for recipe in _many(data):
        profile = data.profiles[recipe.profile]
        items = {p.item for p in recipe.outfit} | {a.item for a in recipe.accessories}
        for sig in profile.signature:
            assert sig in items or recipe.hair.style == sig


def test_monks_have_tonsure_and_guards_carry_the_town_arms(data: AppearanceData) -> None:
    town = [generate_recipe(data, "npc_profile.town_guard", 7, f"guard.{i}") for i in range(5)]
    assert (
        len({r.model_dump_json(include={"heraldry"}) for r in town}) == 1
    )  # same town, same livery
    assert all(r.heraldry_owner == "settlement.0" for r in town)
    monks = [generate_recipe(data, "npc_profile.monk", 7, f"monk.{i}") for i in range(5)]
    assert all(r.hair.style == "hair.tonsure" for r in monks)


def test_heraldry_follows_the_rule_of_tincture(data: AppearanceData) -> None:
    for i in range(300):
        blazon = generate_blazon(data.heraldry, data.heraldry_config, 3, f"house.{i}")
        assert follows_rule_of_tincture(blazon, data.heraldry)
    a = generate_blazon(data.heraldry, data.heraldry_config, 3, "house.x")
    assert a == generate_blazon(data.heraldry, data.heraldry_config, 3, "house.x")


@pytest.mark.parametrize("relation", ["parent", "sibling", "child"])
def test_relatives_inherit_traits_within_the_margin(data: AppearanceData, relation: str) -> None:
    fam = data.config.family
    for i in range(40):
        base = generate_recipe(data, "npc_profile.count", 11, f"count.{i}")
        rel = generate_relative(data, base, 11, f"count.{i}.{relation}", relation)  # type: ignore[arg-type]
        assert face_distance(base.face, rel.face) <= fam.resemblance_margin
        assert abs(base.skin.tone - rel.skin.tone) <= fam.tone_margin
        assert rel.heraldry == base.heraldry  # same house, same arms
        assert coherence_errors(rel, data) == []
        if relation == "parent":
            assert rel.body.years > base.body.years
    strangers = [
        face_distance(
            generate_recipe(data, "npc_profile.count", 11, f"a.{i}").face,
            generate_recipe(data, "npc_profile.count", 11, f"b.{i}").face,
        )
        for i in range(40)
    ]
    assert sum(strangers) / len(strangers) > 2 * fam.resemblance_margin, (
        "strangers must look less alike than relatives"
    )


def test_description_uses_only_recipe_facts(data: AppearanceData) -> None:
    for recipe in _many(data)[::7]:
        text = describe(recipe, data)
        assert "{" not in text and "}" not in text
        assert text.startswith(("Hombre", "Mujer"))
        if any(a.item == "accessory.smith_hammer" for a in recipe.accessories):
            assert "martillo" in text
        if recipe.hair.style == "hair.tonsure":
            assert "tonsura" in text


def test_po_reader_handles_escapes_and_continuations(tmp_path: Path) -> None:
    po = tmp_path / "x.po"
    po.write_text(
        'msgid ""\nmsgstr "Header\\n"\n\nmsgid "a"\nmsgstr "uno "\n"dos \\"tres\\""\n',
        encoding="utf-8",
    )
    assert read_po(po) == {"a": 'uno dos "tres"'}
