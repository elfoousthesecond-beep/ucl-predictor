# UCL Monte Carlo API — league-phase prototype

Python 3.10+. Run from this directory:

```
python -m pip install -r requirements.txt
python demo.py
```

The demo uses 36 fictional clubs, not current predictions. It checks that the probabilities sum to the correct number of teams advancing at each stage.

To use real fixtures, obtain a token from football-data.org and set the environment variable `FOOTBALL_DATA_TOKEN`. Put a permitted ClubElo CSV with columns `Club,Elo,Golo` in `ratings.csv`, or set `CLUBELO_CSV_URL` to an authorized CSV endpoint (and `CLUBELO_TOKEN` if that endpoint uses bearer authentication). Set `aliases.json` to a JSON object mapping football-data team names to ClubElo club names wherever they differ. No ratings are bundled. Never commit credentials.

```
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs or /predictions or /status. Probabilities are fractions (0.25 means 25%). `SIMULATIONS` defaults to 100000, `REFRESH_SECONDS` to 900. Data are checked every refresh and unchanged inputs are cached in memory. A failed refresh keeps the previous snapshot and labels it stale. Run one worker. Host continuously yourself for unattended updates.

Limitations: league-phase only; once actual knockout pairings are known the application refuses to generate new forecasts rather than disregard them. Future draw and home-leg order are approximated; league tie-breaks omit disciplinary records and club coefficients (random final tie-break). Poisson parameters and home advantage are illustrative and not backtested; shootouts are 50/50. Team rating and fixture endpoints have not been authenticated or integration-tested. Check provider terms and access rights. The ClubElo public CSV endpoint has reported authentication restrictions; this project does not bypass them. Do not interpret demo results as real forecasts.

Golo model: expected total goals = Golo home + Golo away; Elo and home advantage split that total through the existing logistic model. This is an explicit heuristic, not a verified ClubElo formula. Missing Golo causes refresh failure rather than silently inventing ratings. Changes to Golo trigger recomputation. Demo Golo values are fictional.

## Market blend (winner odds only)

The champion probability is blended: `champion = 0.75 × market + 0.25 × model` (`MARKET_WEIGHT`, default 0.75). Top 8 / playoff / R16 / QF / SF / final stay model-only. Each team also gets `champion_model` and `champion_market`, and the output has a `market_blend` block (source, weights, unpriced teams).

Odds sources, in order:
1. **The Odds API** when `ODDS_API_KEY` is set (GitHub secret `ODDS_API_KEY` in the workflow). Uses `ODDS_BOOKMAKER` (default `pinnacle`); if that book has no winner market it falls back to the median of the other books and says so. The Champions League winner sport key is looked up automatically from the provider's sports list; set `ODDS_SPORT_KEY` to override.
2. **`odds.csv`** (`Team,Odds`, decimal odds) — Pinnacle UCL 2026/27 Winner prices, updated by hand. The Odds API has no UCL winner market, so this is the source in practice.
3. Neither: model only.

Odds are de-vigged with the power method. Odds team names are matched to football-data names after normalisation; any that don't match stop the refresh — add them to `odds_aliases.json` (`{"odds name": "football-data name"}`). Teams the market doesn't price are excluded: winner probability 0, `priced: false`, and left out of the dashboard tables. The model's winner probabilities are rescaled over the priced teams so the blend still sums to 100%.

`node update_odds.js` refreshes `odds.csv` from Pinnacle's public Champions League page (unofficial; may break if Pinnacle changes its site). A scheduled Claude task runs it every 2 hours and commits changes to main; a change to `odds.csv` triggers a new prediction run.

## Match odds (home / draw / away)

`update_odds.js` also writes `match_odds.csv`: Pinnacle 1X2 prices for every upcoming senior match involving a Champions League club (UCL, domestic league and cup games; youth and women's games are skipped). Each match is blended `0.75 × de-vigged Pinnacle + 0.25 × model`, where the model is the Elo + Golo Poisson model (`engine.outcome_probs`). For unplayed **Champions League** fixtures the blend also feeds the simulation: expected goals are refitted (`engine.fit_lambdas`) so the simulated home/draw/away chances equal the blended ones, which moves top-8 / playoff / winner chances. Other competitions are shown in the dashboard only.

Club names: UCL clubs use `odds_aliases.json`; other clubs are matched to ClubElo names exactly, after normalisation, or via `club_aliases.json` (`{"Pinnacle name": "ClubElo name"}`). Clubs with no match are listed as `UNRATED` in the run log, with suggestions, and shown with Pinnacle odds only.

## Home advantage (ClubElo)

Home advantage follows ClubElo's current values, read on every refresh by `hfa.py` (ClubElo updates them over time and does not publish them as a download, so they are read from its club pages' match tables): one value for the Champions League (used for every UCL game in the simulation, knockout legs and the final host included, and in the match table) and one per country for domestic games (the country of the Champions League club involved). Neutral-venue super cups use 0. If ClubElo can't be read, the refresh fails rather than guessing. `engine.HOME_ADVANTAGE` (74) is only the default for the demo.
