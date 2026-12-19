"""Model training, spatial (block) cross-validation, tuning and the model registry."""
from __future__ import annotations

import itertools
import json
import time
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor

N_BLOCKS = 6


def make_model(name: str, params: dict):
    if name == "RandomForest":
        return RandomForestRegressor(random_state=42, n_jobs=-1, **params)
    if name == "XGBoost":
        return XGBRegressor(random_state=42, n_jobs=-1, subsample=0.8, colsample_bytree=0.8, **params)
    if name == "LightGBM":
        return LGBMRegressor(random_state=42, n_jobs=-1, verbose=-1, subsample=0.8, subsample_freq=1,
                             colsample_bytree=0.8, min_child_samples=10, **params)
    raise ValueError(name)


GRIDS = {
    "RandomForest": {"n_estimators": [300, 600], "max_depth": [None, 12],
                     "min_samples_leaf": [1, 3], "max_features": [0.5]},
    "XGBoost": {"n_estimators": [300, 600], "max_depth": [3, 5], "learning_rate": [0.03, 0.1]},
    "LightGBM": {"n_estimators": [300, 600], "num_leaves": [15, 31], "learning_rate": [0.03, 0.1]},
}


def spatial_blocks(xy: np.ndarray, k: int = N_BLOCKS) -> np.ndarray:
    """Spatial blocks for cross-validation: KMeans clusters of the projected coordinates."""
    return KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(xy)


def spatial_cv(name: str, params: dict, X: pd.DataFrame, y_tl: np.ndarray, blocks: np.ndarray):
    """Leave-one-block-out CV. The model learns log(TL/m2); metrics are in TL/m2."""
    y_log = np.log(y_tl)
    oof = np.zeros(len(X))
    fold_rmse, fold_r2 = [], []
    for b in np.unique(blocks):
        tr, te = blocks != b, blocks == b
        m = make_model(name, params).fit(X[tr], y_log[tr])
        oof[te] = m.predict(X[te])
        pt = np.exp(oof[te])
        fold_rmse.append(mean_squared_error(y_tl[te], pt) ** 0.5)
        fold_r2.append(r2_score(y_tl[te], pt) if te.sum() > 1 else np.nan)
    pt = np.exp(oof)
    res = {"R2_TL": r2_score(y_tl, pt), "RMSE_TL_m2": mean_squared_error(y_tl, pt) ** 0.5,
           "MAE_TL_m2": mean_absolute_error(y_tl, pt), "R2_log": r2_score(y_log, oof),
           "RMSE_fold_mean": float(np.mean(fold_rmse)), "RMSE_fold_sd": float(np.std(fold_rmse)),
           "R2_TL_fold_mean": float(np.nanmean(fold_r2))}
    return {k: float(v) for k, v in res.items()}, oof


def tune_all(X: pd.DataFrame, y_tl: np.ndarray, blocks: np.ndarray, grids: dict = GRIDS, log=print):
    """Grid search for every model with spatial CV. Returns (tuning table, best per model)."""
    rows, best = [], {}
    for name, grid in grids.items():
        for combo in itertools.product(*grid.values()):
            params = dict(zip(grid, combo))
            t0 = time.time()
            res, oof = spatial_cv(name, params, X, y_tl, blocks)
            rows.append({"model": name, "params": json.dumps(params), **res,
                         "seconds": round(time.time() - t0, 1)})
            if name not in best or res["RMSE_TL_m2"] < best[name]["res"]["RMSE_TL_m2"]:
                best[name] = {"params": params, "res": res, "oof": oof}
        log(f"{name}: best {best[name]['params']} -> R2 = {best[name]['res']['R2_TL']:.3f}, "
            f"RMSE = {best[name]['res']['RMSE_TL_m2']:,.0f} TL/m2")
    return pd.DataFrame(rows), best


def comparison_table(best: dict) -> pd.DataFrame:
    return (pd.DataFrame([{"model": n, "best_params": json.dumps(b["params"]), **b["res"]}
                          for n, b in best.items()]).sort_values("RMSE_TL_m2").reset_index(drop=True))


def predict_tl(model, X: pd.DataFrame) -> np.ndarray:
    return np.exp(model.predict(X[model_features(model)]))


def model_features(model) -> list:
    if hasattr(model, "feature_names_in_"):
        return list(model.feature_names_in_)
    if hasattr(model, "feature_name_"):
        return list(model.feature_name_)
    return list(model.get_booster().feature_names)


# ----------------------------------------------------------------------------- registry
class Registry:
    """Versioned models on disk: models/registry.json + models/<version>.joblib."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "registry.json"
        self.entries = json.loads(self.path.read_text("utf-8")) if self.path.exists() else []

    def save(self, model, meta: dict) -> dict:
        version = f"v{len(self.entries) + 1}"
        meta = {"version": version, "trained_at": datetime.now().isoformat(timespec="seconds"), **meta}
        joblib.dump(model, self.folder / f"{version}.joblib")
        self.entries.append(meta)
        self.path.write_text(json.dumps(self.entries, ensure_ascii=False, indent=2), "utf-8")
        return meta

    @property
    def latest(self) -> dict | None:
        return self.entries[-1] if self.entries else None

    def load(self, version: str | None = None):
        version = version or self.latest["version"]
        return joblib.load(self.folder / f"{version}.joblib")
