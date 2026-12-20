import numpy as np
import pandas as pd
import pytest

from src import config
from src.interactions import Interaction, get_excluded_movie_ids, get_history, record_interaction
from src.movie_data import _director, _names, add_metadata
from src.recommender import (
    candidate_mask, hybrid_scores, interest_based_movies, normalize, popular_movies,
    recommend_for_user, similar_movies,
)
from src.user_profile import build_profile
from tests.conftest import DAY, NOW


def ids(movies, positions):
    return [int(movies["movie_id"].iat[p]) for p in positions]


def recommend(db, user, movies, similarity, genres=None, n=3):
    """Same steps app.py runs for "Recommended For You"."""
    history = get_history(db, user)
    profile = build_profile(history, movies, genres, now=NOW)
    excluded = get_excluded_movie_ids(db, user)
    return ids(movies, recommend_for_user(movies, similarity, profile, history, excluded, n=n, now=NOW))


# --- the original content-based engine keeps working -----------------------
def test_similar_movies_matches_original_engine(movies, similarity):
    assert ids(movies, similar_movies(movies, similarity, 0, n=3)) == [2, 3, 6]


def test_similar_movies_respects_exclusions(movies, similarity):
    assert ids(movies, similar_movies(movies, similarity, 0, n=2, exclude_ids={2})) == [3, 6]


def test_duplicate_movie_rows_are_not_recommended_twice(movies, similarity):
    doubled = pd.concat([movies, movies.iloc[[1]]], ignore_index=True)
    sim = np.pad(similarity, ((0, 1), (0, 1)))
    sim[6, :6] = sim[:6, 6] = similarity[1]
    assert ids(doubled, similar_movies(doubled, sim, 0, n=5)).count(2) == 1


# --- scoring ----------------------------------------------------------------
def test_normalize_scales_candidates_to_0_1():
    mask = np.array([True, True, True, False])
    assert normalize(np.array([2.0, 4.0, 6.0, 100.0]), mask).tolist() == [0.0, 0.5, 1.0, 0.0]
    assert normalize(np.array([3.0, 3.0, 3.0, 3.0]), mask).tolist() == [0, 0, 0, 0]


def test_final_score_is_weighted_sum_of_components(movies, similarity):
    history = [Interaction("alice", 1, "like", NOW)]
    profile = build_profile(history, movies, now=NOW)
    mask = candidate_mask(movies, {1})
    final, parts = hybrid_scores(movies, similarity, profile, history, mask, now=NOW)

    expected = sum(config.HYBRID_WEIGHTS[k] * parts[k] for k in parts)
    assert final == pytest.approx(expected)
    for values in parts.values():
        assert values.min() >= 0 and values.max() <= 1
    # One like of movie 1: content = similarity row of movie 1, normalized over
    # candidates 2..6 (0.9 is the max, 0.05 the min)
    assert parts["content"][1] == pytest.approx(1.0)
    assert parts["content"][2] == pytest.approx((0.6 - 0.05) / (0.9 - 0.05))
    # Space War 2 shares genres, an actor and the director: best on every component
    assert final[1] == pytest.approx(sum(config.HYBRID_WEIGHTS.values()))


# --- exclusions --------------------------------------------------------------
def test_watched_movies_are_excluded(db, movies, similarity):
    record_interaction(db, "alice", 1, "watch", now=NOW)
    record_interaction(db, "alice", 2, "watch", now=NOW)
    recs = recommend(db, "alice", movies, similarity, n=4)
    assert 1 not in recs and 2 not in recs
    assert recs[0] == 3


def test_disliked_movies_are_excluded_and_push_similar_down(db, movies, similarity):
    record_interaction(db, "alice", 1, "like", now=NOW)
    record_interaction(db, "alice", 4, "dislike", now=NOW)
    recs = recommend(db, "alice", movies, similarity, n=4)
    assert 4 not in recs
    assert recs.index(5) > recs.index(2)   # Paris Love Again looks like the disliked movie


# --- cold start ------------------------------------------------------------
def test_cold_start_returns_popular_movies(db, movies, similarity):
    recs = recommend(db, "newbie", movies, similarity, n=3)
    assert len(recs) == 3
    assert recs == ids(movies, popular_movies(movies, n=3))


def test_cold_start_with_selected_genres(db, movies, similarity):
    # Pure romance first, then the romance + drama movie
    assert recommend(db, "newbie", movies, similarity, genres=["Romance"], n=2) == [5, 4]


def test_never_empty_with_little_data(db, movies, similarity):
    record_interaction(db, "alice", 1, "search", now=NOW)
    assert len(recommend(db, "alice", movies, similarity, n=5)) == 5


def test_never_empty_when_most_movies_are_excluded(db, movies, similarity):
    for movie_id in [1, 2, 3, 4, 5]:
        record_interaction(db, "alice", movie_id, "watch", now=NOW)
    assert recommend(db, "alice", movies, similarity, n=5) == [6]


# --- personalization -------------------------------------------------------
def test_users_with_different_interests_get_different_lists(db, movies, similarity):
    record_interaction(db, "scifi_fan", 1, "favorite", now=NOW)
    record_interaction(db, "romance_fan", 4, "favorite", now=NOW)
    scifi = recommend(db, "scifi_fan", movies, similarity, n=2)
    romance = recommend(db, "romance_fan", movies, similarity, n=2)
    assert scifi[0] == 2
    assert romance[0] == 5
    assert scifi != romance


def test_recommendations_update_after_new_interactions(db, movies, similarity):
    record_interaction(db, "alice", 1, "like", now=NOW - 2 * DAY)
    before = recommend(db, "alice", movies, similarity, n=2)
    assert before[0] == 2
    record_interaction(db, "alice", 2, "watch", now=NOW - DAY)
    after = recommend(db, "alice", movies, similarity, n=2)
    assert 2 not in after and after[0] == 3


def test_diversity_penalty_spreads_the_list(movies, similarity, monkeypatch):
    # Mostly a sci-fi fan, a little romance
    history = [Interaction("alice", 1, "favorite", NOW), Interaction("alice", 4, "watch", NOW)]
    profile = build_profile(history, movies, now=NOW)
    monkeypatch.setattr(config, "DIVERSITY_PENALTY", 0.0)
    plain = recommend_for_user(movies, similarity, profile, history, {1, 4}, n=2, now=NOW)
    monkeypatch.setattr(config, "DIVERSITY_PENALTY", 1.0)
    diverse = recommend_for_user(movies, similarity, profile, history, {1, 4}, n=2, now=NOW)
    assert ids(movies, plain) == [2, 3]    # two sci-fi movies
    assert ids(movies, diverse) == [2, 5]  # second pick swaps to the other interest


def test_interest_based_movies(movies):
    profile = build_profile([Interaction("alice", 4, "like", NOW)], movies, now=NOW)
    assert ids(movies, interest_based_movies(movies, profile, {4}, n=1)) == [5]


# --- missing / invalid data ------------------------------------------------
def test_missing_metadata_still_works(movies, similarity):
    bare = add_metadata(movies[["movie_id", "title", "tags", "year", "vote_average"]], None)
    assert bare["genres"].tolist() == [[]] * 6
    history = [Interaction("alice", 1, "like", NOW)]
    profile = build_profile(history, bare, now=NOW)
    recs = recommend_for_user(bare, similarity, profile, history, {1}, n=3, now=NOW)
    assert ids(bare, recs)[0] == 2      # content similarity still works


def test_metadata_join_keeps_row_order(movies):
    meta = movies[["movie_id", "genres", "cast", "director", "vote_count", "popularity"]].iloc[::-1]
    merged = add_metadata(movies[["movie_id", "title", "tags", "year", "vote_average"]], meta)
    assert merged["title"].tolist() == movies["title"].tolist()
    assert merged["director"].tolist() == movies["director"].tolist()


def test_csv_parsers_survive_bad_input():
    assert _names("not a list") == []
    assert _names('[{"name": "A"}, {"name": "B"}, {"name": "C"}, {"name": "D"}]', limit=3) == ["A", "B", "C"]
    assert _director("[]") == ""
    assert _director(None) == ""
