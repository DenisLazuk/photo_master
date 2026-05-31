"""Perceptual-hash based near-duplicate detection and best-copy scoring."""

from __future__ import annotations

from dataclasses import dataclass

import imagehash
from PIL import Image


def phash(image: Image.Image) -> str:
    """Return the perceptual hash of an image as a hex string."""
    return str(imagehash.phash(image))


def hamming(a: str, b: str) -> int:
    """Hamming distance between two hex perceptual hashes."""
    return imagehash.hex_to_hash(a) - imagehash.hex_to_hash(b)


@dataclass
class DupCandidate:
    asset_id: str
    phash: str
    width: int
    height: int
    file_size: int
    blur_var: float


def group_duplicates(
    candidates: list[DupCandidate], max_distance: int
) -> list[list[DupCandidate]]:
    """Cluster candidates whose hashes are within ``max_distance``.

    Uses a simple union-find over pairwise Hamming distance. Fine for a home
    library; for very large sets a BK-tree would scale better.
    """
    parent = list(range(len(candidates)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        parent[find(i)] = find(j)

    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            if hamming(candidates[i].phash, candidates[j].phash) <= max_distance:
                union(i, j)

    groups: dict[int, list[DupCandidate]] = {}
    for idx, cand in enumerate(candidates):
        groups.setdefault(find(idx), []).append(cand)

    return [g for g in groups.values() if len(g) > 1]


def best_copy(group: list[DupCandidate]) -> DupCandidate:
    """Pick the best copy: highest resolution, then sharpness, then file size."""
    return max(
        group,
        key=lambda c: (c.width * c.height, c.blur_var, c.file_size),
    )
