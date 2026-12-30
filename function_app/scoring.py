"""Scoring logic for ColdChain Guardian (pure Python, no Azure dependencies, easy to test)."""
import json
import math
import os
import warnings

import joblib
import numpy as np

warnings.filterwarnings("ignore", message="X does not have valid feature names")
_HERE = os.path.dirname(os.path.abspath(__file__))
_state = {}


def load_model():
    """Load the bundled model once per process."""
    if "model" not in _state:
        with open(os.path.join(_HERE, "model", "meta.json")) as f:
            _state["meta"] = json.load(f)
        _state["model"] = joblib.load(os.path.join(_HERE, "model", "model.joblib"))
    return _state["model"], _state["meta"]


def threshold():
    _, meta = load_model()
    return float(os.environ.get("RISK_THRESHOLD") or meta["threshold"])


def feature_vector(event, features):
    """Event dict -> list of floats (missing or null values become NaN; the model imputes them)."""
    out = []
    for name in features:
        v = event.get(name)
        out.append(float("nan") if v is None or v == "" else float(v))
    return out


def risk_local(event):
    model, meta = load_model()
    x = np.array([feature_vector(event, meta["features"])], dtype=float)
    return float(model.predict_proba(x)[0, 1])


def risk_endpoint(event):
    """Optional: call the Azure ML managed online endpoint."""
    import requests  # imported here so local tests do not need it

    _, meta = load_model()
    r = requests.post(
        os.environ["ENDPOINT_URL"],
        json={"data": [feature_vector(event, meta["features"])]},
        headers={"Authorization": "Bearer " + os.environ["ENDPOINT_KEY"]},
        timeout=10,
    )
    r.raise_for_status()
    return float(r.json()["risk"][0])


def get_risk(event):
    """Returns (risk, source). Uses the Azure ML endpoint if configured, otherwise the bundled model."""
    if os.environ.get("ENDPOINT_URL") and os.environ.get("ENDPOINT_KEY"):
        try:
            return risk_endpoint(event), "azureml-endpoint"
        except Exception:
            pass  # endpoint down or deleted: fall back to the bundled model
    return risk_local(event), "bundled-model"


def status_for(risk, thr=None):
    thr = threshold() if thr is None else thr
    if risk >= thr:
        return "CRITICAL"
    if risk >= thr / 2:
        return "WARNING"
    return "OK"


def reasons(event):
    """Plain-language contributing factors for the alert email (simple cold-chain rules)."""
    def g(k):
        v = event.get(k)
        return None if v is None else float(v)

    out = []
    if g("temp_max_c") is not None and g("temp_max_c") > 8:
        out.append("peak temperature %.1f C (limit 8 C)" % g("temp_max_c"))
    if g("temp_min_c") is not None and g("temp_min_c") < 2:
        out.append("minimum temperature %.1f C (limit 2 C)" % g("temp_min_c"))
    if g("door_opens") is not None and g("door_opens") >= 15:
        out.append("%d door openings" % g("door_opens"))
    if g("transit_days") is not None and g("transit_days") >= 7:
        out.append("long transit (%.1f days)" % g("transit_days"))
    if g("temp_std_c") is not None and g("temp_std_c") >= 2:
        out.append("unstable temperature (std %.1f C)" % g("temp_std_c"))
    if g("sensor_gap_hours") is not None and g("sensor_gap_hours") >= 3:
        out.append("%.1f h sensor gap" % g("sensor_gap_hours"))
    return out or ["combined sensor pattern (no single rule exceeded)"]


def clean(value):
    """Make a dict JSON/Cosmos safe: NaN -> None."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value
