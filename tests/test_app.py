"""
End-to-end check of app.py with the real artifacts (skipped if they are
missing). TMDB is not called: requests.get is replaced by a fake.
"""

import os

import pytest

from src import config
from src.interactions import connect, get_history

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAVE_ARTIFACTS = all(os.path.exists(os.path.join(ROOT, p))
                     for p in (config.CATALOG_PATH, config.SIMILARITY_PATH))

pytestmark = pytest.mark.skipif(not HAVE_ARTIFACTS, reason="run the notebook first to create artifacts/")


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"poster_path": "/fake.jpg"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(config, "INTERACTIONS_DB_PATH", str(tmp_path / "app.db"))
    monkeypatch.setattr("requests.get", lambda *a, **k: FakeResponse())
    at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at


def subheaders(at):
    return [h.value for h in at.subheader]


def test_new_user_sees_popular_picks_and_search_still_works(app):
    assert "Recommended For You" in subheaders(app)
    assert "Popular Movies" in subheaders(app)

    app.selectbox(key="movie_select").set_value("Spider-Man 2")
    next(b for b in app.button if b.label == "Show Recommendation").click()
    app.run()
    assert not app.exception
    assert "Similar to Spider-Man 2" in subheaders(app)
    titles = [t.value for t in app.text]
    assert "Spider-Man 3" in titles[:5]


def test_like_button_is_saved_and_personalizes_the_page(app):
    like = next(b for b in app.button if (b.key or "").startswith("foryou-like-"))
    movie_id = int(like.key.rsplit("-", 1)[1])
    like.click()
    app.run()
    assert not app.exception

    history = get_history(connect(config.INTERACTIONS_DB_PATH), "guest")
    assert [(i.movie_id, i.interaction_type) for i in history] == [(movie_id, "like")]
    assert any(h.startswith("Because You Liked") for h in subheaders(app))
    assert "Based On Your Interests" in subheaders(app)
    # the liked movie is not recommended again
    assert not any(b.key == f"foryou-like-{movie_id}" for b in app.button)


def test_search_updates_immediately_and_switching_user_clears_selection(app):
    app.selectbox(key="movie_select").set_value("Interstellar")
    next(b for b in app.button if b.label == "Show Recommendation").click()
    app.run()
    assert not app.exception
    assert "Based On Your Interests" in subheaders(app)
    titles = [item.value for item in app.text]
    assert "Interstellar" not in titles
    assert "The Martian" in titles[:5]
    app.sidebar.text_input[0].set_value("fresh-profile").run()
    assert not app.exception
    assert "Similar to Interstellar" not in subheaders(app)
    assert not get_history(connect(config.INTERACTIONS_DB_PATH), "fresh-profile")


def test_remakes_are_distinct(app):
    options = app.selectbox(key="movie_select").options
    assert len(options) == len(set(options))
    assert {"Batman (1966)", "Batman (1989)"}.issubset(options)


def test_more_like_this_records_one_click_and_view(app):
    button = next(b for b in app.button if (b.key or "").startswith("foryou-click-"))
    button.click().run()
    app.run()
    assert not app.exception
    history = get_history(connect(config.INTERACTIONS_DB_PATH), "guest")
    assert sorted(i.interaction_type for i in history) == ["click", "view"]
