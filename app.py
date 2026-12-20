'''
Author: Bappy Ahmed
Email: entbappy73@gmail.com
Date: 2021-Nov-15
Updated by: Malhar Nikam
CineSense edition: Haider Lafta Dakhil
Personalized (hybrid) recommendations added on top of the original
content-based engine - see docs/hybrid_recommender.md
'''

from contextlib import closing
from html import escape
import json
from pathlib import Path
import re

import pandas as pd
import requests
import streamlit as st

from src import config
from src.interactions import (
    connect, get_excluded_movie_ids, get_history, get_recent_movies,
    get_selected_genres, record_interaction, set_selected_genres,
)
from src.movie_data import load_movies_and_similarity
from src.recommender import (
    interest_based_movies, popular_movies, positions_by_id, recommend_for_user, similar_movies,
)
from src.user_profile import build_profile


DATA_DIR = Path(__file__).resolve().parent / "data"


@st.cache_resource
def poster_index():
    index = DATA_DIR / "posters.json"
    return json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}


@st.cache_data(show_spinner=False, ttl=24 * 3600)
def fetch_poster(movie_id):
    """Fetches the movie poster URL from TMDB API."""
    if not config.TMDB_API_KEY:
        return None
    try:
        response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}",
            params={"api_key": config.TMDB_API_KEY, "language": "en-US"},
            timeout=3,
        )
        response.raise_for_status()
        path = response.json().get("poster_path")
        if path:
            return "https://image.tmdb.org/t/p/w500/" + path.lstrip("/")
    except (requests.RequestException, ValueError):
        pass
    return None


def show_poster(movie):
    """Prefer packaged artwork, then the configured API or keyless online artwork."""
    movie_id = int(movie.movie_id)
    local = DATA_DIR / "posters" / f"{movie_id}.jpg"
    if local.is_file():
        st.image(str(local), width="stretch")
        return
    poster = fetch_poster(movie_id)
    if poster:
        st.image(poster, width="stretch")
        return
    imdb, path = poster_index().get(str(movie_id), ("", ""))
    layers = []
    if re.fullmatch(r"tt[0-9]+", imdb):
        layers.append(f"url(https://images.metahub.space/poster/medium/{imdb}/img)")
    if re.fullmatch(r"/[A-Za-z0-9]+[.]jpg", path):
        layers.append(f"url(https://image.tmdb.org/t/p/w500{path})")
    if not layers:
        title_card(movie)
        return
    genre = escape(next(iter(movie.genres), "Movie"))
    title = escape(str(movie.title), quote=True)
    st.markdown(
        f'<div role="img" aria-label="{title}" style="aspect-ratio:2/3;position:relative;'
        'border-radius:6px;overflow:hidden;display:grid;place-items:center;'
        'background:linear-gradient(155deg,#414d69,#171b29)">'
        f'{genre}<div style="position:absolute;inset:0;background-image:{",".join(layers)};'
        'background-size:cover;background-position:center"></div></div>',
        unsafe_allow_html=True,
    )


def title_card(movie):
    """Local artwork for installations without a TMDB key."""
    colors = ["#e47953", "#6588ef", "#b97fce", "#2ea998", "#bd526f", "#c19955"]
    color = colors[int(movie.movie_id) % len(colors)]
    genre = escape(next(iter(movie.genres), "Cinema"))
    st.markdown(
        f'<div style="background:radial-gradient(circle at 72% 32%,#fff7df 0 6%,'
        f'transparent 6.5%),repeating-radial-gradient(circle at 72% 32%,'
        f'transparent 0 12px,#ffffff30 13px 14px),linear-gradient(155deg,{color},#151b30 95%);'
        'border-radius:12px;height:155px;display:flex;align-items:end;padding:14px;'
        'font-size:11px;letter-spacing:2px;font-weight:700;text-transform:uppercase">'
        f'{genre}</div>', unsafe_allow_html=True,
    )


def select_movie(user, label, event):
    """Commit selection before Streamlit rebuilds the active profile."""
    movie_id = int(movies.iloc[positions[label]].movie_id)
    with closing(connect(config.INTERACTIONS_DB_PATH)) as conn:
        record_interaction(conn, user, movie_id, event)
        if st.session_state.get("selected_movie") != label:
            record_interaction(conn, user, movie_id, "view")
    st.session_state.selected_movie = label


def search(user):
    select_movie(user, st.session_state.movie_select, "search")


def reset_selection():
    st.session_state.pop("selected_movie", None)
    st.session_state.pop("movie_select", None)


# ---------------------------------------------------------------------------
# Interaction buttons (callbacks run before the page is drawn again, so every
# section already reflects the new interaction)
# ---------------------------------------------------------------------------
ACTIONS = [("like", "👍", "Like"), ("favorite", "⭐", "Favorite"),
           ("watch", "✅", "Watched"), ("dislike", "👎", "Not interested")]


def on_interaction(user, movie_id, interaction_type, title):
    try:
        # A fresh connection: Streamlit may run callbacks on another thread
        with closing(connect(config.INTERACTIONS_DB_PATH)) as conn:
            saved = record_interaction(conn, user, movie_id, interaction_type)
        if saved:
            st.toast(f"Saved: {interaction_type} - {title}")
    except ValueError as e:
        st.toast(f"Could not save interaction: {e}")


def on_more_like_this(user, label):
    select_movie(user, label, "click")
    st.session_state.movie_select = label


def show_movie_cards(positions, section):
    """Draw up to 5 movies: title, poster, year, rating and action buttons."""
    if not positions:
        st.info("No movies to show here yet.")
        return
    cols = st.columns(config.NUM_RECOMMENDATIONS)
    for col, pos in zip(cols, positions):
        movie = movies.iloc[pos]
        movie_id = int(movie.movie_id)
        with col:
            st.text(movie.title)
            show_poster(movie)
            # Ensure year is an integer before displaying
            if pd.notna(movie.year):
                st.caption(f"Year: {int(movie.year)}")
            else:
                st.caption("Year: N/A")
            st.caption(f"Rating: {movie.vote_average:.1f} ⭐")
            buttons = st.columns(len(ACTIONS), gap=None)
            for button, (kind, icon, label) in zip(buttons, ACTIONS):
                button.button(icon, key=f"{section}-{kind}-{movie_id}", help=label,
                              on_click=on_interaction, args=(user_id, movie_id, kind, movie.title))
            st.button("More like this", key=f"{section}-click-{movie_id}", width="stretch",
                      on_click=on_more_like_this, args=(user_id, labels[pos]))


@st.cache_resource(show_spinner="Loading movie data...")
def load_data():
    return load_movies_and_similarity()


st.set_page_config(page_title="CineSense", page_icon="🎬", layout="wide")
st.markdown('<div style="color:#ff906c;font-size:12px;font-weight:700;letter-spacing:3px">CINESENSE &nbsp; / &nbsp; PERSONAL CINEMA</div>', unsafe_allow_html=True)
st.title("What are you in the mood for?")

# Load the data files
try:
    movies, similarity = load_data()
except (FileNotFoundError, ValueError):
    st.error("Missing or mismatched catalog. Restore both files in artifacts/ or run Model.ipynb.")
    st.stop()

# ---------------------------------------------------------------------------
# Who is the user, and what do we know about them?
# ---------------------------------------------------------------------------
db = connect(config.INTERACTIONS_DB_PATH)
with st.sidebar:
    st.subheader("Your profile")
    user_id = st.text_input("User ID", value="guest", max_chars=64,
                            on_change=reset_selection, help="A local nickname, not a password. Anyone using it can access the same preferences.").strip() or "guest"
    all_genres = sorted({g for gs in movies['genres'] for g in gs})
    saved_genres = get_selected_genres(db, user_id)
    chosen_genres = st.multiselect("Favourite genres (optional)", all_genres,
                                   default=[g for g in saved_genres if g in all_genres],
                                   key=f"genres-{user_id}")
    if sorted(chosen_genres) != saved_genres:
        set_selected_genres(db, user_id, chosen_genres)

history = get_history(db, user_id)
excluded_ids = get_excluded_movie_ids(db, user_id)
profile = build_profile(history, movies, chosen_genres)
id_to_pos = positions_by_id(movies)

with st.sidebar:
    if profile.is_empty:
        st.caption("New here? Pick some genres or rate a few movies to get personal picks.")
    else:
        st.caption(f"{len(history)} interactions recorded")
        for feature, label in (("genres", "Top genres"), ("cast", "Top actors"), ("director", "Top directors")):
            top = profile.top(feature)
            if top:
                st.markdown(f"**{label}:** {', '.join(top)}")

# ---------------------------------------------------------------------------
# Original search: movies similar to the one you pick
# ---------------------------------------------------------------------------
duplicates = movies.title.duplicated(keep=False)
labels = [
    f"{title} ({int(year)})" if duplicate else title
    for title, year, duplicate in zip(movies.title, movies.year, duplicates)
]
positions = {label: i for i, label in enumerate(labels)}
st.selectbox("Type or select a movie from the dropdown", labels, key="movie_select")
st.button("Show Recommendation", type="primary", on_click=search, args=(user_id,))
current = st.session_state.get("selected_movie")
if current:
    excluded_ids.add(int(movies.iloc[positions[current]].movie_id))
    st.subheader(f"Similar to {current}")
    show_movie_cards(similar_movies(movies, similarity, positions[current],
                                    exclude_ids=excluded_ids), "similar")

# ---------------------------------------------------------------------------
# Personalized sections
# ---------------------------------------------------------------------------
st.divider()
st.subheader("Recommended For You")
if profile.is_empty:
    st.caption("Popular picks to get you started. Like, favorite or mark movies as watched to personalize this list.")
show_movie_cards(recommend_for_user(movies, similarity, profile, history, excluded_ids), "foryou")

recent = [m for m in get_recent_movies(db, user_id, limit=1) if m in id_to_pos]
if recent:
    last = id_to_pos[recent[0]]
    action = next((e.interaction_type for e in history if e.movie_id == recent[0]
                   and e.interaction_type in {"like", "favorite", "watch"}), None)
    prefix = {"like": "Because You Liked", "watch": "Because You Watched",
              "favorite": "Because You Favorited"}.get(action, "Inspired by")
    st.subheader(f"{prefix} {labels[last]}")
    show_movie_cards(similar_movies(movies, similarity, last, exclude_ids=excluded_ids), "because")

if profile.top("genres"):
    st.subheader("Based On Your Interests")
    st.caption("Matching your favourite " + ", ".join(profile.top("genres")) + " movies")
    show_movie_cards(interest_based_movies(movies, profile, excluded_ids), "interests")

st.subheader("Popular Movies")
show_movie_cards(popular_movies(movies, exclude_ids=excluded_ids), "popular")


db.close()
st.caption("CineSense · Haider Lafta Dakhil  /  This product uses the TMDB API but is not endorsed or certified by TMDB.")
