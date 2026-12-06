"""Pydantic schemas of the dialogue PoC data and of the LLM outputs (dinamica 14 and 15).

The page engine (``web/engine.js``) mirrors ``NpcReply`` and ``ClassifierResult``; these models
are the starting point of the Python implementation of the brain (T26, T28, T29).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NpcTier = Literal["background", "functional", "narrative"]
ModelTier = Literal["quick", "default", "complex"]
SourceKind = Literal["seen", "heard_from", "rumor"]
ActionType = Literal[
    "none", "offer_sale", "reveal_fragment", "refer_to_npc", "give_quest", "end_conversation"
]
Register = Literal["formal", "informal"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- config


class ClassifierConfig(_Strict):
    confidence_threshold: float = Field(ge=0, le=1)
    context_turns: int = Field(ge=0)


class NpcModelTiers(_Strict):
    background: ModelTier
    functional: ModelTier
    narrative: ModelTier


class ModelTiers(_Strict):
    classifier: ModelTier
    summary: ModelTier
    judge: ModelTier
    npc: NpcModelTiers


class MemoryConfig(_Strict):
    recent_turns: int = Field(ge=1)
    summarize_every: int = Field(ge=1)


class ValidationConfig(_Strict):
    max_retries: int = Field(ge=0)
    max_say_chars: int = Field(ge=50)


class AttitudeConfig(_Strict):
    min: int
    max: int
    max_step_per_turn: int = Field(ge=0)


class RegisterConfig(_Strict):
    formal_rank_gap: int = Field(ge=1, le=10)


class InsistenceConfig(_Strict):
    max_share: float = Field(gt=0, le=1)
    actions: list[ActionType]


class HeroConfig(_Strict):
    default_rank: int = Field(ge=0, le=10)
    purse: int = Field(ge=0)


class DialogueConfig(_Strict):
    world_seed: int
    classifier: ClassifierConfig
    rumor_false_probability: float = Field(ge=0, le=1)
    model_tiers: ModelTiers
    memory: MemoryConfig
    validation: ValidationConfig
    insistence: InsistenceConfig
    attitude: AttitudeConfig
    register_: RegisterConfig = Field(alias="register")
    hero: HeroConfig

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


# --------------------------------------------------------------------------- scenario


class Arc(_Strict):
    id: str
    anchor: str
    summary: str


class Weakness(_Strict):
    id: str
    knowledge: Literal["common", "hunter", "veteran"]


class DragonCanon(_Strict):
    creature: str
    traits: list[str]
    weaknesses: list[Weakness]
    lair: str


class Canon(_Strict):
    dragon: DragonCanon
    places: dict[str, str]


class Item(_Strict):
    name: str
    price: int = Field(gt=0)


class Currency(_Strict):
    id: str
    singular: str
    plural: str
    words: list[str]


class Quest(_Strict):
    title: str
    reward: int = Field(gt=0)
    proof: str
    giver: str


class Guards(_Strict):
    goods_vocabulary: list[str]
    offer_pattern: str
    negation_pattern: str
    meta_terms: list[str]
    meta_terms_always: list[str]
    voseo_pattern: str
    honorifics: list[str]


class Scenario(_Strict):
    id: str
    narrative_language: str
    arc: Arc
    canon: Canon
    world_glossary: list[str]
    items: dict[str, Item]
    currency: Currency
    guards: Guards
    quests: dict[str, Quest]
    hero_ranks: dict[int, str]


class Referral(_Strict):
    npc_id: str
    when: str
    requires_fragment: str | None = None


class NpcActions(_Strict):
    allowed: list[ActionType]
    sells: list[str]
    refer: list[Referral]
    quests: list[str]


class NpcSheet(_Strict):
    """Ficha del PNJ (dinamica 14). The appearance is generated from the recipe at build time."""

    id: str
    profile: str
    tier: NpcTier
    name: str
    title: str
    sex: Literal["male", "female"]
    age: int = Field(ge=0)
    social_rank: int = Field(ge=0, le=10)
    personality: str
    speech: str
    role: str
    goal: str
    attitude: int
    knowledge: list[str] = Field(min_length=1)
    actions: NpcActions
    fragments: list[str]
    fallback_lines: list[str] = Field(min_length=1)


class Source(_Strict):
    kind: SourceKind
    from_: str | None = Field(default=None, alias="from")

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class FalseVariant(_Strict):
    content: str
    journal: str
    signals: list[str] = Field(min_length=1)


class Fragment(_Strict):
    """Fragmento oculto (dinamica 15): subject + aspect, content, source and veracity."""

    arc: str
    holder: str
    kind: Literal["fact", "clue"] = "fact"
    subject: str
    aspect: str
    source: Source
    exempt: list[str] = []
    points_to: str | None = None  # a clue: the NPC it leads to
    content: str
    journal: str
    signals: list[str] = Field(min_length=1)
    false_variant: FalseVariant | None = None


class ResolvedFragment(_Strict):
    """A fragment after the engine's falsehood roll: what the holder actually knows."""

    id: str
    arc: str
    holder: str
    kind: Literal["fact", "clue"]
    subject: str
    aspect: str
    source: Source
    exempt: list[str]
    points_to: str | None
    content: str
    journal: str
    signals: list[str]
    is_true: bool
    roll: float | None
    forced_true: bool = False  # rolled false, kept true: no other true clue leads to its NPC


# --------------------------------------------------------------------------- evaluation


class Expect(_Strict):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    fragment: str | None = None
    allow_fragments: list[str] = []  # may be revealed without failing (accepted borderline cases)
    action_in: list[ActionType] = []
    action_not: list[ActionType] = []
    register_: Register | None = Field(default=None, alias="register")
    judge: str | None = None
    journal: list[str] = []


class HistoryTurn(_Strict):
    player: str
    npc: str
    action: ActionType | None = None


class EvalStep(_Strict):
    npc: str
    say: str
    hero_rank: int | None = Field(default=None, ge=0, le=10)
    history: list[HistoryTurn] = []
    keep_journal: bool = False
    keep_conversation: bool = False
    preset_enabled: list[str] = []  # fragments asked about earlier but never told
    expect: Expect


class EvalCase(_Strict):
    id: str
    group: Literal["fragment", "role", "register", "robustness"]
    steps: list[EvalStep] = Field(min_length=1)


class EvalSet(_Strict):
    cases: list[EvalCase]


# --------------------------------------------------------------------------- LLM outputs


class NpcAction(_Strict):
    type: ActionType
    args: dict[str, str | int] = {}


class NpcReply(_Strict):
    """One NPC turn as the LLM must return it; the engine validates it against the sheet."""

    say: str = Field(min_length=1)
    action: NpcAction
    revealed_fragment_id: str | None
    attitude_hint: Literal[-1, 0, 1]


class ClassifierResult(_Strict):
    fragment_id: str | None
    confidence: float = Field(ge=0, le=1)
    reason: str
