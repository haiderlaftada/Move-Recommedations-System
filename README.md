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

> The first installation needs internet access. After setup, search and ranking run locally. The cards below are what you see without a TMDB key.

![CineSense search with the Interstellar results and the user's profile](docs/images/discover.png)

## One click, five picks

1. Enter a fresh **User ID** and leave the genre picker empty.
2. Select **Interstellar**, press **Show Recommendation** and scroll to **Recommended For You**.
3. Click ⭐ on **The Martian**. Compare the same row again.

![The personal ranking before and after a favorite. Apollo 13 moves from fifth to first while Silent Running moves from first to third.](docs/images/ranking.svg)

*The Martian* leaves the list because you've already marked it as a favorite. Its stronger signal gives more weight to similar films. *Moon* enters at number two. These are results from the bundled catalog with a fresh profile. A returning viewer can get a different order.

<details>
<summary><strong>See the app immediately after the click</strong></summary>

![Personalized results and the Because You Favorited The Martian row](docs/images/feedback.png)

</details>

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

<details>
<summary><strong>Rebuild the model from CSV files</strong></summary>

Run these commands from the project root in an activated Python 3.12 environment.

```bash
python -m pip install -r requirements-model.txt
python -m jupyterlab Model.ipynb
```

Run all cells in order. The notebook joins movies and credits by **TMDB ID** so remakes keep their own cast and year. It combines overview, genres, keywords, cast and director, applies Porter stemming, builds a 5,000-feature count vocabulary and computes cosine similarities.

The last cell writes `artifacts/catalog.json.gz` and `artifacts/similarity.npz`. Keep these files together. Restart the app to reload them, then run `python -m pytest -q`.

</details>

<details>
<summary><strong>Enable TMDB posters</strong></summary>

Set your own TMDB API key in the same terminal before launching. In Windows PowerShell, run

```powershell
$env:TMDB_API_KEY = "YOUR_OWN_KEY"
.\run.bat
```

On macOS or Linux, run

```bash
TMDB_API_KEY="YOUR_OWN_KEY" bash run.sh
```

Keep credentials out of version control. Poster URLs are cached for up to 24 hours. Without a key, CineSense uses local genre cards.

</details>

<details>
<summary><strong>Fix startup issues or try a clean profile</strong></summary>

- **Python missing** — Install Python 3.12, enable PATH during Windows setup and reopen the terminal.
- **Missing or mismatched catalog** — Restore both files from the ZIP or rebuild them together.
- **Fresh recommendations** — Enter an unused nickname. A nickname is a profile selector, so anyone using the same name on the same installation shares its history.
- **Moving computers** — Copy the project without `.venv`. To keep personal history, privately transfer `artifacts/interactions.db` with the app stopped. Do not commit it.

</details>

## Credits

**Haider Lafta Dakhil** developed the CineSense edition, extending the original search with persistent feedback, personalized ranking and live recommendation updates.

**Bappy Ahmed** created the [original content-based recommender](https://github.com/entbappy/Movie-Recommender-System-Using-Machine-Learning). **Malhar Nikam** is credited in the original application for earlier updates. The [MIT license](LICENSE) retains the original copyright notice.

[TMDB 5000 dataset on Kaggle](https://www.kaggle.com/datasets/tmdb/tmdb-movie-metadata) · [Data sources and acknowledgments](docs/credits.md)

This product uses the TMDB API but is not endorsed or certified by TMDB.
