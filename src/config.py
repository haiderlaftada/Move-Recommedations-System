"""
All tunable settings for the personalized recommender live here.

Change a number in this file to change the behaviour of the whole system;
no other module hard-codes these values.
"""

from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# File locations
# ---------------------------------------------------------------------------
CATALOG_PATH = "artifacts/catalog.json.gz"
SIMILARITY_PATH = "artifacts/similarity.npz"
MOVIES_CSV_PATH = "data/tmdb_5000_movies.csv"
CREDITS_CSV_PATH = "data/tmdb_5000_credits.csv"
INTERACTIONS_DB_PATH = os.environ.get("INTERACTIONS_DB_PATH", "artifacts/interactions.db")

TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()

# ---------------------------------------------------------------------------
# Interaction tracking
# ---------------------------------------------------------------------------
# How much each kind of interaction says about the user's taste.
INTERACTION_WEIGHTS: dict[str, float] = {
    "favorite": 5.0,
    "like": 4.0,
    "watch": 2.0,
    "click": 1.0,
    "view": 1.0,
    "search": 0.5,
    "skip": -1.0,
    "dislike": -3.0,
}

# The same (user, movie, type) recorded again within this many seconds is
# ignored. Streamlit re-runs the script on every click, so without this a
# single "view" could be stored many times.
DUPLICATE_WINDOW_SECONDS = 60

# Movies with any of these interactions are never recommended again.
EXCLUDE_TYPES = ("watch", "like", "favorite", "dislike", "skip")

# Only the newest N interactions are read when building a profile.
HISTORY_LIMIT = 200

# ---------------------------------------------------------------------------
# User profile
# ---------------------------------------------------------------------------
# An interaction loses half of its influence every RECENCY_HALF_LIFE_DAYS days.
RECENCY_HALF_LIFE_DAYS = 30.0

# Added to the denominator when normalizing the profile, so a user with one
# interaction gets a mild preference, not a 100% one.
PROFILE_SMOOTHING = 5.0

# Weight given to each genre the user ticks in "Pick your favourite genres".
SELECTED_GENRE_WEIGHT = 3.0

# How the three kinds of preference make up the preference score.
PROFILE_FEATURE_WEIGHTS: dict[str, float] = {
    "genres": 0.5,
    "cast": 0.3,
    "director": 0.2,
}

# ---------------------------------------------------------------------------
# Hybrid scoring
# ---------------------------------------------------------------------------
# Final score = sum(weight * normalized component). Should add up to 1.
HYBRID_WEIGHTS: dict[str, float] = {
    "content": 0.45,       # similarity to movies the user liked over time
    "preference": 0.35,    # match with favourite genres / actors / directors
    "interaction": 0.20,   # similarity to the most recent activity (+ and -)
}

# How many of the newest interactions count as "recent activity".
RECENT_INTERACTIONS = 10

# Diversity: when picking the final list, a candidate's score is multiplied by
# (1 - DIVERSITY_PENALTY * its similarity to the closest movie already picked).
# 0 = no diversity, 1 = an exact copy of a picked movie scores zero.
DIVERSITY_PENALTY = 0.3
DIVERSITY_POOL_SIZE = 50   # re-rank only the top N candidates (fast)

# Popularity (cold start, "Popular Movies"): IMDB weighted rating, counting
# only movies with at least this percentile of votes.
POPULARITY_MIN_VOTES_QUANTILE = 0.80

NUM_RECOMMENDATIONS = 5
