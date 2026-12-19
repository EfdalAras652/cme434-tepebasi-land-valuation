"""Local feature engine.

Every feature used by the model is stored as a band of one GeoTIFF (the *feature stack*),
so features can be computed for any location without Google Earth Engine or any other
external service:

* remote-sensing bands (GEE export) -> 250 m focal (neighbourhood) mean
* ESA WorldCover classes            -> 250 m neighbourhood share of each class
* OpenStreetMap layers              -> Euclidean distance (m) to the nearest object
* POI counts                        -> number of objects within 1 km
* distance to the city centre

The ad (listing) features - parcel area, imar, emsal, gabari, tapu - come from the listing
itself and are added by :func:`ad_features`.
"""
from __future__ import annotations

import io
import re
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio import features as rfeat
from rasterio.transform import Affine
from scipy import ndimage
from scipy.signal import fftconvolve
from shapely.geometry import Point

from . import config as C


# ----------------------------------------------------------------------------- helpers
def _disk(radius_px: float) -> np.ndarray:
    r = max(1, int(np.ceil(radius_px)))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return ((xx ** 2 + yy ** 2) <= radius_px ** 2).astype("float32")


def focal_mean(arr: np.ndarray, radius_px: float) -> np.ndarray:
    """NaN-aware moving-window mean with a circular window."""
    k = _disk(radius_px)
    valid = np.isfinite(arr).astype("float32")
    vals = np.where(valid > 0, arr, 0).astype("float32")
    num = fftconvolve(vals, k, mode="same")
    den = fftconvolve(valid, k, mode="same")
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    out[den < 0.5] = np.nan
    return out.astype("float32")


def norm_cat(value) -> str:
    """Normalise a category label into an ASCII column-name fragment."""
    if value is None or (isinstance(value, float) and np.isnan(value)) or str(value).strip() == "":
        return "Belirtilmemis"
    s = str(value).strip()
    tr = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iIsSgGuUoOcC")
    s = s.translate(tr).replace("&", "ve").replace("+", " ")
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s or "Belirtilmemis"


# ----------------------------------------------------------------------------- build stack
def build_feature_stack(gee_tif: str, osm_layers: dict, out_path: str,
                        aggregate: int = 1) -> list[str]:
    """Create the feature-stack GeoTIFF from the GEE export and the OSM layers.

    gee_tif    : 9-band GeoTIFF from 02_gee_features.js (EPSG:32636, 30 m)
    osm_layers : {name: GeoDataFrame}, any CRS (re-projected to EPSG:32636)
    aggregate  : 1 keeps 30 m; 3 gives a 90 m stack (block average) for the web app
    Returns the band names written.
    """
    with rasterio.open(gee_tif) as src:
        raw = src.read().astype("float32")
        if src.nodata is not None and not np.isnan(src.nodata):
            raw[raw == src.nodata] = np.nan
        names = [d if d else C.GEE_BANDS[i] for i, d in enumerate(src.descriptions)]
        tr, crs = src.transform, src.crs
        H, W = src.height, src.width
    res = tr.a
    gee = dict(zip(names, raw))
    bands: dict[str, np.ndarray] = {}

    rad = C.FOCAL_RADIUS_M / res
    for b in C.FOCAL_BANDS:
        bands[b] = focal_mean(gee[b], rad)
    lc = gee["landcover"]
    for name, cls in C.WC_CLASSES.items():
        ind = np.where(np.isfinite(lc), (np.round(lc) == cls).astype("float32"), np.nan)
        bands[name] = focal_mean(ind, rad)

    # padded grid so objects just outside the raster still count
    pad = int(np.ceil(C.DIST_PAD_M / res))
    ptr = tr * Affine.translation(-pad, -pad)
    PH, PW = H + 2 * pad, W + 2 * pad
    crop = (slice(pad, pad + H), slice(pad, pad + W))
    count_k = _disk(C.COUNT_RADIUS_M / res)
    for name, g in osm_layers.items():
        if g is None or len(g) == 0:
            continue
        g = g.to_crs(crs)
        geoms = [geom for geom in g.geometry if geom is not None and not geom.is_empty]
        mask = rfeat.rasterize(((geom, 1) for geom in geoms), out_shape=(PH, PW),
                               transform=ptr, fill=0, all_touched=True, dtype="uint8")
        if mask.any():
            d = ndimage.distance_transform_edt(mask == 0) * res
            bands[f"dist_{name}_m"] = d[crop].astype("float32")
        if name in C.COUNT_LAYERS:
            cnt = np.zeros((PH, PW), "float32")
            cen = g.geometry.centroid
            cols, rows = ~ptr * (cen.x.values, cen.y.values)
            rows, cols = np.floor(rows).astype(int), np.floor(cols).astype(int)
            ok = (rows >= 0) & (rows < PH) & (cols >= 0) & (cols < PW)
            np.add.at(cnt, (rows[ok], cols[ok]), 1)
            bands[f"n_{name}_1km"] = np.round(fftconvolve(cnt, count_k, mode="same"))[crop].astype("float32")

    cols, rows = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
    xs, ys = tr * (cols, rows)
    cx, cy = gpd.GeoSeries([Point(C.CITY_CENTER_LONLAT)], crs=C.CRS_LL).to_crs(crs).iloc[0].coords[0]
    bands["dist_center_m"] = np.hypot(xs - cx, ys - cy).astype("float32")

    out_tr = tr
    if aggregate > 1:
        a = aggregate
        h2, w2 = H // a, W // a
        for k in list(bands):
            arr = bands[k][: h2 * a, : w2 * a].reshape(h2, a, w2, a)
            with np.errstate(invalid="ignore"):
                bands[k] = np.nanmean(arr, axis=(1, 3)).astype("float32")
        out_tr = tr * Affine.scale(a, a)
        H, W = h2, w2

    order = list(bands)
    profile = dict(driver="GTiff", height=H, width=W, count=len(order), dtype="float32",
                   crs=crs, transform=out_tr, nodata=np.nan, compress="deflate",
                   predictor=3, tiled=True, blockxsize=256, blockysize=256)
    with rasterio.open(out_path, "w", **profile) as dst:
        for i, k in enumerate(order, 1):
            dst.write(bands[k], i)
            dst.set_band_description(i, k)
    return order


# ----------------------------------------------------------------------------- stack in memory
class FeatureStack:
    """Feature stack held in memory: sample at points, build grid frames, run scenarios."""

    def __init__(self, path: str):
        with rasterio.open(path) as src:
            self.arr = src.read().astype("float32")
            self.names = list(src.descriptions)
            self.transform = src.transform
            self.crs = src.crs
            self.height, self.width = src.height, src.width
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.res = self.transform.a

    def band(self, name):
        return self.arr[self.idx[name]]

    def rowcol(self, xs, ys):
        cols, rows = ~self.transform * (np.asarray(xs, float), np.asarray(ys, float))
        return np.floor(rows).astype(int), np.floor(cols).astype(int)

    def sample_xy(self, xs, ys, arr=None) -> pd.DataFrame:
        arr = self.arr if arr is None else arr
        r, c = self.rowcol(xs, ys)
        ok = (r >= 0) & (r < self.height) & (c >= 0) & (c < self.width)
        out = np.full((len(r), len(self.names)), np.nan, "float32")
        out[ok] = arr[:, r[ok], c[ok]].T
        return pd.DataFrame(out, columns=self.names)

    def sample_lonlat(self, lons, lats, arr=None) -> pd.DataFrame:
        pts = gpd.GeoSeries(gpd.points_from_xy(lons, lats), crs=C.CRS_LL).to_crs(self.crs)
        return self.sample_xy(pts.x.values, pts.y.values, arr)

    def boundary_mask(self, boundary: gpd.GeoDataFrame) -> np.ndarray:
        b = boundary.to_crs(self.crs)
        return rfeat.rasterize(((g, 1) for g in b.geometry), out_shape=(self.height, self.width),
                               transform=self.transform, fill=0, dtype="uint8").astype(bool)

    def grid_frame(self, mask: np.ndarray, arr=None) -> pd.DataFrame:
        arr = self.arr if arr is None else arr
        rows, cols = np.nonzero(mask)
        df = pd.DataFrame(arr[:, rows, cols].T, columns=self.names)
        xs, ys = self.transform * (cols + 0.5, rows + 0.5)
        df["x"], df["y"], df["_row"], df["_col"] = xs, ys, rows, cols
        return df

    def with_new_points(self, layer: str, xs, ys) -> np.ndarray:
        """Scenario: add objects (e.g. new tram stop or park) to a distance layer.
        Returns a modified copy of the whole stack."""
        arr = self.arr.copy()
        key = f"dist_{layer}_m"
        H, W = self.height, self.width
        cols, rows = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
        gx, gy = self.transform * (cols, rows)
        d = arr[self.idx[key]] if key in self.idx else np.full((H, W), np.inf, "float32")
        for x, y in zip(xs, ys):
            d = np.minimum(d, np.hypot(gx - x, gy - y).astype("float32"))
        if key in self.idx:
            arr[self.idx[key]] = d
        cnt_key = f"n_{layer}_1km"
        if cnt_key in self.idx:
            add = np.zeros((H, W), "float32")
            for x, y in zip(xs, ys):
                add += (np.hypot(gx - x, gy - y) <= C.COUNT_RADIUS_M).astype("float32")
            arr[self.idx[cnt_key]] = arr[self.idx[cnt_key]] + add
        return arr

    def with_layer_geometries(self, layer: str, gdf: gpd.GeoDataFrame) -> np.ndarray:
        """Scenario / upload: add any geometries (points, lines, polygons) to a distance layer."""
        g = gdf.to_crs(self.crs)
        mask = rfeat.rasterize(((geom, 1) for geom in g.geometry if geom is not None),
                               out_shape=(self.height, self.width), transform=self.transform,
                               fill=0, all_touched=True, dtype="uint8")
        arr = self.arr.copy()
        key = f"dist_{layer}_m"
        if key in self.idx and mask.any():
            d = ndimage.distance_transform_edt(mask == 0) * self.res
            arr[self.idx[key]] = np.minimum(arr[self.idx[key]], d.astype("float32"))
        cnt_key = f"n_{layer}_1km"
        if cnt_key in self.idx:
            pts = g.geometry.centroid
            r, c = self.rowcol(pts.x.values, pts.y.values)
            cnt = np.zeros((self.height, self.width), "float32")
            ok = (r >= 0) & (r < self.height) & (c >= 0) & (c < self.width)
            np.add.at(cnt, (r[ok], c[ok]), 1)
            arr[self.idx[cnt_key]] += np.round(fftconvolve(cnt, _disk(C.COUNT_RADIUS_M / self.res), mode="same"))
        return arr


# ----------------------------------------------------------------------------- listings
def clean_listings(df: pd.DataFrame) -> pd.DataFrame:
    """Harmonise column names, parse numbers and compute unit_tl_m2."""
    df = df.copy()
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.rename(columns={"unit_price_try_m2": "unit_tl_m2", "lat": "latitude", "lon": "longitude",
                            "imar_durumu": "zoning_status", "tapu_durumu": "deed_status",
                            "m2": "area_m2", "fiyat": "price_try", "kaks": "far_kaks", "emsal": "far_kaks"})
    for c in ["area_m2", "price_try", "far_kaks", "gabari", "latitude", "longitude"]:
        if c in df.columns:
            s = df[c]
            if not pd.api.types.is_numeric_dtype(s):      # object or (pandas >= 3) str
                s = s.astype(str)
                if c in ("area_m2", "price_try"):        # "1.250.000" / "1,250,000" -> 1250000
                    s = s.str.replace(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?!\d)", lambda m: m[0].replace(".", ""), regex=True)
                    s = s.str.replace(r"(?<![\d.,])\d{1,3}(?:,\d{3}){2,}(?!\d)", lambda m: m[0].replace(",", ""), regex=True)
                s = s.str.replace(",", ".", regex=False).str.extract(r"([-+]?\d*\.?\d+)")[0]
            df[c] = pd.to_numeric(s, errors="coerce")
        else:
            df[c] = np.nan
    for c in ["zoning_status", "deed_status"]:
        if c not in df.columns:
            df[c] = np.nan
    df["unit_tl_m2"] = df["price_try"] / df["area_m2"]
    return df


def outlier_mask(unit_tl_m2: pd.Series, k: float = 3.0) -> pd.Series:
    lg = np.log(unit_tl_m2)
    q1, q3 = lg.quantile([0.25, 0.75])
    iqr = q3 - q1
    return (lg < q1 - k * iqr) | (lg > q3 + k * iqr)


def fit_categories(df: pd.DataFrame, min_count: int = 5) -> dict:
    cats = {}
    for col, pre in [("zoning_status", "imar"), ("deed_status", "tapu")]:
        s = df[col].map(norm_cat)
        vc = s.value_counts()
        keep = sorted(vc[vc >= min_count].index.tolist())
        cats[pre] = keep + (["Diger"] if (vc < min_count).any() else [])
    return cats


def ad_features(df: pd.DataFrame, cats: dict) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["area_m2"] = df["area_m2"].astype(float)
    out["log_area"] = np.log(out["area_m2"].clip(lower=1))
    out["far_kaks_f"] = df["far_kaks"].fillna(0).astype(float)
    out["has_kaks"] = df["far_kaks"].notna().astype(int)
    out["gabari_f"] = df["gabari"].fillna(0).astype(float)
    out["has_gabari"] = df["gabari"].notna().astype(int)
    for col, pre in [("zoning_status", "imar"), ("deed_status", "tapu")]:
        s = df[col].map(norm_cat)
        known = set(cats[pre])
        s = s.where(s.isin(known), "Diger" if "Diger" in known else s)
        for k in cats[pre]:
            out[f"{pre}_{k}"] = (s == k).astype(int)
    return out


def design_matrix(df: pd.DataFrame, stack: FeatureStack, cats: dict, arr=None) -> pd.DataFrame:
    """Ad features + location features (sampled from the stack) for listings with x, y."""
    loc = stack.sample_xy(df["x"].values, df["y"].values, arr)
    loc.index = df.index
    return pd.concat([ad_features(df, cats), loc], axis=1)


def add_xy(df: pd.DataFrame) -> pd.DataFrame:
    g = gpd.GeoSeries(gpd.points_from_xy(df["longitude"], df["latitude"]), crs=C.CRS_LL).to_crs(C.CRS_M)
    df = df.copy()
    df["x"], df["y"] = g.x.values.round(2), g.y.values.round(2)
    return df


def read_csv_any(data: bytes) -> pd.DataFrame:
    """Read an uploaded CSV: UTF-8 or Turkish Windows encoding, comma or (Excel) semicolon separated."""
    for enc in ("utf-8-sig", "cp1254"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Dosya kodlaması okunamadı / unknown text encoding. Save the file as CSV UTF-8.")
    if not text.strip():
        raise ValueError("Dosya boş / the file is empty.")
    head = text.lstrip().splitlines()[0]
    sep = ";" if head.count(";") > head.count(",") else ","
    return pd.read_csv(io.StringIO(text), sep=sep, dtype=str)   # numbers are parsed later, so "5.000" stays 5000


def validate_feature_points(df: pd.DataFrame, boundary: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, list[str]]:
    """Validate uploaded feature objects (one point per row). Returns (valid points, error messages)."""
    errors = []
    d = df.copy()
    d.columns = [str(c).strip().lower() for c in d.columns]
    d = d.rename(columns={"lat": "latitude", "lon": "longitude", "lng": "longitude"})
    empty = gpd.GeoDataFrame({"name": []}, geometry=[], crs=C.CRS_LL)
    missing = [c for c in C.FEATURE_REQUIRED if c not in d.columns]
    if missing:
        return empty, [f"Eksik zorunlu kolon(lar) / missing column(s): {', '.join(missing)}. "
                       f"Şablon / template: {', '.join(C.FEATURE_TEMPLATE_COLUMNS)}"]
    d["_row"] = np.arange(2, len(d) + 2)       # spreadsheet row number (header = 1)
    bad = pd.Series(False, index=d.index)
    for c in C.FEATURE_REQUIRED:
        if not pd.api.types.is_numeric_dtype(d[c]):
            d[c] = d[c].astype(str).str.strip().str.replace(",", ".", regex=False)
        d[c] = pd.to_numeric(d[c], errors="coerce")
        m = d[c].isna()
        if m.any():
            errors.append(f"'{c}' sayısal değil veya boş / not numeric: satır {d.loc[m, '_row'].tolist()[:15]}")
        bad |= m
    m = (d["latitude"].abs() > 90) | (d["longitude"].abs() > 180)
    if m.any():
        errors.append(f"Geçersiz koordinat / invalid coordinates: satır {d.loc[m, '_row'].tolist()[:15]}")
    ok = d[~(bad | m)]
    if ok.empty:
        return empty, errors or ["Dosyada satır yok / the file has no rows."]
    g = gpd.GeoDataFrame({"name": ok["name"].astype(str) if "name" in ok else ""}, index=ok.index,
                         geometry=gpd.points_from_xy(ok["longitude"], ok["latitude"]), crs=C.CRS_LL)
    # objects just outside the border also matter for distances (about 5 km margin)
    area = boundary.to_crs(C.CRS_M).union_all().buffer(C.DIST_PAD_M)
    near = g.to_crs(C.CRS_M).within(area)
    if (~near).any():
        errors.append("Çalışma alanından uzak / far from the study area (lat/lon ters yazılmış olabilir): "
                      f"satır {ok.loc[~near, '_row'].tolist()[:15]}")
    return g[near], errors


def validate_listings(df: pd.DataFrame, boundary: gpd.GeoDataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate an uploaded listings table. Returns (valid rows, list of error messages)."""
    errors = []
    raw_cols = [c.strip().lower() for c in df.columns]
    missing = [c for c in C.LISTING_REQUIRED if c not in raw_cols and
               not (c == "latitude" and "lat" in raw_cols) and not (c == "longitude" and "lon" in raw_cols)]
    if missing:
        return df.iloc[0:0], [f"Eksik zorunlu kolon(lar) / missing column(s): {', '.join(missing)}. "
                              f"Şablon / template: {', '.join(C.LISTING_TEMPLATE_COLUMNS)}"]
    d = clean_listings(df)
    d["_row"] = np.arange(2, len(d) + 2)       # spreadsheet row number (header = 1)
    bad = pd.Series(False, index=d.index)
    for c in ["latitude", "longitude", "area_m2", "price_try"]:
        m = d[c].isna()
        if m.any():
            errors.append(f"'{c}' sayısal değil veya boş / not numeric: satır {d.loc[m, '_row'].tolist()[:15]}")
        bad |= m
    m = (d["latitude"].abs() > 90) | (d["longitude"].abs() > 180)
    if m.any():
        errors.append(f"Geçersiz koordinat / invalid coordinates: satır {d.loc[m, '_row'].tolist()[:15]}")
    bad |= m
    m = (d["area_m2"] <= 0) | (d["price_try"] <= 0)
    if m.any():
        errors.append(f"m² ve fiyat pozitif olmalı / must be > 0: satır {d.loc[m, '_row'].tolist()[:15]}")
    bad |= m
    m = d["zoning_status"].isna() | (d["zoning_status"].astype(str).str.strip() == "")
    if m.any():
        errors.append(f"'zoning_status' (imar durumu) boş / empty: satır {d.loc[m, '_row'].tolist()[:15]}")
    bad |= m
    ok = d[~bad]
    if len(ok):
        pts = gpd.GeoSeries(gpd.points_from_xy(ok["longitude"], ok["latitude"]), crs=C.CRS_LL,
                            index=ok.index).to_crs(boundary.crs)
        inside = pts.within(boundary.unary_union.buffer(0.01 if boundary.crs.is_geographic else 1000))
        if (~inside).any():
            errors.append("Çalışma alanı dışında / outside the study area (lat/lon ters yazılmış olabilir): "
                          f"satır {ok.loc[~inside, '_row'].tolist()[:15]}")
        ok = ok[inside]
    return ok.drop(columns="_row"), errors
