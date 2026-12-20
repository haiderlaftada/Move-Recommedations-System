"""
Recommendation logic. No Streamlit and no database code in here: every
function takes plain data (movie table, similarity matrix, profile) and
returns row positions in the movie table, so it is easy to test.

  similar_movies()          - the original content-based engine
  popular_movies()          - weighted-rating ranking (cold start, "Popular")
  interest_based_movies()   - only the user's genre / actor / director taste
  recommend_for_user()      - the hybrid engine:

      final = 0.45 * content + 0.35 * preference + 0.20 * interaction
      (each component min-max normalized to 0..1 over the candidates)
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from src import config
from src.interactions import Interaction
from src.user_profile import UserProfile, effective_weight


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def positions_by_id(movies: pd.DataFrame) -> dict[int, int]:
    """movie_id -> row position (first row if a movie_id appears twice)."""
    ids = movies["movie_id"].to_numpy()
    positions: dict[int, int] = {}
    for pos, movie_id in enumerate(ids):
        positions.setdefault(int(movie_id), pos)
    return positions


def candidate_mask(movies: pd.DataFrame, exclude_ids: set[int]) -> np.ndarray:
    """True for rows that may be recommended: not excluded, not a duplicate."""
    ids = movies["movie_id"]
    return (~ids.isin(exclude_ids) & ~ids.duplicated()).to_numpy(dtype=bool, copy=True)


def normalize(scores: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Min-max scale to 0..1 using only candidate rows; all-equal -> zeros."""
    out = np.zeros(len(scores))
    if not mask.any():
        return out
    lo, hi = scores[mask].min(), scores[mask].max()
    if hi - lo < 1e-12:
        return out
    out[mask] = (scores[mask] - lo) / (hi - lo)
    return out


def weighted_rating(movies: pd.DataFrame) -> np.ndarray:
    """IMDB formula: blends a movie's rating with the average by vote count."""
    rating = movies["vote_average"].fillna(0).to_numpy(dtype=float)
    votes = movies["vote_count"].fillna(0).to_numpy(dtype=float)
    min_votes = np.quantile(votes, config.POPULARITY_MIN_VOTES_QUANTILE) if len(votes) else 0
    if min_votes <= 0:
        return rating
    mean = rating.mean()
    return votes / (votes + min_votes) * rating + min_votes / (votes + min_votes) * mean


def _rank(scores: np.ndarray, mask: np.ndarray, tiebreak: np.ndarray) -> np.ndarray:
    """Candidate positions, best score first; ties broken by `tiebreak`."""
    order = np.lexsort((-tiebreak, -scores))
    return order[mask[order]]


def _pick_diverse(
    ranked: np.ndarray, scores: np.ndarray, similarity: np.ndarray, n: int
) -> list[int]:
    """
    Diversity re-ranking (a simple form of Maximal Marginal Relevance):
    repeatedly take the candidate with the best
        score * (1 - DIVERSITY_PENALTY * similarity to the closest movie taken)
    so a near-copy of a chosen movie loses up to 30% of its score, but a
    relevant movie is never pushed below an irrelevant one.
    """
    pool = list(ranked[: config.DIVERSITY_POOL_SIZE])
    chosen: list[int] = []
    while pool and len(chosen) < n:
        if chosen:
            closeness = similarity[np.ix_(pool, chosen)].max(axis=1)
            values = scores[pool] * (1 - config.DIVERSITY_PENALTY * closeness)
            best = int(np.argmax(values))  # argmax keeps the earlier one on ties
        else:
            best = 0
        chosen.append(int(pool.pop(best)))
    return chosen


# ---------------------------------------------------------------------------
# 1. Content-based (the original engine)
# ---------------------------------------------------------------------------
def similar_movies(
    movies: pd.DataFrame,
    similarity: np.ndarray,
    index: int,
    n: int = config.NUM_RECOMMENDATIONS,
    exclude_ids: set[int] | None = None,
) -> list[int]:
    """The n movies most similar to the movie at row `index`."""
    mask = candidate_mask(movies, exclude_ids or set())
    mask[index] = False
    mask &= (movies["movie_id"] != movies["movie_id"].iat[index]).to_numpy()
    order = np.argsort(-similarity[index], kind="stable")
    return [int(i) for i in order[mask[order]][:n]]


# ---------------------------------------------------------------------------
# 2. Popular movies (cold start)
# ---------------------------------------------------------------------------
def popular_movies(
    movies: pd.DataFrame,
    n: int = config.NUM_RECOMMENDATIONS,
    exclude_ids: set[int] | None = None,
    genres: list[str] | None = None,
) -> list[int]:
    """Best weighted-rating movies, preferring the given genres if any."""
    mask = candidate_mask(movies, exclude_ids or set())
    rating = weighted_rating(movies)
    popularity = movies["popularity"].to_numpy(dtype=float)
    result: list[int] = []
    if genres:
        wanted = set(genres)
        in_genre = movies["genres"].apply(lambda gs: bool(wanted & set(gs))).to_numpy()
        result = [int(i) for i in _rank(rating, mask & in_genre, popularity)[:n]]
    if len(result) < n:  # top up from all genres
        mask[result] = False
        result += [int(i) for i in _rank(rating, mask, popularity)[: n - len(result)]]
    return result


# ---------------------------------------------------------------------------
# 3. Score components
# ---------------------------------------------------------------------------
def _mean_score(names: list[str], scores: dict[str, float]) -> float:
    return sum(scores.get(x, 0.0) for x in names) / len(names) if names else 0.0


def preference_scores(movies: pd.DataFrame, profile: UserProfile) -> np.ndarray:
    """How well each movie's genres, cast and director match the profile."""
    w = config.PROFILE_FEATURE_WEIGHTS
    return np.array([
        w["genres"] * _mean_score(genres, profile.genres)
        + w["cast"] * _mean_score(cast, profile.cast)
        + w["director"] * profile.director.get(director, 0.0)
        for genres, cast, director in zip(movies["genres"], movies["cast"], movies["director"])
    ])


def _weighted_similarity(
    similarity: np.ndarray, weights: dict[int, float], pos: dict[int, int], n_rows: int
) -> np.ndarray:
    """sum(w_i * similarity[movie_i]) / sum(|w_i|) over the given movies."""
    rows = [(pos[m], w) for m, w in weights.items() if m in pos and w != 0]
    if not rows:
        return np.zeros(n_rows)
    idx = [r for r, _ in rows]
    w = np.array([w for _, w in rows])
    return w @ similarity[idx] / np.abs(w).sum()


def content_scores(
    movies: pd.DataFrame, similarity: np.ndarray, profile: UserProfile
) -> np.ndarray:
    """Similarity to every movie the user liked overall (long-term taste)."""
    liked = {m: w for m, w in profile.movie_weights.items() if w > 0}
    return _weighted_similarity(similarity, liked, positions_by_id(movies), len(movies))


def interaction_scores(
    movies: pd.DataFrame,
    similarity: np.ndarray,
    history: list[Interaction],
    now: float | None = None,
) -> np.ndarray:
    """
    Similarity to the newest RECENT_INTERACTIONS events, signed: movies like a
    recent dislike score negative, movies like a recent like score positive.
    """
    now = time.time() if now is None else now
    weights: dict[int, float] = {}
    for interaction in history[: config.RECENT_INTERACTIONS]:
        weights[interaction.movie_id] = weights.get(interaction.movie_id, 0.0) + effective_weight(
            interaction, now
        )
    return _weighted_similarity(similarity, weights, positions_by_id(movies), len(movies))


# ---------------------------------------------------------------------------
# 4. Hybrid engine
# ---------------------------------------------------------------------------
def hybrid_scores(
    movies: pd.DataFrame,
    similarity: np.ndarray,
    profile: UserProfile,
    history: list[Interaction],
    mask: np.ndarray,
    now: float | None = None,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Final score per movie plus the normalized components (for explaining)."""
    components = {
        "content": normalize(content_scores(movies, similarity, profile), mask),
        "preference": normalize(preference_scores(movies, profile), mask),
        "interaction": normalize(interaction_scores(movies, similarity, history, now), mask),
    }
    final = sum(config.HYBRID_WEIGHTS[name] * values for name, values in components.items())
    return final, components


def recommend_for_user(
    movies: pd.DataFrame,
    similarity: np.ndarray,
    profile: UserProfile,
    history: list[Interaction],
    exclude_ids: set[int],
    n: int = config.NUM_RECOMMENDATIONS,
    now: float | None = None,
) -> list[int]:
    """Personalized "Recommended For You" list. Never empty if movies exist."""
    mask = candidate_mask(movies, exclude_ids)
    if profile.is_empty:  # cold start: nothing known about the user
        return popular_movies(movies, n, exclude_ids)

    final, _ = hybrid_scores(movies, similarity, profile, history, mask, now)
    ranked = _rank(final, mask, weighted_rating(movies))
    chosen = _pick_diverse(ranked, final, similarity, n)
    if len(chosen) < n:  # very small catalogue: fill with popular movies
        extra = popular_movies(movies, n, exclude_ids | {int(movies["movie_id"].iat[i]) for i in chosen})
        chosen += extra[: n - len(chosen)]
    return chosen


def interest_based_movies(
    movies: pd.DataFrame,
    profile: UserProfile,
    exclude_ids: set[int],
    n: int = config.NUM_RECOMMENDATIONS,
) -> list[int]:
    """"Based On Your Interests": genre / actor / director match only."""
    mask = candidate_mask(movies, exclude_ids)
    scores = preference_scores(movies, profile)
    if not (scores[mask] > 0).any():
        return popular_movies(movies, n, exclude_ids, profile.top("genres"))
    return [int(i) for i in _rank(scores, mask, weighted_rating(movies))[:n]]
