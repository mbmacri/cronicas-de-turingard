"""Tests for deterministic seed derivation."""

from hypothesis import given
from hypothesis import strategies as st

from turingard.core.rng import MASK64, derive_seed, make_rng

keys = st.lists(st.one_of(st.integers(-(2**63), 2**63 - 1), st.text(max_size=20)), max_size=4)


def test_known_values_never_change() -> None:
    # Golden values: if this fails, every existing world would change. Do not update
    # them without bumping the generator version.
    assert derive_seed(42) == GOLDEN_EMPTY
    assert derive_seed(42, "terrain", 3, -7) == GOLDEN_TERRAIN


@given(st.integers(0, MASK64), keys)
def test_same_input_same_seed(world_seed: int, ks: list[int | str]) -> None:
    assert derive_seed(world_seed, *ks) == derive_seed(world_seed, *ks)


@given(st.integers(0, MASK64), keys)
def test_seed_is_64_bit(world_seed: int, ks: list[int | str]) -> None:
    assert 0 <= derive_seed(world_seed, *ks) <= MASK64


def test_int_and_str_keys_differ() -> None:
    assert derive_seed(7, 1) != derive_seed(7, "1")


def test_key_order_matters() -> None:
    assert derive_seed(7, 1, 2) != derive_seed(7, 2, 1)


def test_neighbor_chunks_differ() -> None:
    seeds = {derive_seed(7, "terrain", x, z) for x in range(-8, 8) for z in range(-8, 8)}
    assert len(seeds) == 256


def test_make_rng_is_reproducible() -> None:
    a = make_rng(99, "biome", 0, 0).random(5)
    b = make_rng(99, "biome", 0, 0).random(5)
    assert (a == b).all()


GOLDEN_EMPTY = 13679457532755275413
GOLDEN_TERRAIN = 15794408060183997584
