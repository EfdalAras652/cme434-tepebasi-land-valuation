# %% [markdown]
# # 04 - Model development, tuning and spatial cross-validation
# CME434 — A GIS and ML-Based Land Parcel Valuation System for Decision Support
# Members: Efdal Onur Aras, Hakan Bolat, Furkan Mortaş — Supervisor: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab
#
# * Models: Random Forest, XGBoost, LightGBM; target log(TL/m²)
# * Hyper-parameter tuning: every parameter combination is retrained and scored
# * Spatial (block) CV: 6 KMeans blocks of the coordinates, leave-one-block-out
# * Metrics: R² and RMSE in TL/m² (+ MAE, R² on log scale); SHAP for the best model

# %%
import os, sys, json
from pathlib import Path
import numpy as np, pandas as pd, joblib
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()))
from valuation.modeling import spatial_blocks, tune_all, comparison_table, make_model, N_BLOCKS

BASE = Path(os.environ.get("CME434_BASE", "/content/drive/MyDrive/CME434"))
OUT = BASE / "outputs"; MOD = OUT / "models"; MOD.mkdir(parents=True, exist_ok=True)

data = pd.read_csv(OUT / "regression_dataset.csv")
ID_COLS = ["ilan_no", "latitude", "longitude", "x", "y", "unit_tl_m2"]
FEATURES = [c for c in data.columns if c not in ID_COLS]
X, y = data[FEATURES].astype(float), data["unit_tl_m2"].values
print(f"{len(data)} listings, {len(FEATURES)} features")

# %% [markdown]
# ## Spatial blocks

# %%
blocks = spatial_blocks(data[["x", "y"]].values, N_BLOCKS)
print("Listings per block:", np.bincount(blocks).tolist())
fig, ax = plt.subplots(figsize=(7, 6))
ax.scatter(data.x, data.y, c=blocks, cmap="tab10", s=18)
ax.set_title(f"Spatial CV blocks (KMeans, k = {N_BLOCKS})"); ax.set_aspect("equal"); ax.set_axis_off()
plt.savefig(MOD / "cv_blocks.png", dpi=150, bbox_inches="tight"); plt.show()

# %% [markdown]
# ## Hyper-parameter tuning with spatial CV (all combinations are retrained)

# %%
tuning, best = tune_all(X, y, blocks)
tuning.round(4).to_csv(MOD / "tuning_results.csv", index=False)
comp = comparison_table(best)
comp.round(4).to_csv(MOD / "model_comparison.csv", index=False)
print("\nModel comparison (spatial block CV):")
print(comp[["model", "R2_TL", "RMSE_TL_m2", "MAE_TL_m2", "R2_log", "RMSE_fold_sd", "best_params"]]
      .round(3).to_string(index=False))

# %% [markdown]
# ## Best model: final fit, observed vs predicted

# %%
best_name = comp.iloc[0]["model"]
params = best[best_name]["params"]
final = make_model(best_name, params).fit(X, np.log(y))
oof = pd.DataFrame({"id": np.arange(1, len(data) + 1), "x": data.x, "y": data.y,
                    "unit_tl_m2": y, "cv_block": blocks})
for n, b in best.items():
    oof[f"pred_{n}"] = np.exp(b["oof"]).round(1)
oof.to_csv(MOD / "oof_predictions.csv", index=False)
p = np.exp(best[best_name]["oof"])
fig, ax = plt.subplots(figsize=(6, 6))
ax.scatter(y, p, s=14, alpha=0.7)
lim = [min(y.min(), p.min()), max(y.max(), p.max())]
ax.plot(lim, lim, "k--", lw=1); ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("Observed TL/m²"); ax.set_ylabel("Predicted TL/m² (spatial CV)")
ax.set_title(f"{best_name}: R² = {best[best_name]['res']['R2_TL']:.2f}, "
             f"RMSE = {best[best_name]['res']['RMSE_TL_m2']:,.0f} TL/m²")
plt.savefig(MOD / "observed_vs_predicted.png", dpi=150, bbox_inches="tight"); plt.show()

# %% [markdown]
# ## SHAP explanation of the best model

# %%
import shap
sv = shap.TreeExplainer(final).shap_values(X)
shap.summary_plot(sv, X, show=False, max_display=20)
plt.title(f"SHAP – {best_name} (log TL/m²)"); plt.tight_layout()
plt.savefig(MOD / "shap_summary.png", dpi=150, bbox_inches="tight"); plt.show()
shap.summary_plot(sv, X, plot_type="bar", show=False, max_display=20)
plt.tight_layout(); plt.savefig(MOD / "shap_bar.png", dpi=150, bbox_inches="tight"); plt.show()
imp = pd.Series(np.abs(sv).mean(0), index=FEATURES).sort_values(ascending=False)
imp.round(5).to_csv(MOD / "shap_importance.csv", header=["mean_abs_shap"])
print(imp.head(15).round(4).to_string())

# %%
joblib.dump(final, MOD / "best_model.joblib")
meta = {"model": best_name, "params": params, "target": "log(unit_tl_m2)", "n_samples": int(len(data)),
        "features": FEATURES, "cv": f"spatial KMeans blocks, k = {N_BLOCKS}", "feature_resolution_m": 30,
        "metrics": best[best_name]["res"], "trained_at": pd.Timestamp.now().isoformat(timespec="seconds")}
json.dump(meta, open(MOD / "model_meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("Saved", MOD)
