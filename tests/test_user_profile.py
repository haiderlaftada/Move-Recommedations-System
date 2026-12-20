import pytest

from src import config
from src.interactions import Interaction
from src.user_profile import build_profile, effective_weight
from tests.conftest import DAY, NOW


def make(movie_id, kind, days_ago=0.0, user="alice"):
    return Interaction(user, movie_id, kind, NOW - days_ago * DAY)


def test_empty_history_gives_empty_profile(movies):
    assert build_profile([], movies, now=NOW).is_empty


def test_liked_genres_actors_directors_are_learned(movies):
    profile = build_profile([make(1, "favorite"), make(2, "like")], movies, now=NOW)
    assert profile.top("genres", 2) == ["Action", "Science Fiction"]
    assert profile.top("cast", 1) == ["Ann"]          # in both movies
    assert profile.top("director") == ["Kim"]
    assert "Romance" not in profile.genres


def test_scores_use_configured_weights_and_smoothing(movies):
    profile = build_profile([make(1, "like")], movies, now=NOW)
    like = config.INTERACTION_WEIGHTS["like"]
    assert profile.genres["Action"] == pytest.approx(like / (like + config.PROFILE_SMOOTHING))
    assert profile.genres["Action"] < 1   # one interaction can not dominate


def test_recent_interactions_count_more(movies):
    old = effective_weight(make(1, "like", days_ago=config.RECENCY_HALF_LIFE_DAYS), NOW)
    new = effective_weight(make(1, "like"), NOW)
    assert old == pytest.approx(new / 2)

    profile = build_profile([make(4, "like", days_ago=90), make(1, "like")], movies, now=NOW)
    assert profile.genres["Science Fiction"] > profile.genres["Romance"]


def test_dislike_gives_negative_preference(movies):
    profile = build_profile([make(4, "dislike")], movies, now=NOW)
    assert profile.genres["Romance"] < 0
    assert profile.movie_weights[4] < 0
    assert profile.top("genres") == []


def test_selected_genres_seed_the_profile(movies):
    profile = build_profile([], movies, selected_genres=["Comedy"], now=NOW)
    assert not profile.is_empty
    assert profile.top("genres") == ["Comedy"]


def test_unknown_movie_ids_are_ignored(movies):
    profile = build_profile([make(999, "like"), make(1, "like")], movies, now=NOW)
    assert 999 not in profile.movie_weights
    assert profile.top("director") == ["Kim"]


def test_profile_changes_gradually(movies):
    # A long sci-fi history is not overturned by one romance like
    history = [make(m, "like", days_ago=d) for d, m in enumerate([1, 2, 3, 1, 2])]
    profile = build_profile([make(4, "like")] + history, movies, now=NOW)
    assert profile.genres["Science Fiction"] > profile.genres["Romance"]
