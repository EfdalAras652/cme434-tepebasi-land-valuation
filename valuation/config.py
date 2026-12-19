"""Project-wide settings shared by the notebooks and the web application."""
from pathlib import Path

PROJECT_TITLE = "A GIS and ML-Based Land Parcel Valuation System for Decision Support"
COURSE = "CME434 Geographic Information Systems, Karabük University"
MEMBERS = ["Efdal Onur Aras", "Hakan Bolat", "Furkan Mortaş"]
STUDENT_NUMBERS = {"Efdal Onur Aras": "2210213035", "Hakan Bolat": "2210213056", "Furkan Mortaş": "2210213054"}
MEMBERS_WITH_IDS = ", ".join(f"{m} ({STUDENT_NUMBERS[m]})" for m in MEMBERS)
SUPERVISOR = "Dr. Öğr. Üyesi Sohaib K. M. Abujayyab"
STUDY_AREA = "Tepebaşı, Eskişehir, Türkiye"
DISCLAIMER = ("Results are guidance only and are not an official appraisal by a licensed "
              "valuation expert. / Sonuçlar yalnızca yol göstericidir; lisanslı bir değerleme "
              "uzmanının resmî ekspertiz raporu değildir.")

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODELS = ROOT / "models"

CRS_M = "EPSG:32636"            # UTM zone 36N (metres)
CRS_LL = "EPSG:4326"
CITY_CENTER_LONLAT = (30.5206, 39.7767)   # Eskişehir centre (Köprübaşı / Adalar)
FOCAL_RADIUS_M = 250            # neighbourhood for remote-sensing features
COUNT_RADIUS_M = 1000           # neighbourhood for POI counts
DIST_PAD_M = 5000               # padding so distances near the border see outside objects

# Bands of the GEE export (02_gee_features.js), in order
GEE_BANDS = ["ndvi", "ndbi", "mndwi", "viirs", "elev", "slope",
             "landcover", "built_share", "built_change"]
FOCAL_BANDS = ["ndvi", "ndbi", "mndwi", "viirs", "elev", "slope", "built_share", "built_change"]
# ESA WorldCover classes turned into neighbourhood shares
WC_CLASSES = {"wc_tree_frac": 10, "wc_grass_frac": 30, "wc_crop_frac": 40,
              "wc_built_frac": 50, "wc_bare_frac": 60, "wc_water_frac": 80}

# OpenStreetMap layers (osmnx tags) -> distance features
OSM_TAGS = {
    "main_road":    {"highway": ["motorway", "trunk", "primary", "secondary",
                                 "motorway_link", "trunk_link", "primary_link"]},
    "tram_stop":    {"railway": "tram_stop"},
    "bus_stop":     {"highway": "bus_stop"},
    "rail_station": {"railway": "station"},
    "school":       {"amenity": "school"},
    "hospital":     {"amenity": "hospital"},
    "park":         {"leisure": "park"},
    "university":   {"amenity": "university"},
    "river":        {"waterway": "river"},
    "industrial":   {"landuse": "industrial"},
}
COUNT_LAYERS = ["school", "bus_stop"]

# Fair-price thresholds
FAIR_BAND = 0.15                # ±15 %

# Upload template for new listings (labels)
LISTING_TEMPLATE_COLUMNS = ["latitude", "longitude", "listing_date", "zoning_status",
                            "area_m2", "price_try", "far_kaks", "gabari", "deed_status"]
# Upload template for new feature objects (stops, schools, parks, ...): one point per row
FEATURE_TEMPLATE_COLUMNS = ["latitude", "longitude", "name"]
FEATURE_REQUIRED = ["latitude", "longitude"]
LISTING_REQUIRED = ["latitude", "longitude", "zoning_status", "area_m2", "price_try"]
