# ML methodology

## Pre-match model
* **Target:** Team 1 (first-listed team) wins; ties/no-results excluded from training.
* **Features** (all computed *before* the match): Elo difference (K=24, start 1500), recent form (last 5 / 10,
  shrunk to 0.5), head-to-head rate over the last 10 meetings and its sample size, experience (log matches played),
  rest days (capped at 30), toss winner, whether Team 1 bats first (when toss known), venue "bat-first win rate"
  (shrunk). Unknown toss -> 0.
* **Split:** chronological 60% train / 20% validation / 20% test. No shuffling.
* **Tuning:** small grids per algorithm scored by log loss with `TimeSeriesSplit(4)` on the train block.
* **Candidates:** Logistic Regression (standardised), Random Forest, XGBoost (skipped with a warning if not installed).
* **Selection:** lowest *raw* validation log loss.
* **Calibration:** Platt (sigmoid) scaling fitted on the validation block; test metrics reported raw and calibrated.
* **Baselines on the same test block:** coin flip (0.5) and Elo-only probability.
* **Promotion rules** (`ml/train.py: PROMOTION`): test set >= 100 matches; beat coin-flip log loss; not worse than
  Elo-only by more than 0.002; and if a model is already active, beat it on the same test block by >= 0.002 log loss.
  Failing candidates are stored as `rejected` with reasons.
* **Confidence label:** distance of the probability from 50%. It is not a statement about correctness.
* **Order symmetry:** the served probability averages the (A,B) and (B,A) feature orderings.
* **Expectations:** international cricket is noisy. Elo-style models typically land only modestly above coin-flip
  accuracy. Report what *your* data gives; the code never hard-codes metrics.

## Explanations (SHAP)
Linear models: `LinearExplainer` (or exact coefficient x standardised value if SHAP is absent). Trees:
`TreeExplainer`. Contributions are in the raw model's output units, positive favouring Team A. Global importance is
the mean absolute contribution on a background sample stored with the model.

## In-play model
Separate models for innings 1 and 2, trained on over-end states from matches with a normal 50-over structure
(DLS/reduced matches excluded). Innings 2 features: balls left, runs needed, wickets left, current and required run
rate, their gap, last-5-over rate, target, pre-match Elo difference. Innings 1: balls bowled, runs, wickets, run rate,
last-5-over rate, Elo difference. Candidates: Logistic Regression and HistGradientBoosting; same chronological
protocol with whole matches kept together; Platt calibration.
**Limits:** ties/no-results are not modelled (returned as null). The live feed used here lacks ball-by-ball detail,
so the "recent scoring trend" is approximated by the current run rate.

## Player models
Targets: runs, strike rate (>= 10 balls), wickets, economy (>= 12 balls bowled). Features: career mean, last-5 and
last-10 mean, count and std of *prior* innings (>= 8 required). Candidates: Ridge, Random Forest, Gradient Boosting.
A target is exposed only if the best model beats the better of "career average" and "last-10 average" by >= 1% MAE on
a chronological test block of >= 150 rows. Otherwise the API says it is unavailable. Missing stats are never invented.

## Simulator
Completed fixtures use real results; remaining fixtures are sampled with probabilities from the active pre-match model
(neutral venue, no toss). Ranking: points, wins, net-run-rate proxy, random. NRR is a rough random-margin proxy
because the model predicts winners, not margins. Supported shape: league/groups -> semi-finals -> final. Other formats
(Super 8/Super 12, reserve days, official tie-breakers beyond those above) need engine changes.

## Monitoring
Prediction volume; accuracy/Brier/log loss over predictions whose outcome was recorded; per-version breakdown;
PSI drift of each feature (last 500 predictions vs training deciles: <0.1 stable, 0.1-0.25 moderate, >0.25 high);
sync failures (7 days); provider availability (last 50 sync-live runs).
