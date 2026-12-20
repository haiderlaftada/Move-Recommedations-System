# Personalized (Hybrid) Recommendations

The original app recommends movies that look like the one you pick (content-based).
This extension adds a **user**: it remembers what each user likes, watches and
dislikes, and mixes that with the original similarity scores. Two people who
pick nothing at all still see different "Recommended For You" lists once they
have rated a few movies.

## 1. Architecture

The [notebook](../Model.ipynb) joins the two TMDB tables by ID, extracts tags and computes cosine similarity. The app loads the compressed JSON catalog and the NumPy matrix together. It verifies that the ordered IDs agree before using the matrix.

| File | Responsibility |
| --- | --- |
| `src/config.py` | All weights and settings in one place |
| `src/interactions.py` | Save and read interactions (SQLite) |
| `src/movie_data.py` | Export metadata and load the aligned catalog |
| `src/user_profile.py` | History to preference profile |
| `src/recommender.py` | Content-based engine, hybrid engine, popular movies |
| `app.py` | UI only: calls the modules above |
| `tests/` | 42 tests (pytest) |

Interaction tracking (`interactions.py`) knows nothing about recommendations, and
the recommender knows nothing about the database or Streamlit; it receives plain
data. That keeps each part small and testable.

## 2. Interaction tracking

| Event | When it is recorded |
| --- | --- |
| `search` | "Show Recommendation" is pressed for a movie |
| `view` | The "Similar to ..." results for a movie are shown (once per selection) |
| `click` | "More like this" under a movie card |
| `like` | 👍 button |
| `favorite` | ⭐ button |
| `watch` | ✅ button ("Watched") |
| `dislike` | 👎 button ("Not interested") |
| `skip` | Supported by storage and scoring; the UI has no skip button yet |

Each row stores only `user_id`, `movie_id`, `interaction_type` and `created_at`.
The user id is any nickname typed in the sidebar (default `guest`); there is no
login. Anyone using the same nickname can access its profile.

**Duplicates.** Streamlit re-runs the whole script after every click. To stop one
action being saved many times:

- buttons use `on_click` callbacks, which run exactly once per click;
- `view` is recorded only when the selected movie changes;
- as a safety net, `record_interaction` ignores the same (user, movie, type)
  again within `DUPLICATE_WINDOW_SECONDS` (60 s).

**Invalid input** (unknown type, empty or over-long user id, non-numeric movie
id) raises `ValueError` and nothing is stored.

## 3. Database schema

SQLite file `artifacts/interactions.db`, created automatically (Python's
built-in `sqlite3`, no server, no new dependency). It is in `.gitignore`.

```sql
CREATE TABLE interactions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          TEXT    NOT NULL CHECK (length(user_id) BETWEEN 1 AND 64),
    movie_id         INTEGER NOT NULL,                 -- TMDB id
    interaction_type TEXT    NOT NULL CHECK (interaction_type IN
                       ('favorite','like','watch','click','view','search','skip','dislike')),
    created_at       REAL    NOT NULL                  -- unix timestamp
);
CREATE INDEX idx_interactions_user_time       ON interactions (user_id, created_at DESC);
CREATE INDEX idx_interactions_user_movie_type ON interactions (user_id, movie_id, interaction_type);

CREATE TABLE user_genres (            -- genres picked by hand (cold start)
    user_id TEXT NOT NULL,
    genre   TEXT NOT NULL,
    PRIMARY KEY (user_id, genre)
);
```

The first index serves "newest history of a user"; the second serves the
duplicate check. Each page load runs 3 small queries: newest 200 interactions
(`HISTORY_LIMIT`), excluded movie ids, picked genres.

The allowed types are written into the CHECK constraint when the table is first
created. After adding a new type to `INTERACTION_WEIGHTS`, delete
`interactions.db` (or migrate it) so the constraint is rebuilt.

## 4. User profile

Each interaction has a base weight (`INTERACTION_WEIGHTS`) and loses half of it
every `RECENCY_HALF_LIFE_DAYS` (30) days:

| Interaction | Weight |
| --- | ---: |
| favorite | +5 |
| like | +4 |
| watch | +2 |
| click, view | +1 |
| search | +0.5 |
| skip | -1 |
| dislike | -3 |

```
w_eff(i) = weight(type_i) * 0.5 ^ (age_days_i / 30)
```

Every genre, top-3 actor and director of the movie collects `w_eff`. Totals are
divided by the total amount of evidence plus a smoothing constant:

```
profile[f] = sum of w_eff(i) over interactions i whose movie has feature f
             ---------------------------------------------------------------
                   sum of |w_eff(i)| over all interactions  +  5
```

So scores lie between -1 and +1, and **one interaction cannot dominate**: one
like gives a genre 4 / (4 + 5) = 0.44, not 1.0. Ten sci-fi likes are not undone
by one romance like. Genres picked in the sidebar count as `SELECTED_GENRE_WEIGHT`
(3) each.

## 5. Hybrid scoring

For every candidate movie *m* three scores are computed, each **min-max
normalized** to 0..1 over the candidates (so their different scales do not
matter), then mixed:

```
final(m) = 0.45 * content(m) + 0.35 * preference(m) + 0.20 * interaction(m)
```

| Component | Formula | Meaning |
| --- | --- | --- |
| content | `sum_s w_s * sim[s, m] / sum_s w_s` over movies *s* with positive total weight | Long-term taste, using the notebook's similarity matrix |
| preference | `0.5 * mean(profile.genres[g]) + 0.3 * mean(profile.cast[a]) + 0.2 * profile.director[d]` | Match with favourite genres, actors, directors |
| interaction | `sum_i w_eff(i) * sim[movie_i, m] / sum_i abs(w_eff(i))` over the newest 10 events | Recent activity, signed: movies like a recent dislike get pulled down |

While a user has 10 or fewer, all-positive interactions, *content* and
*interaction* give the same ranking. They differ once the history grows (old
likes fade from *interaction* first) or contains dislikes and skips.

**Then:**

1. **Exclusions.** Movies the user watched, liked, favourited, disliked or skipped
   (`EXCLUDE_TYPES`) are never candidates. The active search is temporarily hidden.
2. **Ties** are broken by weighted rating (popularity).
3. **Diversity.** The top 50 are re-ranked greedily: each pick is the candidate with
   the highest `final * (1 - 0.3 * similarity to the closest movie already picked)`.
   This can move a less similar film ahead of another sequel.
4. **Repetition.** As the user marks movies watched or liked they leave the list,
   and the recent-activity score keeps shifting, so the list changes with use.

All numbers above live in `src/config.py`.

### Tuning the weights

- Recommendations too close to "more of the same": lower `content`, raise
  `preference`, or raise `DIVERSITY_PENALTY`.
- The list reacts too slowly to new interests: raise `interaction`, lower
  `RECENCY_HALF_LIFE_DAYS`.
- One click changes too much: raise `PROFILE_SMOOTHING`.
- Keep the three `HYBRID_WEIGHTS` summing to 1 so final scores stay in 0..1.
- To tune with data: hide each user's newest liked movie, recommend, and count
  how often it appears in the top 5 (hit rate). Try a few weight sets and keep
  the best.

## 6. Cold start

| User state | What "Recommended For You" shows |
| --- | --- |
| No history, no genres picked | Popular movies (IMDB weighted rating: rating blended with the average, by vote count) |
| Genres picked, no history | Genre preference, with weighted rating as a tie-breaker |
| A few interactions | Hybrid scoring; smoothing keeps the profile mild |
| Fewer candidates than 5 | Returns up to the number available |

The original "Similar to ..." search works for every user from the first visit.

## 7. Example with a new profile

Search for Interstellar. Search and view have a combined initial weight of 1.5. Mark The Martian as a favorite to add a weight of 5. Both films share the Drama genre. Ignoring the few seconds of decay, the profile value for Drama is (1.5 + 5) / (1.5 + 5 + 5) ≈ 0.565. The last 5 is the smoothing constant. This is one input to the preference component.

[See the two rankings](../README.md#one-click-five-picks).

## 8. Data flow: from a click to a new list

1. The user presses 👍 under a movie. Streamlit calls `on_interaction(user, movie_id, "like")`.
2. `record_interaction` validates it, checks for a duplicate, and inserts a row.
3. Streamlit reruns `app.py`. Movie data and the similarity matrix come from
   `st.cache_resource`, so they are not reloaded.
4. `get_history` reads the newest 200 interactions; `get_excluded_movie_ids` reads
   the movies to hide.
5. `build_profile` turns the history into genre / actor / director scores.
6. `recommend_for_user` computes the three components with numpy on precomputed
   rows, excludes, ranks and diversifies.
7. The "Recommended For You", "Because You Liked / Watched / Favorited ...", "Based On Your Interests"
   and "Popular Movies" sections are drawn. Optional poster URLs come from TMDB. Local cards work without a key.

## 9. Running

Follow the [launch instructions](../README.md#quick-start). Both artifacts are bundled.

## 10. Tests

```bash
pytest
```

| File | Covers |
| --- | --- |
| `tests/test_interactions.py` | Saving, duplicates, history order, exclusions, picked genres, invalid input, DB constraints |
| `tests/test_user_profile.py` | Weights, smoothing, recency, dislikes, picked genres, unknown movies |
| `tests/test_recommender.py` | Original engine, score formula, exclusions, cold start, two different users, updates after new interactions, diversity, missing data |
| `tests/test_app.py` | Runs `app.py` with the real data (skipped if artifacts are missing; TMDB is faked) |

Unit tests use a 6-movie catalogue with a hand-written similarity matrix, so
every expected result can be checked by hand.
