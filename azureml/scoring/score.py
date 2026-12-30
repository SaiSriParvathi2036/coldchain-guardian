"""Scoring script for the Azure ML managed online endpoint.
Input : {"data": [[<15 feature values in the order of model/meta.json>], ...]}   (null = missing)
Output: {"risk": [0.93, ...]}   (probability of silent failure)
"""
import json
import os
import warnings

import joblib
import numpy as np

warnings.filterwarnings("ignore", message="X does not have valid feature names")
model = None
meta = None


def _find(root, name):
    for r, _, files in os.walk(root):
        if name in files:
            return os.path.join(r, name)
    raise FileNotFoundError(name)


def init():
    global model, meta
    root = os.environ["AZUREML_MODEL_DIR"]
    model = joblib.load(_find(root, "model.joblib"))
    meta = json.load(open(_find(root, "meta.json")))


def run(raw_data):
    data = json.loads(raw_data)["data"]
    x = np.array([[np.nan if v is None else float(v) for v in row] for row in data], dtype=float)
    return {"risk": [round(float(p), 4) for p in model.predict_proba(x)[:, 1]]}
