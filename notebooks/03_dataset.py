# %% [markdown]
# # 03 - Spatial regression dataset
# CME434 Geographic Information Systems, Karabük University
# **A GIS and ML-Based Land Parcel Valuation System for Decision Support**
# Members: Efdal Onur Aras, Hakan Bolat, Furkan Mortaş — Supervisor: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab
#
# Inputs (folder `CME434` in Google Drive, or `$CME434_BASE`):
# `value_points.csv` (listings), `Tepebasi_features_30m.tif` and `Tepebasi_boundary.geojson` (GEE exports).
#
# Steps: clean listings → OpenStreetMap layers → feature stack (all features as raster bands)
# → sample features at listings → `regression_dataset.csv`, `value_points.gpkg/.shp`,
# `data_dictionary.md` → Global Moran's I and LISA map.

# %%
import os, sys, json
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
import matplotlib.pyplot as plt
import warnings; warnings.filterwarnings("ignore", category=DeprecationWarning)

sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()))
from valuation import config as C
from valuation.features import (build_feature_stack, FeatureStack, clean_listings, outlier_mask,
                                add_xy, fit_categories, design_matrix)

BASE = Path(os.environ.get("CME434_BASE", "/content/drive/MyDrive/CME434"))
OUT = BASE / "outputs"; OUT.mkdir(parents=True, exist_ok=True)
CSV, TIF, BND = BASE / "value_points.csv", BASE / "Tepebasi_features_30m.tif", BASE / "Tepebasi_boundary.geojson"
print("Input folder:", BASE)

# %% [markdown]
# ## 1. Listings: cleaning and outliers
# Target: `unit_tl_m2 = Fiyat / m²`. Outliers are removed with a 3×IQR rule on log(TL/m²).

# %%
raw = pd.read_csv(CSV)
df = clean_listings(raw)
df = df.dropna(subset=["latitude", "longitude", "unit_tl_m2"])
df = df[(df.area_m2 > 0) & (df.price_try > 0)].copy()
out = outlier_mask(df["unit_tl_m2"])
print(f"Listings: {len(df)} | outliers removed: {int(out.sum())}")
print(df.loc[out, ["ilan_no", "zoning_status", "area_m2", "price_try", "unit_tl_m2"]].to_string())
df.loc[out, ["ilan_no", "zoning_status", "area_m2", "price_try", "unit_tl_m2"]].to_csv(OUT / "removed_outliers.csv", index=False)
df = df[~out].reset_index(drop=True)
df.insert(0, "id", np.arange(1, len(df) + 1))
df = add_xy(df)

boundary = gpd.read_file(BND).to_crs(C.CRS_M)
inside = gpd.GeoSeries(gpd.points_from_xy(df.x, df.y), crs=C.CRS_M).within(boundary.unary_union.buffer(1000))
print("Inside Tepebaşı (+1 km):", int(inside.sum()), "/", len(df))
if "listing_date" in df:
    d = pd.to_datetime(df["listing_date"], errors="coerce")
    print("Listing dates:", d.min().date(), "→", d.max().date())

# %% [markdown]
# ## 2. OpenStreetMap layers (downloaded once, then stored locally)

# %%
osm_path = OUT / "osm_layers.gpkg"
if osm_path.exists():
    import pyogrio
    osm_layers = {n: gpd.read_file(osm_path, layer=n) for n in pyogrio.list_layers(osm_path)[:, 0]}
    print("OSM layers loaded from", osm_path)
else:
    import osmnx as ox
    ox.settings.requests_timeout = 300
    area = boundary.to_crs(C.CRS_LL).unary_union.buffer(0.06)          # ~5 km margin
    osm_layers = {}
    for name, tags in C.OSM_TAGS.items():
        try:
            g = ox.features_from_polygon(area, tags)
            g = g[g.geometry.notna()][["geometry"]].reset_index(drop=True).to_crs(C.CRS_M)
            osm_layers[name] = g
            g.to_file(osm_path, layer=name, driver="GPKG")
            print(f"OSM {name}: {len(g)} objects")
        except Exception as e:
            print(f"OSM {name}: not available ({e})")
    (OUT / "osm_download_date.txt").write_text(pd.Timestamp.today().strftime("%Y-%m-%d"))

# %% [markdown]
# ## 3. Feature stack (30 m) and the 90 m stack for the web application

# %%
names = build_feature_stack(str(TIF), osm_layers, str(OUT / "feature_stack_30m.tif"))
build_feature_stack(str(TIF), osm_layers, str(OUT / "feature_stack_90m.tif"), aggregate=3)
print(len(names), "location features:", names)
stack = FeatureStack(str(OUT / "feature_stack_30m.tif"))

# %% [markdown]
# ## 4. Join features to the listings

# %%
cats = fit_categories(df)
json.dump(cats, open(OUT / "categories.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
X = design_matrix(df, stack, cats)
FEATURES = list(X.columns)
print(f"Total features: {len(FEATURES)}")
print("Missing values per feature:", X.isna().sum()[X.isna().sum() > 0].to_dict())

ID_COLS = ["ilan_no", "latitude", "longitude", "x", "y", "unit_tl_m2"]
reg = pd.concat([df[ID_COLS], X], axis=1)
reg.to_csv(OUT / "regression_dataset.csv", index=False)                       # PRIVATE (ilan_no)
reg.drop(columns="ilan_no").assign(id=df["id"]).set_index("id").to_csv(OUT / "regression_dataset_public.csv")

PUBLIC = ["id", "latitude", "longitude", "listing_date", "zoning_status", "area_m2", "price_try",
          "unit_tl_m2", "far_kaks", "gabari", "deed_status"]
df[[c for c in PUBLIC if c in df]].to_csv(OUT / "listings_public.csv", index=False)   # GitHub / app
priv = [c for c in ["id", "ilan_no", "url", "listing_date", "collected_at"] if c in df]
df[priv].to_csv(OUT / "private_appendix_urls.csv", index=False)                       # report appendix only

gdf = gpd.GeoDataFrame(pd.concat([df.drop(columns=[c for c in X.columns if c in df]), X], axis=1),
                       geometry=gpd.points_from_xy(df.longitude, df.latitude), crs=C.CRS_LL)
gdf.to_file(OUT / "value_points.gpkg", driver="GPKG")                              # PRIVATE (has URL)
shp = gdf.copy(); shp.columns = [c[:10] for c in shp.columns]
shp = shp.loc[:, ~shp.columns.duplicated()]
shp.to_file(OUT / "value_points.shp", encoding="utf-8")
pub = gdf.drop(columns=[c for c in ["ilan_no", "url", "mahalle", "ada", "parsel", "pafta", "collected_at"] if c in gdf])
pub.to_file(OUT / "value_points_public.gpkg", driver="GPKG")
gdf[["id", "unit_tl_m2", "zoning_status", "area_m2", "price_try", "geometry"]].to_file(OUT / "value_points.geojson", driver="GeoJSON")
print("Saved to", OUT)

# %% [markdown]
# ## 5. Data dictionary

# %%
osm_date = (OUT / "osm_download_date.txt").read_text() if (OUT / "osm_download_date.txt").exists() else "see OSM layer"
D = {
    "id": ("-", "Sequential id (public)"), "ilan_no": ("-", "Emlakjet listing number (private appendix only)"),
    "latitude": ("deg", "WGS84 latitude of the parcel centroid (listing map)"),
    "longitude": ("deg", "WGS84 longitude of the parcel centroid (listing map)"),
    "x": ("m", "UTM 36N easting (EPSG:32636)"), "y": ("m", "UTM 36N northing (EPSG:32636)"),
    "unit_tl_m2": ("TL/m²", "LABEL: price / area (Emlakjet, collected 17.11–17.12.2026)"),
    "area_m2": ("m²", "Parcel area (listing)"), "log_area": ("ln m²", "Natural log of the parcel area"),
    "far_kaks_f": ("ratio", "Emsal / KAKS (listing); 0 when not given"),
    "has_kaks": ("0/1", "1 if KAKS is given in the listing"),
    "gabari_f": ("m", "Gabari (listing); 0 when not given"), "has_gabari": ("0/1", "1 if gabari is given"),
    "ndvi": ("-", "Sentinel-2 L2A median NDVI (B8,B4), May–Oct 2026, 10 m; 250 m mean"),
    "ndbi": ("-", "Sentinel-2 L2A median NDBI (B11,B8), May–Oct 2026, 20 m; 250 m mean"),
    "mndwi": ("-", "Sentinel-2 L2A median MNDWI (B3,B11), May–Oct 2026, 20 m; 250 m mean"),
    "viirs": ("nW/cm²/sr", "VIIRS DNB monthly (VCMSLCFG) median radiance, Jun 2025–Nov 2026, ~460 m; 250 m mean"),
    "elev": ("m", "SRTM GL1 elevation, 30 m; 250 m mean"), "slope": ("deg", "Slope from SRTM, 30 m; 250 m mean"),
    "built_share": ("ratio", "GHSL P2023A built-up surface share 2020, 100 m; 250 m mean"),
    "built_change": ("ratio", "GHSL built-up share change 2010→2020, 100 m; 250 m mean"),
    "dist_center_m": ("m", "Euclidean distance to Eskişehir centre (Köprübaşı)"),
}
for k, cls in C.WC_CLASSES.items():
    D[k] = ("ratio", f"ESA WorldCover v200 (2021, 10 m) share of class {cls} within 250 m")
for n in C.OSM_TAGS:
    D[f"dist_{n}_m"] = ("m", f"Distance to nearest OSM '{n}' ({C.OSM_TAGS[n]}), OSM {osm_date}, 30 m grid")
for n in C.COUNT_LAYERS:
    D[f"n_{n}_1km"] = ("count", f"Number of OSM '{n}' within 1 km, OSM {osm_date}")
for pre, src in [("imar", "İmar durumu"), ("tapu", "Tapu durumu")]:
    for k in cats[pre]:
        D[f"{pre}_{k}"] = ("0/1", f"{src} = {k} (listing, one-hot)")
lines = ["# Data dictionary", "", "Study area: Tepebaşı, Eskişehir. CRS: EPSG:32636. "
         f"Listings: Emlakjet 'Satılık Arsa', n = {len(df)}.", "",
         "| Column | Unit | Source / description |", "|---|---|---|"]
lines += [f"| {c} | {D.get(c, ('?', '?'))[0]} | {D.get(c, ('?', '?'))[1]} |" for c in ["id"] + ID_COLS + FEATURES]
(OUT / "data_dictionary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines[:12]))

# %% [markdown]
# ## 6. Spatial autocorrelation: Global Moran's I and LISA

# %%
import libpysal
from esda.moran import Moran, Moran_Local
pts = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.x, df.y), crs=C.CRS_M)
yv = np.log(pts["unit_tl_m2"].values)
w = libpysal.weights.KNN.from_dataframe(pts, k=8); w.transform = "r"
mi = Moran(yv, w, permutations=999)
txt = (f"Global Moran's I (log TL/m², KNN k=8, row-standardised): I = {mi.I:.4f}, E[I] = {mi.EI:.4f}, "
       f"z = {mi.z_sim:.3f}, p (999 permutations) = {mi.p_sim:.4f}")
print(txt); (OUT / "moran_result.txt").write_text(txt + "\n", encoding="utf-8")
lisa = Moran_Local(yv, w, permutations=999, seed=42)
lab = {1: "High-High", 2: "Low-High", 3: "Low-Low", 4: "High-Low"}
pts["lisa"] = [lab[q] if p < 0.05 else "Not significant" for q, p in zip(lisa.q, lisa.p_sim)]
colors = {"High-High": "#d7191c", "Low-Low": "#2c7bb6", "Low-High": "#abd9e9",
          "High-Low": "#fdae61", "Not significant": "#d9d9d9"}
fig, ax = plt.subplots(figsize=(9, 8))
boundary.boundary.plot(ax=ax, color="black", linewidth=1)
for k, col in colors.items():
    s = pts[pts.lisa == k]
    if len(s):
        s.plot(ax=ax, color=col, markersize=25, edgecolor="k", linewidth=0.3, label=f"{k} ({len(s)})")
ax.legend(loc="lower left", title="LISA (p < 0.05)")
ax.set_title(f"LISA cluster map – log(TL/m²), Tepebaşı\nMoran's I = {mi.I:.3f}, p = {mi.p_sim:.3f}")
ax.set_axis_off(); plt.tight_layout(); plt.savefig(OUT / "moran_lisa.png", dpi=200); plt.show()
pts[["id", "lisa"]].assign(lisa_I=lisa.Is, lisa_p=lisa.p_sim).to_csv(OUT / "lisa_values.csv", index=False)
print(pts.lisa.value_counts())
