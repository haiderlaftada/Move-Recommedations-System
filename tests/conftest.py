"""Shared test fixtures: a 6-movie catalogue with a hand-made similarity matrix."""

import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.interactions import connect  # noqa: E402

NOW = 1_700_000_000.0  # fixed "current time" so tests are repeatable
DAY = 86400.0


@pytest.fixture
def movies() -> pd.DataFrame:
    return pd.DataFrame({
        "movie_id": [1, 2, 3, 4, 5, 6],
        "title": ["Space War", "Space War 2", "Robot Planet", "Paris Love", "Paris Love Again", "Funny Day"],
        "tags": ["", "", "", "", "", ""],
        "year": [2001, 2003, 2010, 1999, 2004, 2015],
        "vote_average": [7.0, 6.5, 6.0, 7.5, 6.8, 5.5],
        "genres": [["Action", "Science Fiction"], ["Action", "Science Fiction"], ["Science Fiction"],
                   ["Romance", "Drama"], ["Romance"], ["Comedy"]],
        "cast": [["Ann", "Bob"], ["Ann", "Cid"], ["Dan"], ["Eve", "Fay"], ["Eve"], ["Gus"]],
        "director": ["Kim", "Kim", "Lee", "Mia", "Mia", "Ned"],
        "vote_count": [1000, 800, 300, 900, 400, 50],
        "popularity": [50.0, 40.0, 20.0, 45.0, 25.0, 5.0],
    })


@pytest.fixture
def similarity() -> np.ndarray:
    #   1     2     3     4     5     6
    return np.array([
        [1.00, 0.90, 0.60, 0.05, 0.05, 0.10],  # Space War
        [0.90, 1.00, 0.50, 0.05, 0.05, 0.10],  # Space War 2
        [0.60, 0.50, 1.00, 0.05, 0.05, 0.10],  # Robot Planet
        [0.05, 0.05, 0.05, 1.00, 0.80, 0.20],  # Paris Love
        [0.05, 0.05, 0.05, 0.80, 1.00, 0.20],  # Paris Love Again
        [0.10, 0.10, 0.10, 0.20, 0.20, 1.00],  # Funny Day
    ])


@pytest.fixture
def db(tmp_path):
    conn = connect(str(tmp_path / "test.db"))
    yield conn
    conn.close()
