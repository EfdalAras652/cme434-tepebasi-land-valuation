# A GIS and ML-Based Land Parcel Valuation System for Decision Support

<!-- After the first Zenodo release, replace the badge below with the one Zenodo gives you -->
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.XXXXXXX.svg)](https://doi.org/10.5281/zenodo.XXXXXXX)

**Course:** CME434 Geographic Information Systems, Karabük University, Department of Computer Engineering
**Supervisor: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab**

| Group member | Student number |
|---|---|
| Efdal Onur Aras | 2210213035 |
| Hakan Bolat | 2210213056 |
| Furkan Mortaş | 2210213054 |

**Hosted web application:** _https://…streamlit.app (to be filled after deployment)_

> ⚠️ The results are guidance only and are **not an official appraisal** by a licensed valuation expert.

---

## 1. Goal

Estimate land value (TL/m² and a price index) for **Tepebaşı, Eskişehir** from 300 "Satılık Arsa"
listings, remote-sensing features from Google Earth Engine and accessibility features from
OpenStreetMap; compare machine-learning models with spatial cross-validation; map land value on a
30 m grid; and provide a web GIS that helps land buyers ("is the asking price fair?"), appraisers,
municipalities and planners.

## 2. Study area and listings

* Study area: Tepebaşı district, Eskişehir (1,322 km², boundary: geoBoundaries ADM2).
* Sentinel-2 L2A natural-colour image of the study area, **image date 2026-11-09**
  (`gee/01_gee_study_area_sentinel2.js`):

  ![Study area, Sentinel-2, 2026-11-09](docs/figures/study_area_sentinel2_2026-11-09.png)

* Listings: 300 publicly visible "Satılık Arsa" listings in Tepebaşı on Emlakjet, listings updated
  between **17.11.2026 and 17.12.2026**, collected on 17.12.2026. For every listing: İlan No, İlan Tarihi,
  URL, İmar Durumu, m², Fiyat (TL), Kaks (Emsal), Gabari, Tapu Durumu and the parcel centroid from the
  listing map. Seller names and phone numbers were not recorded. *Kimden* is not shown by Emlakjet
  and is therefore not available.
* Label: `unit_tl_m2 = Fiyat / m²`.

**Data policy.** This repository does **not** contain the raw listings. It publishes only the variables
the model needs (coordinates, price, m², imar, emsal, gabari, tapu, date) in
`data/listings_public.csv` with a sequential `id`. Listing URLs and İlan No are kept in the private
appendix of the report only.

## 3. Features (source, date, resolution)

| Group | Feature(s) | Source | Date | Native resolution |
|---|---|---|---|---|
| Ad details | parcel area (m², log), imar durumu (one-hot), emsal/KAKS (+ given flag), gabari (+ flag), tapu durumu (one-hot) | listing | 11–12/2026 | parcel |
| Vegetation / built-up / water | NDVI, NDBI, MNDWI (250 m mean) | Sentinel-2 L2A, cloud-masked median | May–Oct 2026 | 10–20 m |
| Night lights | VIIRS DNB average radiance (250 m mean) | NOAA VIIRS DNB monthly VCMSLCFG | Jun 2025–Nov 2026 | ~460 m |
| Terrain | elevation, slope (250 m mean) | SRTM GL1 | 2000 | 30 m |
| Land cover | share of tree, grass, crop, built, bare, water within 250 m | ESA WorldCover v200 | 2021 | 10 m |
| Built-up | built-up share 2020, change 2010→2020 (250 m mean) | JRC GHSL P2023A | 2010, 2020 | 100 m |
| Accessibility | distance to city centre, main roads, tram stops, bus stops, railway stations, schools, hospitals, parks, universities, rivers (Porsuk), industrial areas; number of schools and bus stops within 1 km | OpenStreetMap (osmnx) | downloaded 12/2026 | vector → 30 m grid |

The full list with units is in [`docs/data_dictionary.md`](docs/data_dictionary.md). All features are
stored as bands of one GeoTIFF (*feature stack*), so they can be computed locally for any location.

## 4. Method

1. **GEE** (`gee/`): study-area image; feature layers exported as a 30 m GeoTIFF + boundary.
2. **Dataset** (`notebooks/03_dataset.ipynb`): cleaning, outliers (3×IQR on log TL/m²), OSM layers,
   feature stack, join to listings → `value_points.gpkg/.shp`, `regression_dataset.csv`,
   `data_dictionary.md`; Global Moran's I and LISA map.
3. **Models** (`notebooks/04_models.ipynb`): Random Forest, XGBoost, LightGBM on log(TL/m²);
   hyper-parameter grid, each combination retrained; **spatial (block) cross-validation**
   (6 KMeans blocks, leave-one-block-out); R², RMSE and MAE in TL/m²; SHAP for the best model.
4. **Mapping** (`notebooks/05_mapping.ipynb`): best model on a **30 m grid** for a reference parcel;
   price index (study-area median = 100).
5. **Web GIS** (`app.py`): Streamlit + Leaflet (folium).

## 5. Results

Data: 300 Emlakjet "Satılık Arsa" listings (updated 2026-11-17 → 2026-12-17), all inside Tepebaşı; 0 outliers removed; 44 features (27 location + ad details).

**Spatial autocorrelation:** Global Moran's I of log(TL/m²) = **0.654** (KNN k = 8, z = 24.76, p = 0.001, 999 permutations).
LISA: High-High 68, Low-Low 78, High-Low 10, Low-High 8, not significant 136. High-High clusters lie at the southern urban edge; Low-Low in the rural north and east.

**Model comparison** (spatial block CV, 6 KMeans blocks, leave-one-block-out; models trained on log TL/m², metrics back-transformed):

| Model | R² (TL/m²) | RMSE (TL/m²) | MAE (TL/m²) | R² (log) |
|---|---|---|---|---|
| **Random Forest** (best) | **0.197** | **13,763** | **3,150** | **0.776** |
| LightGBM | 0.194 | 13,787 | 3,262 | 0.744 |
| XGBoost | 0.124 | 14,368 | 3,486 | 0.747 |

R² on the TL/m² scale is low because a few very expensive listings (~10⁵ TL/m²) dominate the squared error; on the log scale the best model explains 78 % of the variance.

**SHAP (Random Forest):** night-time lights (VIIRS) is the strongest driver, followed by distance to the nearest tram stop, parcel size (larger parcels → lower TL/m²), elevation and built-up share; *Tarla* zoning lowers the value.

**Map:** 30 m prediction over 1,471,976 cells for a reference parcel (2,402 m², Tarla): median 401 TL/m², P5–P95 206–4,682 TL/m²; price index = value / study-area median × 100.

| Figure | File |
|---|---|
| Land value map (30 m) | [land_value_map.png](docs/figures/land_value_map.png) |
| Moran scatterplot and LISA map | [moran_lisa.png](docs/figures/moran_lisa.png) |
| Spatial cross-validation blocks | [cv_blocks.png](docs/figures/cv_blocks.png) |
| Observed and predicted values | [observed_vs_predicted.png](docs/figures/observed_vs_predicted.png) |
| SHAP summary and importance | [shap_summary.png](docs/figures/shap_summary.png), [shap_bar.png](docs/figures/shap_bar.png) |

Tables (model comparison, all hyper-parameter runs, SHAP importance, Moran's I) are in [`docs/results/`](docs/results).

## 6. Web application

Every page shows the project title, the group members and the supervisor, and the disclaimer.

| Requirement | Page |
|---|---|
| Click any location or a listing → predicted TL/m², price index, listing details | Map & prediction |
| 3D view of the predicted value surface (no online service) | Map & prediction → 3D value landscape |
| Fair-price check (±15 %, adjustable): underpriced / fair / overpriced | Fair-price check |
| Search by budget, area, imar; best-value listings on the map | Search listings |
| Filter and visualise by imar and value class | Filter & visualise |
| Scenarios: change emsal; add a tram stop, park, school… and see the change | Scenarios |
| Land price index map (median = 100) with legend | Price index map |
| Upload listings and feature data (CSV/GeoJSON, templates, validation) | Upload data & update model |
| Retrain, re-predict, accuracy before/after, model version and date | Upload data & update model |
| Download results (CSV, GeoJSON, GeoTIFF, model registry) | Download results |

**Standalone backend.** The trained model, the data and all processing (upload, retraining,
prediction, map generation) run on the app's own backend from `data/` and `models/`. No Google Earth
Engine, Google Maps or other data API is called while the app runs; Leaflet is served from
`static/`. The online basemap (Esri or OpenStreetMap) is an optional background layer and can be switched off.

## 7. Repository structure

```
app.py                      Streamlit web GIS
valuation/                  shared code: features (feature engine), modeling, app back-end, config
gee/                        Google Earth Engine scripts (study area image, feature export)
notebooks/                  00 Colab runner, 03 dataset, 04 models, 05 mapping (.ipynb + .py)
data/                       public data used by the app (feature stack 90 m, boundary, listings_public, OSM)
models/                     model registry (versions, metrics), categories
docs/                       data dictionary, figures, result tables
static/                     Leaflet and jQuery served locally (BSD-2 / MIT licences), banner image
```

## 8. How to run

**Pipeline (Google Colab).** Put the three input files in `My Drive/CME434` and run
`notebooks/00_run_all_colab.ipynb`. Outputs go to `My Drive/CME434/outputs`; `app_assets.zip`
contains the files for `data/` and `models/`.

**Web app (local).**
```bash
pip install -r requirements.txt
streamlit run app.py
```

**Hosting.** Streamlit Community Cloud → New app → this repository, branch `main`, file `app.py`.

## 9. Data sources and licences

Emlakjet (publicly visible listings, used for education; raw data not redistributed) · Copernicus
Sentinel-2 · NOAA VIIRS · NASA SRTM · ESA WorldCover (CC BY 4.0) · JRC GHSL · © OpenStreetMap
contributors (ODbL) · geoBoundaries (CC BY 4.0).

## 10. Citation

Aras, E. O., Bolat, H., Mortaş, F. (2026). *A GIS and ML-Based Land Parcel Valuation System for
Decision Support* (CME434, Karabük University; Supervisor: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab).
Zenodo. https://doi.org/10.5281/zenodo.XXXXXXX
