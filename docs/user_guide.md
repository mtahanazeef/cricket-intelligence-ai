# User guide
* **Overview** - headline numbers, top teams, live matches.
* **Match Predictor** - choose two teams (optionally venue/toss/date). You get probabilities, a confidence label and a
  chart of the features that pushed the estimate towards Team A (blue) or Team B (amber).
* **Live Matches** - scores with the source and last-updated time. For ODIs in progress you also see an in-play win
  probability. If the provider is unavailable you see the last verified data with a warning.
* **Teams** - sortable ratings and records; click a team for yearly win rate and opponents; compare two teams.
* **Players** - search a player; forecasts appear only when the underlying model was good enough in testing.
* **Tournament Simulator** - runs thousands of simulated tournaments. "SIMULATED" probabilities are estimates;
  "ACTUAL" standings are real completed results.
* **Standings** - actual standings from completed fixtures.
* **Prediction History** - every prediction ever made and, once known, the real result.
* **Model Analytics** - model comparison on unseen data, SHAP importance, live accuracy, drift, versions.
Predictions are statistical estimates, not guarantees. No account is needed.

## Adding a tournament (site owner)
Create `data/tournaments/<id>.json` (see `example-league.json`): groups, fixtures with `status`
(`scheduled`/`completed`), `winner` for completed ones, and `knockout.semifinals` seeds like `["A1","A4"]`.
Use the real fixture list from an official source and record it in `source`. Redeploy (or restart) to publish.
