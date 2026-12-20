![CineSense — real-time movie recommendations by Haider Lafta Dakhil](docs/images/cover.svg)

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> &nbsp; · &nbsp;
  <a href="#one-click-five-picks">Live example</a> &nbsp; · &nbsp;
  <a href="#how-ranking-works">Ranking</a> &nbsp; · &nbsp;
  <a href="docs/CineSense.pptx">Presentation</a> &nbsp; · &nbsp;
  <a href="docs/quickstart-ar.md">التشغيل بالعربي</a>
</p>

# CineSense

**Search for *Interstellar*. Favorite *The Martian*. Watch *Apollo 13* climb from fifth place to first.**

I built CineSense on top of a content-based movie recommender to answer a second question. Once two people search for the same film, how should their next five picks change as they react to the results?

The app keeps the original **Similar to** search and adds a personal **Recommended For You** row. Each action updates a local taste profile and reranks the catalog on the next Streamlit redraw. The movie vectors stay fixed, so you can see the effect of feedback without retraining a model.

![Interstellar search results with five movie posters and Haider's profile](docs/images/discover.png)

**Haider Lafta Dakhil** · Software Engineer · [Project credits](#credits)

| Catalog | Recommendations | Local storage | Verification |
| :--- | :--- | :--- | :--- |
| 4,799 unique films | Up to 5 per row | SQLite per installation | 42 passing tests on Python 3.12 |

## Quick start

Install [Python 3.12](https://www.python.org/downloads/), extract the entire ZIP and open the **CineSense** folder. The first launch installs dependencies in a local virtual environment. Both model files are included.

| Platform | Launch | Run the tests |
| :--- | :--- | :--- |
| Windows | Double-click **run.bat** | `.\run.bat test` in PowerShell |
| macOS or Linux | `bash run.sh` | `bash run.sh test` |

Open **[127.0.0.1:8501](http://127.0.0.1:8501)** if the browser stays closed. Keep the terminal open while using the app. Press **Ctrl+C** to stop it.

> The first installation needs internet access. After setup, search and ranking run locally. The demo posters shown here are bundled with CineSense.

## One click, five picks

### Before you favorite a film

Enter a new **User ID**, leave the genre picker empty and search for **Interstellar**. Press **Show Recommendation**. Scroll past **Similar to Interstellar** to **Recommended For You**. In this row, *The Martian* is second and *Apollo 13* is fifth.

![Before feedback, Silent Running leads and Apollo 13 ranks fifth](docs/images/before.png)

### After you favorite The Martian

Click ⭐ under **The Martian**. In the same row, **Apollo 13 moves from fifth to first** and **Moon enters at number two**. The app removes your new favorite from the list and uses it to rank the remaining films.

![After feedback, Apollo 13 leads, followed by Moon and Silent Running](docs/images/feedback.png)

### What each action changes

| Action | Signal | What happens next |
| :--- | ---: | :--- |
| ⭐ Favorite | +5 | Strongest positive signal. The film leaves the candidate pool. |
| 👍 Like | +4 | Reinforces the film's genres, cast and director. |
| ✅ Watched | +2 | Records viewing history and opens a related row. |
| 👎 Not interested | −3 | Hides the title and lowers the recent score of similar films. |
| More like this | +1 | Opens a new similarity search from that card. |
| Show Recommendation | +0.5 | Records the search. Opening a different title adds a view worth +1. |

Liked, watched, favorited and dismissed films stay out of future picks for that nickname. The active search title is hidden only while selected. Repeated identical events within 60 seconds are ignored.

## How ranking works

With a fresh profile, CineSense starts with popular movies ranked by vote-weighted rating. Choose a genre or interact with a film and the personalized row switches to three normalized signals.

| Weight | Signal | What the engine compares |
| ---: | :--- | :--- |
| **45%** | Content | Cosine similarity to films with positive accumulated feedback |
| **35%** | Preferences | Genre overlap (50%), top cast (30%) and director (20%) |
| **20%** | Recent activity | Similarity to the last ten events, including negative signals |

The profile uses up to 200 recent interactions. Each event loses half its influence every 30 days. The engine reranks the top 50 candidates with a penalty for being too similar to an earlier pick. These percentages are ranking weights. Measuring recommendation accuracy would require a separate evaluation against held-out viewing data.

[Read the scoring details](docs/hybrid_recommender.md) · [Inspect the weights](src/config.py) · [Explore the model notebook](Model.ipynb)

## Inside the project

| Path | Responsibility |
| :--- | :--- |
| [app.py](app.py) | Streamlit interface, search callbacks and optional poster lookup |
| [src/interactions.py](src/interactions.py) | Nicknames, event history and selected genres in SQLite |
| [src/user_profile.py](src/user_profile.py) | Time decay and taste profiles |
| [src/recommender.py](src/recommender.py) | Similarity, popularity, scoring and diversity |
| [src/movie_data.py](src/movie_data.py) | Catalog export and matrix alignment checks |
| [tests](tests/) | Scoring tests and full app interactions using temporary databases |

### Rebuild the model from CSV files

Run these commands from the project root in an activated Python 3.12 environment.

```bash
python -m pip install -r requirements-model.txt
python -m jupyterlab Model.ipynb
```

Run all cells in order. The notebook joins movies and credits by **TMDB ID** so remakes keep their own cast and year. It combines overview, genres, keywords, cast and director, applies Porter stemming, builds a 5,000-feature count vocabulary and computes cosine similarities.

The last cell writes `artifacts/catalog.json.gz` and `artifacts/similarity.npz`. Keep these files together. Restart the app to reload them, then run `python -m pytest -q`.

### Optional TMDB key

CineSense includes 26 local posters. For other titles, it can load artwork online without a key. A genre card appears when artwork is unavailable. To use your own TMDB API key, set it in the terminal before launching. In Windows PowerShell, run

```powershell
$env:TMDB_API_KEY = "YOUR_OWN_KEY"
.\run.bat
```

On macOS or Linux, run

```bash
TMDB_API_KEY="YOUR_OWN_KEY" bash run.sh
```

Keep credentials out of version control. Poster URLs are cached for up to 24 hours.

### Fix startup issues or try a clean profile

- **Python missing** — Install Python 3.12, enable PATH during Windows setup and reopen the terminal.
- **Missing or mismatched catalog** — Restore both files from the ZIP or rebuild them together.
- **Fresh recommendations** — Enter an unused nickname. A nickname is a profile selector, so anyone using the same name on the same installation shares its history.
- **Moving computers** — Copy the project without `.venv`. To keep personal history, privately transfer `artifacts/interactions.db` with the app stopped. Do not commit it.

## Credits

**Haider Lafta Dakhil** developed the CineSense edition, extending the original search with persistent feedback, personalized ranking and live recommendation updates.

**Bappy Ahmed** created the [original content-based recommender](https://github.com/entbappy/Movie-Recommender-System-Using-Machine-Learning). **Malhar Nikam** is credited in the original application for earlier updates. The [MIT license](LICENSE) retains the original copyright notice.

[TMDB 5000 dataset on Kaggle](https://www.kaggle.com/datasets/tmdb/tmdb-movie-metadata) · [Data sources and acknowledgments](docs/credits.md)

This product uses the TMDB API but is not endorsed or certified by TMDB.
