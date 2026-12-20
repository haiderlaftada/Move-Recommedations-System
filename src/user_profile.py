"""
Turn a user's interaction history into a preference profile:
how much they like each genre, actor and director.

For every interaction:
    effective weight = INTERACTION_WEIGHTS[type] * 0.5 ** (age_days / half_life)
Every genre / actor / director of that movie collects the effective weight.
Totals are divided by (sum of |effective weights| + PROFILE_SMOOTHING), so
scores sit between -1 and 1 and one interaction alone cannot reach 1.
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd

from src import config
from src.interactions import Interaction


@dataclass
class UserProfile:
    genres: dict[str, float] = field(default_factory=dict)
    cast: dict[str, float] = field(default_factory=dict)
    director: dict[str, float] = field(default_factory=dict)
    # movie_id -> summed effective weight (positive = liked, negative = disliked)
    movie_weights: dict[int, float] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not (self.genres or self.cast or self.director or self.movie_weights)

    def top(self, feature: str, n: int = 3) -> list[str]:
        """Names with the highest positive score, e.g. top('genres')."""
        scores = getattr(self, feature)
        return [k for k, v in sorted(scores.items(), key=lambda kv: -kv[1])[:n] if v > 0]


def effective_weight(interaction: Interaction, now: float) -> float:
    """Interaction weight, halved every RECENCY_HALF_LIFE_DAYS days."""
    base = config.INTERACTION_WEIGHTS.get(interaction.interaction_type, 0.0)
    age_days = max(0.0, now - interaction.created_at) / 86400
    return base * 0.5 ** (age_days / config.RECENCY_HALF_LIFE_DAYS)


def build_profile(
    history: list[Interaction],
    movies: pd.DataFrame,
    selected_genres: list[str] | None = None,
    now: float | None = None,
) -> UserProfile:
    """Build the profile; `movies` needs movie_id, genres, cast, director."""
    now = time.time() if now is None else now
    by_id = movies.drop_duplicates("movie_id").set_index("movie_id")

    totals: dict[str, dict[str, float]] = {f: defaultdict(float) for f in ("genres", "cast", "director")}
    movie_weights: dict[int, float] = defaultdict(float)
    total_abs = 0.0

    for genre in selected_genres or []:
        totals["genres"][genre] += config.SELECTED_GENRE_WEIGHT
        total_abs += config.SELECTED_GENRE_WEIGHT

    for interaction in history:
        if interaction.movie_id not in by_id.index:
            continue  # movie no longer in the dataset: ignore safely
        w = effective_weight(interaction, now)
        movie = by_id.loc[interaction.movie_id]
        movie_weights[interaction.movie_id] += w
        total_abs += abs(w)
        for genre in movie["genres"]:
            totals["genres"][genre] += w
        for actor in movie["cast"]:
            totals["cast"][actor] += w
        if movie["director"]:
            totals["director"][movie["director"]] += w

    scale = total_abs + config.PROFILE_SMOOTHING
    return UserProfile(
        genres={k: v / scale for k, v in totals["genres"].items()},
        cast={k: v / scale for k, v in totals["cast"].items()},
        director={k: v / scale for k, v in totals["director"].items()},
        movie_weights=dict(movie_weights),
    )
