from __future__ import annotations

import uuid
from datetime import date as date_t
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from app.db.models import Prediction
from app.ml.explain import explain_row
from app.ml.train import predict_bundle
from . import ratings, registry
from .errors import NotFoundError, UnavailableError


def _confidence(p: float) -> dict:
    d = abs(p - 0.5) * 2
    return {"score": round(d, 3), "label": "high" if d >= 0.5 else "medium" if d >= 0.2 else "low",
            "meaning": "Distance of the probability from a 50/50 toss-up; not a guarantee."}


def predict_prematch(db: Session, a: str, b: str, venue=None, toss_winner=None, toss_decision=None,
                     match_date: date_t | None = None, save: bool = True) -> dict:
    vid, bundle = registry.get_active(db, "prematch")
    if bundle is None:
        raise UnavailableError("No active prediction model yet. An administrator must train one first.")
    st, _ = ratings.get_state(db)
    for t in (a, b):
        if t not in st.played:
            raise NotFoundError(f"Unknown team: {t}")
    if a == b:
        raise ValueError("Choose two different teams")
    when = match_date or datetime.now(timezone.utc).date()
    f_ab = st.features_for(a, b, when, venue, toss_winner, toss_decision)
    f_ba = st.features_for(b, a, when, venue, toss_winner, toss_decision)
    p_ab = float(predict_bundle(bundle, pd.DataFrame([f_ab]))[0])
    p_ba = float(predict_bundle(bundle, pd.DataFrame([f_ba]))[0])
    p = 0.5 * (p_ab + (1 - p_ba))  # order-symmetric
    try:
        expl = explain_row(bundle, f_ab)
    except Exception:
        expl = None
    warnings = [f"{t} has only {st.played[t]} recorded ODIs; estimate is less reliable."
                for t in (a, b) if st.played[t] < 20]
    out = {"team_a": a, "team_b": b, "prob_a": p, "prob_b": 1 - p, "confidence": _confidence(p),
           "model": {"id": vid, "algorithm": bundle["name"]}, "explanation": expl, "warnings": warnings,
           "features": f_ab, "generated_at": datetime.now(timezone.utc).isoformat(),
           "disclaimer": "Statistical estimate, not a guarantee."}
    if save:
        pid = str(uuid.uuid4())
        db.add(Prediction(id=pid, model_version_id=vid, team_a=a, team_b=b, match_date=when, venue=venue,
                          inputs={"toss_winner": toss_winner, "toss_decision": toss_decision},
                          features={k: float(v) for k, v in f_ab.items()}, prob_a=p, explanation=expl))
        db.commit()
        out["prediction_id"] = pid
    return out


def neutral_prob_fn(db: Session):
    """Return f(a, b) -> P(a beats b) at a neutral venue, no toss info (used by the simulator)."""
    _, bundle = registry.get_active(db, "prematch")
    if bundle is None:
        raise UnavailableError("No active prediction model yet.")
    st, _ = ratings.get_state(db)
    today = datetime.now(timezone.utc).date()
    cache: dict = {}

    def f(a: str, b: str) -> float:
        if (a, b) not in cache:
            X = pd.DataFrame([st.features_for(a, b, today), st.features_for(b, a, today)])
            pr = predict_bundle(bundle, X)
            cache[(a, b)] = float(0.5 * (pr[0] + 1 - pr[1]))
        return cache[(a, b)]
    return f
