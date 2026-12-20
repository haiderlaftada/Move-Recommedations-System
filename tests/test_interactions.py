import sqlite3

import pytest

from src import config
from src.interactions import (
    get_excluded_movie_ids, get_history, get_recent_movies, get_selected_genres,
    record_interaction, set_selected_genres,
)
from tests.conftest import DAY, NOW


def test_record_interaction_is_stored(db):
    assert record_interaction(db, "alice", 1, "like", now=NOW)
    [row] = get_history(db, "alice")
    assert (row.user_id, row.movie_id, row.interaction_type, row.created_at) == ("alice", 1, "like", NOW)


def test_duplicate_within_window_is_ignored(db):
    assert record_interaction(db, "alice", 1, "view", now=NOW)
    assert not record_interaction(db, "alice", 1, "view", now=NOW + 5)          # UI rerun
    assert record_interaction(db, "alice", 1, "like", now=NOW + 5)              # other type is fine
    assert record_interaction(db, "alice", 1, "view", now=NOW + config.DUPLICATE_WINDOW_SECONDS + 1)
    assert len(get_history(db, "alice")) == 3


def test_history_is_newest_first_per_user_and_limited(db):
    record_interaction(db, "alice", 1, "watch", now=NOW - 2 * DAY)
    record_interaction(db, "alice", 2, "like", now=NOW - DAY)
    record_interaction(db, "alice", 3, "click", now=NOW)
    record_interaction(db, "bob", 4, "like", now=NOW)
    assert [i.movie_id for i in get_history(db, "alice")] == [3, 2, 1]
    assert [i.movie_id for i in get_history(db, "alice", limit=2)] == [3, 2]
    assert [i.movie_id for i in get_history(db, "bob")] == [4]
    assert get_history(db, "nobody") == []


def test_recent_movies_and_excluded_ids(db):
    record_interaction(db, "alice", 1, "watch", now=NOW - DAY)
    record_interaction(db, "alice", 2, "favorite", now=NOW)
    record_interaction(db, "alice", 3, "click", now=NOW)
    record_interaction(db, "alice", 4, "dislike", now=NOW)
    assert get_recent_movies(db, "alice") == [2, 1]          # clicks/dislikes are not "watched"
    assert get_excluded_movie_ids(db, "alice") == {1, 2, 4}  # click does not exclude


def test_selected_genres_round_trip(db):
    set_selected_genres(db, "alice", ["Drama", "Action", "Action"])
    assert get_selected_genres(db, "alice") == ["Action", "Drama"]
    set_selected_genres(db, "alice", [])
    assert get_selected_genres(db, "alice") == []


@pytest.mark.parametrize("user, movie, kind", [
    ("alice", 1, "love"),        # unknown type
    ("", 1, "like"),             # empty user
    ("x" * 65, 1, "like"),       # user id too long
    ("alice", "abc", "like"),    # movie id not a number
    ("alice", None, "like"),
])
def test_invalid_interactions_are_rejected(db, user, movie, kind):
    with pytest.raises(ValueError):
        record_interaction(db, user, movie, kind, now=NOW)
    assert get_history(db, "alice") == []


def test_database_constraint_blocks_bad_types(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO interactions (user_id, movie_id, interaction_type, created_at) "
                   "VALUES ('alice', 1, 'hack', 0)")
