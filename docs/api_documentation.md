# API documentation
Interactive docs: `/docs` (OpenAPI). Admin routes are intentionally excluded from the schema.
Errors: `{"error": "...", "message": "..."}` with 400/404/422/429/503/504; unexpected errors return only a request id.
Rate limits: `RATE_LIMIT_PER_MINUTE` per IP (default 60); POST endpoints also `HEAVY_RATE_LIMIT_PER_MINUTE` (10).

## Public
| Method & path | Notes |
|---|---|
| `GET /health`, `GET /health/ready` | liveness / DB readiness |
| `GET /api/meta` | counts, latest match, sources, disclaimer |
| `GET /api/teams?min_matches=20` | Elo, record, form |
| `GET /api/teams/{team}` | by-opponent and by-year records |
| `GET /api/teams/compare?a=&b=` | both teams, head-to-head, model estimate |
| `GET /api/matches?team=&limit=&offset=` | historical results (limit <= 100) |
| `POST /api/predict` | body below; stores the prediction |
| `GET /api/predictions?limit=&offset=` | public history with outcomes |
| `GET /api/players?q=` / `GET /api/players/{name}` | search; career + gated forecasts |
| `GET /api/tournaments` / `GET /api/tournaments/{id}/standings` | actual standings |
| `POST /api/tournaments/{id}/simulate` | `{"n": 1000..20000}`; cached 1 h |
| `GET /api/live` / `GET /api/live/stream` | cached live data / SSE (closes ~5 min, client reconnects) |
| `GET /api/models` / `GET /api/monitoring` | public model reports / monitoring summary |

```json
POST /api/predict
{"team_a": "India", "team_b": "Australia", "venue": "optional", "toss_winner": "India",
 "toss_decision": "bat", "match_date": "2026-12-20"}
-> {"prob_a": 0.57, "prob_b": 0.43, "confidence": {"label": "low", "score": 0.14},
    "model": {"id": 3, "algorithm": "xgboost"}, "explanation": {"method": "shap", "top": [...]},
    "warnings": [], "prediction_id": "...", "disclaimer": "Statistical estimate, not a guarantee."}
```
(Numbers above are only an illustration of the shape.)

## Admin (header `Authorization: Bearer <ADMIN_SECRET>`)
`GET /api/admin/status|config|models|logs`, `GET /api/admin/models/compare?a=&b=`,
`POST /api/admin/models/{id}/activate {"force": false}`,
`POST /api/admin/jobs/{sync-live|sync-history|train|pipeline}` (202; runs in a separate process; 409 if already running),
`POST /api/admin/maintenance {"action": "prune_sync_logs|prune_live_matches|analyze", "days": 30}`.
Five failed attempts from an IP lock it out for 5 minutes. Admin is disabled entirely unless `ADMIN_SECRET` has >= 24 characters.
