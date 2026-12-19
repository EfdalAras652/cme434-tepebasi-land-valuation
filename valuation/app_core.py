"""Back-end logic of the web application (no Streamlit code here, so it can be tested)."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from matplotlib import colormaps, colors
from rasterio.warp import Resampling, calculate_default_transform, reproject

from . import config as C
from .features import FeatureStack, ad_features, add_xy, clean_listings, design_matrix
from .modeling import Registry, make_model, spatial_blocks, spatial_cv

ASSETS = Path(os.environ.get("APP_ASSETS", C.ROOT))
DATA, MODELS = ASSETS / "data", ASSETS / "models"
UPLOADS = DATA / "uploads"

INDEX_CLASSES = [(0, 50, "< 50", "#2c7bb6"), (50, 80, "50–80", "#abd9e9"), (80, 120, "80–120", "#ffffbf"),
                 (120, 200, "120–200", "#fdae61"), (200, 1e9, "> 200", "#d7191c")]
VALUE_CLASS_COLORS = {"Underpriced": "#1a9641", "Fair": "#f0c419", "Overpriced": "#d7191c"}


class Backend:
    def __init__(self):
        self.stack = FeatureStack(str(DATA / "feature_stack_90m.tif"))
        self.boundary = gpd.read_file(DATA / "boundary.geojson").to_crs(C.CRS_LL)
        self.cats = json.loads((MODELS / "categories.json").read_text("utf-8"))
        self.registry = Registry(MODELS)
        self.mask = self.stack.boundary_mask(self.boundary)
        self.base_arr = self.stack.arr
        self._apply_uploaded_layers()
        base = add_xy(clean_listings(pd.read_csv(DATA / "listings_public.csv")))
        base["source"] = "original"
        self.listings = base
        up = UPLOADS / "listings_uploaded.csv"
        if up.exists():
            u = add_xy(clean_listings(pd.read_csv(up)))
            u["source"] = "uploaded"
            self.listings = pd.concat([self.listings, u], ignore_index=True)
        self._reindex()

    # ------------------------------------------------------------------ data
    def _reindex(self):
        self.listings["id"] = np.arange(1, len(self.listings) + 1)

    def _apply_uploaded_layers(self):
        if not UPLOADS.exists():
            return
        for f in sorted(UPLOADS.glob("layer_*.geojson")):
            layer = f.stem.replace("layer_", "").rsplit("__", 1)[0]
            g = gpd.read_file(f)
            self.stack.arr = self.stack.with_layer_geometries(layer, g)
        self.base_arr = self.stack.arr

    def add_listings(self, df: pd.DataFrame):
        UPLOADS.mkdir(parents=True, exist_ok=True)
        f = UPLOADS / "listings_uploaded.csv"
        keep = [c for c in C.LISTING_TEMPLATE_COLUMNS if c in df.columns]
        old = pd.read_csv(f) if f.exists() else pd.DataFrame(columns=keep)
        pd.concat([old, df[keep]], ignore_index=True).to_csv(f, index=False)
        new = add_xy(df.copy()); new["source"] = "uploaded"
        self.listings = pd.concat([self.listings, new], ignore_index=True)
        self._reindex()

    def add_feature_layer(self, layer: str, gdf: gpd.GeoDataFrame, label: str):
        UPLOADS.mkdir(parents=True, exist_ok=True)
        gdf.to_crs(C.CRS_LL).to_file(UPLOADS / f"layer_{layer}__{label}.geojson", driver="GeoJSON")
        self.stack.arr = self.stack.with_layer_geometries(layer, gdf)
        self.base_arr = self.stack.arr

    # ------------------------------------------------------------------ model
    @property
    def meta(self) -> dict:
        return self.registry.latest

    def model(self, version=None):
        return self.registry.load(version)

    def predict_df(self, df: pd.DataFrame, arr=None, version=None) -> np.ndarray:
        """df needs latitude/longitude (or x/y) and the ad columns."""
        if "x" not in df:
            df = add_xy(df)
        meta = self.meta if version is None else next(e for e in self.registry.entries if e["version"] == version)
        X = design_matrix(df, self.stack, self.cats, arr)[meta["features"]]
        return np.exp(self.model(meta["version"]).predict(X))

    def predict_grid(self, ref: dict, arr=None, version=None) -> np.ndarray:
        meta = self.meta if version is None else next(e for e in self.registry.entries if e["version"] == version)
        grid = self.stack.grid_frame(self.mask, arr)
        ad = ad_features(pd.DataFrame([ref] * len(grid)), self.cats).reset_index(drop=True)
        X = pd.concat([ad, grid[self.stack.names].reset_index(drop=True)], axis=1)[meta["features"]]
        pred = np.exp(self.model(meta["version"]).predict(X))
        out = np.full((self.stack.height, self.stack.width), np.nan, "float32")
        out[grid._row.values, grid._col.values] = pred
        return out

    def retrain(self, note: str = "retrained in web app") -> tuple[dict, dict]:
        """Retrain the current model type/parameters on all listings (original + uploaded),
        score with spatial CV, store a new version. Returns (before, after) metadata."""
        before = dict(self.meta)
        df = self.listings.dropna(subset=["unit_tl_m2"])
        X = design_matrix(df, self.stack, self.cats)[before["features"]]
        y = df["unit_tl_m2"].values
        blocks = spatial_blocks(df[["x", "y"]].values)
        res, _ = spatial_cv(before["model"], before["params"], X, y, blocks)
        m = make_model(before["model"], before["params"]).fit(X, np.log(y))
        after = self.registry.save(m, {"model": before["model"], "params": before["params"],
                                       "features": before["features"], "n_samples": int(len(df)),
                                       "metrics": res, "note": note})
        return before, after

    # ------------------------------------------------------------------ helpers
    def reference(self, zoning=None, area=None, kaks=None, gabari=None, deed=None) -> dict:
        L = self.listings
        return {"area_m2": float(area if area else L.area_m2.median()),
                "zoning_status": zoning or L.zoning_status.mode()[0],
                "deed_status": deed if deed else (L.deed_status.mode()[0] if L.deed_status.notna().any() else np.nan),
                "far_kaks": kaks if kaks else np.nan, "gabari": gabari if gabari else np.nan}

    def zoning_options(self) -> list[str]:
        return sorted(self.listings.zoning_status.dropna().astype(str).unique().tolist())

    def deed_options(self) -> list[str]:
        return sorted(self.listings.deed_status.dropna().astype(str).unique().tolist())

    def overlay(self, arr2d: np.ndarray, cmap="viridis", vmin=None, vmax=None, log=False, classes=None):
        """Reproject a grid to EPSG:4326 and colour it. Returns (rgba uint8, [[s, w], [n, e]])."""
        src_tr, src_crs = self.stack.transform, self.stack.crs
        H, W = arr2d.shape
        bounds = rasterio.transform.array_bounds(H, W, src_tr)
        dst_tr, w2, h2 = calculate_default_transform(src_crs, C.CRS_LL, W, H, *bounds)
        dst = np.full((h2, w2), np.nan, "float32")
        reproject(arr2d.astype("float32"), dst, src_transform=src_tr, src_crs=src_crs, dst_transform=dst_tr,
                  dst_crs=C.CRS_LL, resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
        if classes:
            rgba = np.zeros((h2, w2, 4), "uint8")
            for lo, hi, _, col in classes:
                m = (dst >= lo) & (dst < hi)
                rgba[m] = [int(col[i:i + 2], 16) for i in (1, 3, 5)] + [200]
        else:
            vmin = np.nanpercentile(dst, 2) if vmin is None else vmin
            vmax = np.nanpercentile(dst, 98) if vmax is None else vmax
            norm = colors.LogNorm(max(vmin, 1e-6), vmax) if log else colors.Normalize(vmin, vmax)
            rgba = (colormaps[cmap](norm(np.nan_to_num(dst, nan=vmin))) * 255).astype("uint8")
            rgba[..., 3] = np.where(np.isfinite(dst), 200, 0)
        w, n = dst_tr.c, dst_tr.f
        e, s = w + w2 * dst_tr.a, n + h2 * dst_tr.e
        return rgba, [[s, w], [n, e]]

    def value_columns(self, grid: np.ndarray, step: int = 6) -> pd.DataFrame:
        """Medians of step x step cells with their centre in lon/lat, for the 3D view."""
        H, W = (grid.shape[0] // step) * step, (grid.shape[1] // step) * step
        b = grid[:H, :W].reshape(H // step, step, W // step, step).transpose(0, 2, 1, 3).reshape(H // step, W // step, -1)
        r, c = np.where(np.isfinite(b).mean(axis=2) >= 0.5)
        v = np.nanmedian(b[r, c], axis=1)
        x, y = self.stack.transform * ((c + 0.5) * step, (r + 0.5) * step)
        p = gpd.GeoSeries(gpd.points_from_xy(x, y), crs=self.stack.crs).to_crs(C.CRS_LL)
        return pd.DataFrame({"lon": p.x.values.round(5), "lat": p.y.values.round(5), "value": v.astype(float).round(0)})

    def to_geotiff(self, arr2d: np.ndarray, description: str) -> bytes:
        buf = io.BytesIO()
        prof = dict(driver="GTiff", height=arr2d.shape[0], width=arr2d.shape[1], count=1, dtype="float32",
                    crs=self.stack.crs, transform=self.stack.transform, nodata=np.nan, compress="deflate")
        with rasterio.MemoryFile() as mf:
            with mf.open(**prof) as dst:
                dst.write(arr2d.astype("float32"), 1)
                dst.set_band_description(1, description)
            buf.write(mf.read())
        return buf.getvalue()

    def value_at(self, arr2d: np.ndarray, lon: float, lat: float) -> float:
        p = gpd.GeoSeries(gpd.points_from_xy([lon], [lat]), crs=C.CRS_LL).to_crs(self.stack.crs)
        r, c = self.stack.rowcol(p.x.values, p.y.values)
        if 0 <= r[0] < self.stack.height and 0 <= c[0] < self.stack.width:
            return float(arr2d[r[0], c[0]])
        return float("nan")

    def inside(self, lon: float, lat: float) -> bool:
        from shapely.geometry import Point
        return bool(self.boundary.unary_union.contains(Point(lon, lat)))


def value_class(asking_unit, predicted_unit, band=C.FAIR_BAND):
    r = np.asarray(asking_unit, float) / np.asarray(predicted_unit, float)
    return np.where(r < 1 - band, "Underpriced", np.where(r > 1 + band, "Overpriced", "Fair")), r
