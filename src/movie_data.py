"""Build and load movie metadata aligned with the original cosine matrix."""

from __future__ import annotations

import ast
import gzip
import json

import numpy as np
import pandas as pd

from src import config

META_COLUMNS = ["genres", "cast", "director", "vote_count", "popularity"]


def _names(text: str, limit: int | None = None) -> list[str]:
    """'[{"name": "Action"}, ...]' -> ['Action', ...]; bad input -> []."""
    try:
        items = ast.literal_eval(text)
    except (ValueError, SyntaxError, TypeError):
        return []
    return [item["name"] for item in items[:limit] if "name" in item]


def _director(text: str) -> str:
    try:
        crew = ast.literal_eval(text)
    except (ValueError, SyntaxError, TypeError):
        return ""
    return next((p["name"] for p in crew if p.get("job") == "Director"), "")


def build_movie_metadata(
    movies_csv: str = config.MOVIES_CSV_PATH,
    credits_csv: str = config.CREDITS_CSV_PATH,
) -> pd.DataFrame:
    """One row per TMDB movie_id with genres, top-3 cast and director."""
    movies = pd.read_csv(movies_csv, usecols=["id", "genres", "vote_count", "popularity"])
    credits = pd.read_csv(credits_csv, usecols=["movie_id", "cast", "crew"])
    meta = movies.rename(columns={"id": "movie_id"}).merge(credits, on="movie_id")
    meta["genres"] = meta["genres"].apply(_names)
    meta["cast"] = meta["cast"].apply(lambda t: _names(t, limit=3))
    meta["director"] = meta["crew"].apply(_director)
    return meta[["movie_id", *META_COLUMNS]].drop_duplicates("movie_id")


def add_metadata(movies: pd.DataFrame, meta: pd.DataFrame | None) -> pd.DataFrame:
    """
    Join metadata onto the notebook's movie table by movie_id, keeping the
    row order (row i must stay row i of the similarity matrix). Missing
    metadata becomes empty lists / zeros, so the app still works without it.
    """
    if meta is None:
        meta = pd.DataFrame(columns=["movie_id", *META_COLUMNS])
    merged = movies.merge(meta, on="movie_id", how="left")
    for col in ("genres", "cast"):
        merged[col] = merged[col].apply(lambda v: v if isinstance(v, list) else [])
    merged["director"] = merged["director"].fillna("")
    merged["vote_count"] = pd.to_numeric(merged["vote_count"]).fillna(0)
    merged["popularity"] = pd.to_numeric(merged["popularity"]).fillna(0.0)
    return merged


def save_catalog(frame: pd.DataFrame, scores: np.ndarray) -> None:
    """Export the notebook outputs without serializing Python objects."""
    movies = add_metadata(frame.reset_index(drop=True), build_movie_metadata())
    if scores.shape != (len(movies), len(movies)):
        raise ValueError("Unexpected similarity matrix shape")
    movies.to_json(config.CATALOG_PATH, orient="records", force_ascii=False)
    np.savez_compressed(config.SIMILARITY_PATH, scores=scores, ids=movies.movie_id.to_numpy(dtype=np.int64))


def load_movies_and_similarity() -> tuple[pd.DataFrame, np.ndarray]:
    """Check alignment before using row numbers to rank movies."""
    with gzip.open(config.CATALOG_PATH, "rt", encoding="utf-8") as source:
        movies = pd.DataFrame(json.load(source))
    with np.load(config.SIMILARITY_PATH, allow_pickle=False) as bundle:
        scores = bundle["scores"]
        if scores.shape != (len(movies), len(movies)) or not np.array_equal(
            movies.movie_id.to_numpy(), bundle["ids"]
        ):
            raise ValueError("Movie IDs and similarity matrix are out of sync")
    return movies, scores
