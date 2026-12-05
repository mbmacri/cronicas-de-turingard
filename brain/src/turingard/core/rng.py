"""Deterministic randomness for the whole game.

Every random decision in Turingard must come from a generator created here, seeded from
the world seed plus stable keys (chunk coordinates, generation stage, entity id...).

Rules:
- Never use Python's built-in ``hash()``: it is randomized between runs.
- Never use the ``random`` module or an unseeded NumPy generator.
- The same world seed and keys must give the same result on every platform and run.
"""

from __future__ import annotations

import hashlib

import numpy as np

MASK64 = (1 << 64) - 1

# Type tags keep int and str keys apart, so derive_seed(s, 1) != derive_seed(s, "1").
_INT_TAG = 0x1D8E4E27C47D124F
_STR_TAG = 0x2A6B0F3C9E1D5B87

Key = int | str


def splitmix64(value: int) -> int:
    """Mix a 64-bit integer into a well-distributed 64-bit integer (SplitMix64 finalizer)."""
    z = (value + 0x9E3779B97F4A7C15) & MASK64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    return z ^ (z >> 31)


def _key_to_int(key: Key) -> int:
    if isinstance(key, bool):
        raise TypeError("bool keys are ambiguous; use int or str")
    if isinstance(key, int):
        return (key & MASK64) ^ _INT_TAG
    digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "little") ^ _STR_TAG


def derive_seed(world_seed: int, *keys: Key) -> int:
    """Derive a 64-bit seed from the world seed and an ordered list of stable keys.

    Example: ``derive_seed(world_seed, "terrain", chunk_x, chunk_z)``.
    Key order matters.
    """
    state = splitmix64(world_seed & MASK64)
    for key in keys:
        state = splitmix64(state ^ _key_to_int(key))
    return state


def make_rng(world_seed: int, *keys: Key) -> np.random.Generator:
    """Create a NumPy generator seeded from the world seed and stable keys."""
    return np.random.Generator(np.random.PCG64(derive_seed(world_seed, *keys)))
