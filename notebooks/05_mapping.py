# %% [markdown]
# # 05 - Land value map (30 m grid), price index and web-app assets
# CME434 — A GIS and ML-Based Land Parcel Valuation System for Decision Support
# Members: Efdal Onur Aras, Hakan Bolat, Furkan Mortaş — Supervisor: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab
#
# The best model predicts TL/m² for every 30 m cell of Tepebaşı for a *reference parcel*
# (median area, most common imar and tapu, emsal/gabari not given). The price index is the
# prediction divided by the study-area median × 100.

# %%
import os, sys, json, shutil
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd, joblib, rasterio
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()))
from valuation import config as C
from valuation.features import FeatureStack, ad_features, add_xy, design_matrix
from valuation.modeling import Registry, make_model, spatial_blocks, spatial_cv

BASE = Path(os.environ.get("CME434_BASE", "/content/drive/MyDrive/CME434"))
OUT = BASE / "outputs"; MOD = OUT / "models"
model = joblib.load(MOD / "best_model.joblib")
meta = json.load(open(MOD / "model_meta.json", encoding="utf-8"))
cats = json.load(open(OUT / "categories.json", encoding="utf-8"))
listings = pd.read_csv(OUT / "listings_public.csv")
boundary = gpd.read_file(BASE / "Tepebasi_boundary.geojson").to_crs(C.CRS_M)

# reference parcel
REF = {"area_m2": float(listings.area_m2.median()),
       "zoning_status": listings.zoning_status.mode()[0],
       "deed_status": listings.deed_status.mode()[0] if listings.deed_status.notna().any() else np.nan,
       "far_kaks": np.nan, "gabari": np.nan}
print("Reference parcel:", REF)

# %%
def predict_grid(stack: FeatureStack, ref: dict, chunk: int = 200_000):
    mask = stack.boundary_mask(boundary)
    grid = stack.grid_frame(mask)
    ad = ad_features(pd.DataFrame([ref] * len(grid)), cats)
    X = pd.concat([ad.reset_index(drop=True), grid[stack.names].reset_index(drop=True)], axis=1)
    X = X[meta["features"]]
    pred = np.concatenate([np.exp(model.predict(X.iloc[i:i + chunk])) for i in range(0, len(X), chunk)])
    out = np.full((stack.height, stack.width), np.nan, "float32")
    out[grid._row.values, grid._col.values] = pred
    return out

stack30 = FeatureStack(str(OUT / "feature_stack_30m.tif"))
value = predict_grid(stack30, REF)
median = float(np.nanmedian(value))
index = value / median * 100
prof = dict(driver="GTiff", height=stack30.height, width=stack30.width, count=1, dtype="float32",
            crs=stack30.crs, transform=stack30.transform, nodata=np.nan, compress="deflate", predictor=3)
for name, arr, desc in [("value_map_30m.tif", value, "predicted TL/m2 (reference parcel)"),
                        ("price_index_30m.tif", index, "price index, study-area median = 100")]:
    with rasterio.open(OUT / name, "w", **prof) as dst:
        dst.write(arr, 1); dst.set_band_description(1, desc)
print(f"Cells: {np.isfinite(value).sum():,} | median {median:,.0f} TL/m² | "
      f"P5–P95: {np.nanpercentile(value, 5):,.0f}–{np.nanpercentile(value, 95):,.0f} TL/m²")

# %%
ext = [stack30.transform.c, stack30.transform.c + stack30.width * stack30.res,
       stack30.transform.f - stack30.height * stack30.res, stack30.transform.f]
fig, axes = plt.subplots(1, 2, figsize=(16, 7))
im = axes[0].imshow(value, extent=ext, cmap="viridis",
                    norm=LogNorm(vmin=np.nanpercentile(value, 2), vmax=np.nanpercentile(value, 98)))
plt.colorbar(im, ax=axes[0], shrink=0.7, label="Predicted TL/m² (log scale)")
axes[0].set_title(f"Predicted land value (30 m), {meta['model']}\nreference parcel: "
                  f"{REF['area_m2']:,.0f} m², {REF['zoning_status']}")
im2 = axes[1].imshow(index, extent=ext, cmap="RdYlBu_r", vmin=0, vmax=300)
plt.colorbar(im2, ax=axes[1], shrink=0.7, label="Price index (median = 100)")
axes[1].set_title("Land price index (study-area median = 100)")
for a in axes:
    boundary.boundary.plot(ax=a, color="black", linewidth=0.8); a.set_axis_off()
fig.suptitle(f"{C.PROJECT_TITLE}\n{', '.join(C.MEMBERS)} — Supervisor: {C.SUPERVISOR}", fontsize=10)
plt.tight_layout(); plt.savefig(OUT / "land_value_map.png", dpi=200); plt.show()

# %% [markdown]
# ## Web-app assets
# The app runs on a 90 m feature stack (same features, block-averaged) so that maps, scenarios
# and retraining are fast on a free host. Version v1 of the app model is trained here with the
# best model type and parameters, on the 90 m features, and scored with the same spatial CV.

# %%
APP = OUT / "app_assets"
(APP / "data").mkdir(parents=True, exist_ok=True); (APP / "models").mkdir(parents=True, exist_ok=True)
stack90 = FeatureStack(str(OUT / "feature_stack_90m.tif"))
lst = add_xy(listings)
X90 = design_matrix(lst, stack90, cats)[meta["features"]]
y = lst.unit_tl_m2.values
blocks = spatial_blocks(lst[["x", "y"]].values)
res, _ = spatial_cv(meta["model"], meta["params"], X90, y, blocks)
m90 = make_model(meta["model"], meta["params"]).fit(X90, np.log(y))
for f in (APP / "models").glob("*"):
    f.unlink()
reg = Registry(APP / "models")
reg.save(m90, {"model": meta["model"], "params": meta["params"], "features": meta["features"],
               "n_samples": int(len(lst)), "metrics": res, "note": "initial model (notebook 05, 90 m features)"})
print("App model v1 spatial CV:", {k: round(v, 3) for k, v in res.items()})
json.dump(cats, open(APP / "models" / "categories.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
shutil.copy(MOD / "model_meta.json", APP / "models" / "notebook_model_meta.json")
shutil.copy(OUT / "feature_stack_90m.tif", APP / "data" / "feature_stack_90m.tif")
shutil.copy(OUT / "listings_public.csv", APP / "data" / "listings_public.csv")
boundary.to_crs(C.CRS_LL).to_file(APP / "data" / "boundary.geojson", driver="GeoJSON")
shutil.copy(OUT / "osm_layers.gpkg", APP / "data" / "osm_layers.gpkg")
for f in ["data_dictionary.md", "moran_result.txt", "moran_lisa.png", "land_value_map.png"]:
    if (OUT / f).exists():
        shutil.copy(OUT / f, APP / f)
for f in ["model_comparison.csv", "tuning_results.csv", "shap_summary.png", "shap_bar.png",
          "observed_vs_predicted.png", "cv_blocks.png", "shap_importance.csv"]:
    if (MOD / f).exists():
        shutil.copy(MOD / f, APP / f)
shutil.make_archive(str(OUT / "app_assets"), "zip", APP)
print("Created", OUT / "app_assets.zip", f"({(OUT / 'app_assets.zip').stat().st_size / 1e6:.1f} MB)")
