# Eguneko edukia

`eguneko.json` is updated every day before 07:00 (Europe/Madrid) by the GitHub Actions workflow `.github/workflows/eguneko.yml`, which runs `.github/scripts/eguneko.py`: it reads the day's Basque articles, asks an AI model for new words (any OpenAI-compatible API; by default Google Gemini). It needs the repository secret `AI_API_KEY`; optional repository variables `AI_BASE_URL` (default `https://generativelanguage.googleapis.com/v1beta/openai`) and `AI_MODEL` (default `gemini-3.5-flash`, with `gemini-3.5-flash-lite` as fallback) switch provider or model, validates them and pushes. It can also be run by hand from the Actions tab ("Run workflow"). Hitz Jokoa downloads it when it opens, keeps a copy for offline use and adds the new words and expressions to the game.

## Format

```json
{"version":1,"updated":"YYYY-MM-DD","days":[
  {"date":"YYYY-MM-DD",
   "sources":[{"site":"Berria","title":"…","url":"https://…"}],
   "words":[{"eu":"berrikuntza","es":"la innovación","cat":"Ekonomia","maila":3,"ex":"Own example sentence."}],
   "esaerak":[{"eu":"Buruz buru","es":"Cara a cara","gap":"buru","maila":3}]}
]}
```

- `maila`: 1 Jaizkibel (A1) · 2 Larrun (A2) · 3 Anboto (B1) · 4 Aizkorri (B2) · 5 Auñamendi (C1).
- `cat`: Etxea, Janaria, Gorputza, Animaliak, Denbora, Jendea, Hiria, Lanbideak, Aisia, Sentimenduak, Ekonomia, Gizartea, Politika, Kultura, Kirola, Ingurumena, Osasuna, Zientzia, Ikasketak.
- Keep every day in `days`: nothing is removed, so the file grows into a corpus of all the words added so far.
- `hitzak.txt`: every word already in the game (lowercase, one per line). Never add a word that is already listed; add the new ones to it.

## Rules for the daily task

1. Read 3–5 articles of the day, published in Basque on public sites: berria.eus, eitb.eus/eu, argia.eus, naiz.eus/eu, eu.wikipedia.org (featured article).
2. Choose 15–20 useful new words or set phrases (lemmas, Basque citation form with -a for nouns) across levels 2–5, plus 1–3 expressions or idioms if they appear.
   Aim for a hard mix: at most 3 words at level 2, and at least half at levels 4–5. Avoid transparent cognates of Spanish (e.g. kooperatiba, zibersegurtasuna, katalogatu) unless their meaning differs; prefer genuinely Basque words.
3. The Spanish translation must be accurate and unambiguous (`goiza` = la mañana, `bihar` = mañana). Use public dictionaries (Elhuyar, Euskaltzaindia) when unsure. Keep it short: one translation, no explanations in parentheses (the game shows the options side by side, and a longer option gives the answer away).
4. `ex` is an **original** short sentence written by the task. Never copy text from the articles. Store only the title and the link to each article.
5. For an esaera, `gap` must be one word that appears in `eu`.
6. Validate the JSON before pushing.

## Also updated daily by the same workflow

- **Eguneko bertsoa**: each day gets a `bertso` object (`t` text, `a` author, `y` year, `w` title, `g` glossary `[[eu, es], …]`, `url`) taken verbatim from Basque Wikisource. Only authors who died more than 80 years ago (public domain) or anonymous folk bertsos; `bertsoak.txt` lists the pages already used so they are not repeated.
- **Podcastak**: `podcastak.json` caches the last episodes of each podcast feed (GUAU, Podcast.eus, Tropela) so the web version can play them (browsers cannot read those RSS feeds directly).
- If today's words already exist, a later run keeps them (to preserve the player's progress) and only fills what is missing; run the workflow with `force` to regenerate everything.
