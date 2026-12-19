"""Tepebaşı Land Valuation – Web GIS decision support system (Streamlit).

Run locally:  streamlit run app.py
All processing (features, prediction, retraining, maps) runs on this backend from local files
in data/ and models/. No Google Earth Engine / Google Maps / other data API is called.
The online basemap is optional; choose "No basemap" to run fully offline.
"""
import json
from urllib.parse import quote

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from streamlit_folium import st_folium

from valuation import config as C
from valuation import ui
from valuation.app_core import INDEX_CLASSES, VALUE_CLASS_COLORS, Backend, value_class
from valuation.features import read_csv_any, validate_feature_points, validate_listings

st.set_page_config(page_title="Tepebaşı Land Valuation", page_icon=":material/landscape:", layout="wide",
                   initial_sidebar_state="auto")
st.markdown(ui.CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------------- backend & caches
@st.cache_resource(show_spinner="Loading data and model…")
def get_backend():
    return Backend()


B = get_backend()


def ref_key(ref):
    return json.dumps(ref, default=str, sort_keys=True)


@st.cache_data(show_spinner="Predicting the grid…", max_entries=12)
def grid_cached(version, refk, scenario_key="base", _arr=None):
    return B.predict_grid(json.loads(refk), arr=_arr, version=version)


@st.cache_data(show_spinner=False, max_entries=8)
def listing_predictions(version, n_rows):
    L = B.listings
    pred = B.predict_df(L, version=version)
    cls, ratio = value_class(L.unit_tl_m2.values, pred)
    return pd.DataFrame({"pred_tl_m2": pred, "value_ratio": ratio, "value_class": cls}, index=L.index)


def header(page_no, figures=None):
    if page_no == 0:
        html = ui.hero(C.PROJECT_TITLE, C.COURSE, C.STUDY_AREA, C.MEMBERS_WITH_IDS, C.SUPERVISOR, figures)
    else:
        name, purpose = PAGE_HEADS[page_no]
        html = ui.page_hero(name, purpose, C.PROJECT_TITLE, C.MEMBERS_WITH_IDS, C.SUPERVISOR, x=8 + page_no * 6)
    st.markdown(html, unsafe_allow_html=True)
    st.markdown(ui.note(C.DISCLAIMER), unsafe_allow_html=True)
    m = B.meta
    st.caption(f"Model {m['version']} ({m['model']}) · trained {m['trained_at']} · n = {m['n_samples']} · "
               f"spatial-CV R² = {m['metrics']['R2_TL']:.2f}, RMSE = {m['metrics']['RMSE_TL_m2']:,.0f} TL/m²")


BASEMAPS = {"Light": "Esri.WorldGrayCanvas", "Satellite": "Esri.WorldImagery", "Streets": "OpenStreetMap", "No basemap": None}


def base_map(zoom=10):
    b = B.boundary.total_bounds
    center = [(b[1] + b[3]) / 2, (b[0] + b[2]) / 2]
    name = st.session_state.get("basemap", "Light")
    m = folium.Map(location=center, zoom_start=zoom, tiles=BASEMAPS[name], control_scale=True,
                   scroll_wheel_zoom=False, zoom_snap=0.25)   # the wheel scrolls the page; zoom with + / − or a double click
    line = "white" if name == "Satellite" else ui.INK
    folium.GeoJson(B.boundary.__geo_interface__, name="Tepebaşı boundary",
                   style_function=lambda _: {"color": line, "weight": 2.5, "fillOpacity": 0}).add_to(m)
    m.fit_bounds([[b[1], b[0]], [b[3], b[2]]])
    return m


# relative to the map component (/component/<name>/index.html), so it also works when the host adds a path prefix
LEAFLET_JS = [("leaflet", "../../app/static/leaflet/leaflet.js"), ("jquery", "../../app/static/jquery/jquery.min.js")]
LEAFLET_CSS = [("leaflet_css", "../../app/static/leaflet/leaflet.css")]


def show_map(m, **kw):
    """Serve Leaflet from this app (static/leaflet) instead of public CDNs, so the map
    works on the backend alone. Only the optional basemap tiles come from the internet."""
    def walk(e):
        yield e
        for c in getattr(e, "_children", {}).values():
            yield from walk(c)
    for e in walk(m):
        if hasattr(e, "default_js"):
            e.default_js = LEAFLET_JS if isinstance(e, folium.Map) else []
            e.default_css = LEAFLET_CSS if isinstance(e, folium.Map) else []
    return st_folium(m, **kw)


def clicked(key):
    """Last clicked point of the map with this key, known before the map is drawn again."""
    return (st.session_state.get(key) or {}).get("last_clicked")


def pin(lat, lon):
    """Pin on the selected point. Passed separately to st_folium, so the map keeps its zoom and position."""
    svg = ("<svg width='34' height='44' viewBox='0 0 34 44'><ellipse cx='17' cy='41' rx='7' ry='2.5' fill='#000' "
           "opacity='.3'/><path d='M17 41C17 41 31 26 31 15.5A14 14 0 0 0 3 15.5C3 26 17 41 17 41Z' "
           f"fill='{ui.INK}' stroke='#fff' stroke-width='2.5'/><circle cx='17' cy='15.5' r='5.5' fill='#fff'/></svg>")
    fg = folium.FeatureGroup(name="Selected point")
    folium.Marker([lat, lon], icon=folium.DivIcon(html=svg, icon_size=(34, 44), icon_anchor=(17, 41), class_name="pin"),
                  tooltip=f"Selected point: {lat:.5f}, {lon:.5f}").add_to(fg)
    return fg


def click_pin(key):
    c = clicked(key)
    return pin(c["lat"], c["lng"]) if c else None


def add_overlay(m, arr2d, name, **kw):
    rgba, bounds = B.overlay(arr2d, **kw)
    folium.raster_layers.ImageOverlay(rgba, bounds=bounds, name=name, opacity=0.75).add_to(m)


def legend_html(title, items):
    return ui.legend(title, items)


def gradient_legend(title, vmin, vmax, cmap="plasma"):
    from matplotlib import colormaps
    stops = ", ".join(f"rgb{tuple(int(255 * v) for v in colormaps[cmap](i / 5)[:3])}" for i in range(6))
    return ui.ramp(title, vmin, vmax, stops)


def parcel_inputs(key, show_price=False):
    c1, c2, c3 = st.columns(3)
    zon = c1.selectbox("İmar durumu (zoning)", B.zoning_options(), key=f"{key}_z",
                       index=B.zoning_options().index(B.reference()["zoning_status"]))
    area = c2.number_input("Area (m²)", min_value=1.0, value=float(round(B.reference()["area_m2"])), key=f"{key}_a")
    deed_opts = ["(not given)"] + B.deed_options()
    deed = c3.selectbox("Tapu durumu", deed_opts, key=f"{key}_d")
    c4, c5, c6 = st.columns(3)
    kaks = c4.number_input("Emsal / KAKS (0 = not given)", min_value=0.0, value=0.0, step=0.05, key=f"{key}_k")
    gab = c5.number_input("Gabari m (0 = not given)", min_value=0.0, value=0.0, step=0.5, key=f"{key}_g")
    price = c6.number_input("Asking price (TL)", min_value=0.0, value=0.0, step=10000.0, key=f"{key}_p") if show_price else None
    ref = B.reference(zon, area, kaks or None, gab or None, None if deed == "(not given)" else deed)
    return ref, price


def predict_point(lon, lat, ref, arr=None):
    row = pd.DataFrame([{**ref, "latitude": lat, "longitude": lon}])
    return float(B.predict_df(row, arr=arr)[0])


# ----------------------------------------------------------------------------- sidebar
PAGES = [":material/map: Map & prediction", ":material/balance: Fair-price check", ":material/search: Search listings",
         ":material/filter_alt: Filter & visualise", ":material/science: Scenarios",
         ":material/grid_on: Price index map", ":material/upload: Upload data & update model",
         ":material/download: Download results"]
PAGE_HEADS = {1: ("Is the price fair?", "Compare an asking price with the predicted value before you buy."),
              2: ("Find land for your budget", "Set a budget, an area and an imar status; the best-value listings come first."),
              3: ("Filter and visualise", "See listings and predictions by imar status and value class."),
              4: ("What if?", "Change emsal, or add a new tram stop, park or school, and see how values move."),
              5: ("Land price index", "Predicted TL/m² for each 90 m cell, with the study-area median set to 100."),
              6: ("Upload data and update the model", "Add listings or feature data, retrain, and compare before and after."),
              7: ("Download the results", "Take the valuations, grids and model versions with you.")}
with st.sidebar:
    st.markdown("### Tepebaşı Land Valuation")
    page = st.radio("Page", PAGES, label_visibility="collapsed")
    st.divider()
    st.selectbox("Background map", list(BASEMAPS), key="basemap",
                 help="Choose “No basemap” to run without any online service.")
    band = st.slider("Fair-price band (±%)", 5, 30, int(C.FAIR_BAND * 100)) / 100
    st.caption(f"{', '.join(C.MEMBERS)}  \nSupervisor: {C.SUPERVISOR}")
    st.caption("Data: Emlakjet listings (17.11–17.12.2026), Sentinel-2, VIIRS, SRTM, ESA WorldCover, "
               "GHSL, OpenStreetMap contributors (ODbL).")

VER = B.meta["version"]
LP = listing_predictions(VER, len(B.listings))
L = B.listings.join(LP)
cls, ratio = value_class(L.unit_tl_m2, L.pred_tl_m2, band)
L["value_class"], L["value_ratio"] = cls, ratio
header(PAGES.index(page), [(f"{len(L):,}", "land listings"),
                           (f"{L.unit_tl_m2.median():,.0f} TL/m²", "median asking price"),
                           (f"{int((L.value_class == 'Underpriced').sum())}", "listings below the fair band"),
                           (f"{len(B.meta['features'])}", "features in the model")])


def listing_markers(m, df, color_by="value_class"):
    fg = folium.FeatureGroup(name="Listings")
    for _, r in df.iterrows():
        col = VALUE_CLASS_COLORS.get(r.value_class, "#3388ff") if color_by == "value_class" else "#3388ff"
        folium.CircleMarker([r.latitude, r.longitude], radius=5, color="#222", weight=0.6, fill=True,
                            fill_color=col, fill_opacity=0.9, popup=folium.Popup(ui.popup(r, col), max_width=260),
                            tooltip=f"#{int(r.id)} · {r.zoning_status} · {r.unit_tl_m2:,.0f} TL/m²").add_to(fg)
    fg.add_to(m)


RIDGE = [(58, 76, 176), (124, 146, 245), (255, 217, 184), (255, 150, 104), (240, 78, 38)]


def landscape(grid):
    """The predicted value surface in 3D; drawn by the browser without any basemap or online service."""
    d = B.value_columns(grid)
    lo, hi = np.log(d.value.quantile(0.01)), np.log(d.value.quantile(0.995))
    t = ((np.log(d.value) - lo) / (hi - lo)).clip(0, 1)
    for i, k in enumerate("rgb"):
        d[k] = np.interp(t, np.linspace(0, 1, len(RIDGE)), [col[i] for col in RIDGE]).round().astype(int)
    d["h"] = (200 + t * 7000).round()
    d["label"] = d.value.map("{:,.0f}".format)
    b = B.boundary.total_bounds
    layer = pdk.Layer("ColumnLayer", d, get_position=["lon", "lat"], get_elevation="h", get_fill_color=["r", "g", "b"],
                      disk_resolution=6, radius=300, extruded=True, pickable=True, auto_highlight=True)
    view = pdk.ViewState(longitude=(b[0] + b[2]) / 2, latitude=(b[1] + b[3]) / 2, zoom=9.4, pitch=52, bearing=-14)
    deck = pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"text": "{label} TL/m²"})
    # a plain background style: without it Streamlit loads an online basemap
    deck.map_style = "data:application/json," + quote(json.dumps({"version": 8, "sources": {}, "layers": [
        {"id": "background", "type": "background", "paint": {"background-color": "#0e1533"}}]}))
    st.pydeck_chart(deck, height=600)
    st.markdown(ui.ramp("Predicted TL/m² (height and colour, log scale)", np.exp(lo), np.exp(hi),
                        ",".join(f"rgb{c}" for c in RIDGE)), unsafe_allow_html=True)
    st.caption("Drag to move, hold Ctrl (or the right mouse button) and drag to turn, scroll to zoom. Each column is the "
               "median of a 540 m block. Choose another layer to click for a prediction.")


# ----------------------------------------------------------------------------- pages
if page == PAGES[0]:
    st.subheader("What is this place worth?")
    with st.expander("Parcel used for the map and for clicked locations", expanded=False):
        ref, _ = parcel_inputs("map")
    grid = grid_cached(VER, ref_key(ref))
    med = float(np.nanmedian(grid))
    show = st.radio("Layer", ["Predicted TL/m²", "Price index (median = 100)", "3D value landscape"], horizontal=True)
    if show.startswith("3D"):
        landscape(grid)
        st.stop()
    m = base_map()
    if show.startswith("Predicted"):
        vmin, vmax = np.nanpercentile(grid, 2), np.nanpercentile(grid, 98)
        add_overlay(m, grid, "Predicted TL/m²", cmap="plasma", vmin=vmin, vmax=vmax, log=True)
        leg = gradient_legend("Predicted TL/m² (log scale)", vmin, vmax)
    else:
        add_overlay(m, grid / med * 100, "Price index", classes=INDEX_CLASSES)
        leg = legend_html("Price index (median = 100)", [(t, c) for *_, t, c in INDEX_CLASSES])
    listing_markers(m, L)
    folium.LayerControl().add_to(m)
    c1, c2 = st.columns([3, 1])
    with c1:
        out = show_map(m, height=560, use_container_width=True, returned_objects=["last_clicked"], key="map0",
                       feature_group_to_add=click_pin("map0"))
    with c2:
        click = (out or {}).get("last_clicked")
        if click:
            lat, lon = click["lat"], click["lng"]
            if B.inside(lon, lat):
                v = predict_point(lon, lat, ref)
                st.markdown(ui.result(v, v * ref["area_m2"], ref["area_m2"], ref["zoning_status"], v / med * 100,
                                      lat, lon), unsafe_allow_html=True)
            else:
                st.info("The clicked point is outside Tepebaşı.")
        else:
            st.info("Click the map for a prediction. Click a listing point for its details.")
        st.markdown(leg, unsafe_allow_html=True)
        st.markdown(legend_html("Listing value class", list(VALUE_CLASS_COLORS.items())), unsafe_allow_html=True)
    mine = predict_point(click["lng"], click["lat"], ref) if click and B.inside(click["lng"], click["lat"]) else None
    st.markdown(ui.ruler(L.unit_tl_m2.tolist(), [VALUE_CLASS_COLORS[c] for c in L.value_class], mine), unsafe_allow_html=True)

elif page == PAGES[1]:
    mode = st.radio("Listing", ["Select an existing listing", "Enter a new listing"], horizontal=True)
    if mode.startswith("Select"):
        lid = st.selectbox("Listing id", L.id.tolist())
        r = L[L.id == lid].iloc[0]
        lat, lon, asking_total = r.latitude, r.longitude, r.price_try
        ref = B.reference(r.zoning_status, r.area_m2, r.far_kaks if pd.notna(r.far_kaks) else None,
                          r.gabari if pd.notna(r.gabari) else None,
                          r.deed_status if pd.notna(r.deed_status) else None)
        st.write(f"İmar: **{r.zoning_status}** · {r.area_m2:,.0f} m² · asking **{r.price_try:,.0f} TL**")
    else:
        ref, asking_total = parcel_inputs("fair", show_price=True)
        st.caption("Click the parcel location on the map (or type coordinates).")
        m = base_map(); listing_markers(m, L.head(0))
        click = clicked("map_fair")
        if click and click != st.session_state.get("fair_click"):      # a new click fills the coordinates
            st.session_state["fair_click"] = click
            st.session_state["fair_lat"], st.session_state["fair_lon"] = float(click["lat"]), float(click["lng"])
        st.session_state.setdefault("fair_lat", 39.80)
        st.session_state.setdefault("fair_lon", 30.50)
        show_map(m, height=380, use_container_width=True, returned_objects=["last_clicked"], key="map_fair",
                 feature_group_to_add=pin(st.session_state["fair_lat"], st.session_state["fair_lon"]))
        c1, c2 = st.columns(2)
        lat = c1.number_input("Latitude", format="%.6f", key="fair_lat")
        lon = c2.number_input("Longitude", format="%.6f", key="fair_lon")
    if not B.inside(lon, lat):
        st.error("This location is outside the study area (Tepebaşı).")
    elif asking_total and asking_total > 0:
        pred_unit = predict_point(lon, lat, ref)
        ask_unit = asking_total / ref["area_m2"]
        lab, rr = value_class([ask_unit], [pred_unit], band)
        c1, c2, c3 = st.columns(3)
        c1.metric("Asking", f"{ask_unit:,.0f} TL/m²", f"{asking_total:,.0f} TL total", delta_color="off")
        c2.metric("Predicted fair value", f"{pred_unit:,.0f} TL/m²", f"{pred_unit * ref['area_m2']:,.0f} TL total", delta_color="off")
        c3.metric("Asking / predicted", f"{rr[0]:.2f}")
        st.markdown(ui.gauge(float(rr[0]), band, str(lab[0]), asking_total, pred_unit * ref["area_m2"]),
                    unsafe_allow_html=True)
        lo, hi = pred_unit * (1 - band) * ref["area_m2"], pred_unit * (1 + band) * ref["area_m2"]
        st.write(f"Fair range for this parcel: **{lo:,.0f} – {hi:,.0f} TL**")
    else:
        st.info("Enter an asking price.")

elif page == PAGES[2]:
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("Maximum budget (TL)", min_value=0.0, value=float(L.price_try.quantile(0.75)), step=100000.0)
    amin, amax = c2.slider("Area (m²)", 0, int(L.area_m2.max()) + 1, (0, int(L.area_m2.max()) + 1))
    zons = c3.multiselect("İmar durumu", B.zoning_options(), default=B.zoning_options())
    top = st.slider("Show top N best-value listings", 5, 50, 10)
    R = L[(L.price_try <= budget) & L.area_m2.between(amin, amax) & L.zoning_status.isin(zons)]
    R = R.sort_values("value_ratio")
    st.write(f"{len(R)} listings match. Best value = lowest asking/predicted ratio.")
    if len(R):
        st.markdown(ui.deals(R.head(3)), unsafe_allow_html=True)
    m = base_map(9.5); listing_markers(m, R.head(top))
    c1, c2 = st.columns([3, 2])
    with c1:
        show_map(m, height=480, use_container_width=True, returned_objects=[], key="map_search")
    with c2:
        st.dataframe(R.head(top)[["id", "zoning_status", "area_m2", "price_try", "unit_tl_m2", "pred_tl_m2",
                                  "value_ratio", "value_class"]].round(2), hide_index=True, width="stretch")

elif page == PAGES[3]:
    c1, c2 = st.columns(2)
    zons = c1.multiselect("İmar durumu", B.zoning_options(), default=B.zoning_options())
    vcs = c2.multiselect("Value class", list(VALUE_CLASS_COLORS), default=list(VALUE_CLASS_COLORS))
    R = L[L.zoning_status.isin(zons) & L.value_class.isin(vcs)]
    show_grid = st.checkbox("Show predicted value surface for the selected imar", value=False)
    m = base_map(9.5)
    if show_grid and zons:
        g = grid_cached(VER, ref_key(B.reference(zons[0])))
        add_overlay(m, g, "Predicted TL/m²", cmap="plasma", log=True)
    listing_markers(m, R)
    c1, c2 = st.columns([3, 2])
    with c1:
        show_map(m, height=520, use_container_width=True, returned_objects=[], key="map_filter")
        st.markdown(legend_html("Value class", list(VALUE_CLASS_COLORS.items())), unsafe_allow_html=True)
    with c2:
        st.write(f"{len(R)} listings")
        if len(R):
            tab = R.groupby(["zoning_status", "value_class"]).size().unstack(fill_value=0)
            tab = tab[[c for c in VALUE_CLASS_COLORS if c in tab]]
            st.bar_chart(tab, color=[VALUE_CLASS_COLORS[c] for c in tab], horizontal=True,
                         x_label="", y_label="Number of listings")
        st.dataframe(R.groupby("zoning_status").agg(n=("id", "size"), median_tl_m2=("unit_tl_m2", "median"),
                                                    median_pred=("pred_tl_m2", "median")).round(0))

elif page == PAGES[4]:
    kind = st.radio("Scenario", ["Add new facility", "Change emsal (KAKS)"], horizontal=True)
    if kind == "Add new facility":
        layer = st.selectbox("Facility type", ["tram_stop", "park", "school", "hospital", "bus_stop", "main_road"],
                             format_func=lambda s: s.replace("_", " "))
        st.caption("Click one or more locations on the map, then press **Run scenario**.")
        pts = st.session_state.setdefault("scn_pts", [])
        m = base_map()
        for p in pts:
            folium.CircleMarker([p[0], p[1]], radius=9, color="red", fill=True, fill_opacity=0.9,
                                tooltip="new facility").add_to(m)
        out = show_map(m, height=420, use_container_width=True, returned_objects=["last_clicked"], key="map_scn")
        click = (out or {}).get("last_clicked")
        if click and (not pts or [click["lat"], click["lng"]] != pts[-1]):
            pts.append([click["lat"], click["lng"]]); st.rerun()
        c1, c2 = st.columns(2)
        if c2.button("Clear points"):
            st.session_state["scn_pts"] = []; st.rerun()
        if c1.button("Run scenario", type="primary", disabled=not pts):
            ref = B.reference()
            xy = gpd.GeoSeries(gpd.points_from_xy([p[1] for p in pts], [p[0] for p in pts]), crs=C.CRS_LL).to_crs(B.stack.crs)
            arr = B.stack.with_new_points(layer, xy.x.values, xy.y.values)
            before = grid_cached(VER, ref_key(ref))
            after = B.predict_grid(ref, arr=arr)
            diff = (after / before - 1) * 100
            lp_after = B.predict_df(B.listings, arr=arr)
            chg = (lp_after / L.pred_tl_m2.values - 1) * 100
            c1, c2, c3 = st.columns(3)
            c1.metric("Median map change", f"{np.nanmedian(diff):+.2f} %")
            c2.metric("Max cell increase", f"{np.nanmax(diff):+.1f} %")
            c3.metric("Listings with > 1 % change", int((np.abs(chg) > 1).sum()))
            m2 = base_map()
            lim = max(1.0, float(np.nanpercentile(np.abs(diff), 99)))
            add_overlay(m2, diff, "Change %", cmap="RdBu_r", vmin=-lim, vmax=lim)
            for p in pts:
                folium.CircleMarker(p, radius=9, color="red", fill=True, fill_opacity=0.9).add_to(m2)
            show_map(m2, height=420, use_container_width=True, returned_objects=[], key="map_scn2")
            st.markdown(gradient_legend("Change in predicted TL/m² (%)", -lim, lim, "RdBu_r"), unsafe_allow_html=True)
    else:
        c1, c2 = st.columns(2)
        zon = c1.selectbox("İmar durumu", B.zoning_options())
        k0 = c1.number_input("Current emsal (0 = not given)", 0.0, 5.0, 0.0, 0.05)
        k1 = c2.number_input("New emsal", 0.0, 5.0, 1.0, 0.05)
        if st.button("Run scenario", type="primary"):
            r0, r1 = B.reference(zon, kaks=k0 or None), B.reference(zon, kaks=k1 or None)
            g0, g1 = grid_cached(VER, ref_key(r0)), grid_cached(VER, ref_key(r1))
            diff = (g1 / g0 - 1) * 100
            st.metric("Median change of predicted TL/m²", f"{np.nanmedian(diff):+.1f} %")
            m2 = base_map()
            lim = max(1.0, float(np.nanpercentile(np.abs(diff), 99)))
            add_overlay(m2, diff, "Change %", cmap="RdBu_r", vmin=-lim, vmax=lim)
            show_map(m2, height=440, use_container_width=True, returned_objects=[], key="map_scn3")
            st.markdown(gradient_legend("Change in predicted TL/m² (%)", -lim, lim, "RdBu_r"), unsafe_allow_html=True)
            st.caption("Emsal is known for few listings, so the model's response to emsal is uncertain.")

elif page == PAGES[5]:
    zon = st.selectbox("Reference imar", B.zoning_options(), index=B.zoning_options().index(B.reference()["zoning_status"]))
    ref = B.reference(zon)
    g = grid_cached(VER, ref_key(ref))
    med = float(np.nanmedian(g))
    idx = g / med * 100
    m = base_map()
    add_overlay(m, idx, "Price index", classes=INDEX_CLASSES)
    c1, c2 = st.columns([3, 1])
    with c1:
        out = show_map(m, height=560, use_container_width=True, returned_objects=["last_clicked"], key="map_idx",
                       feature_group_to_add=click_pin("map_idx"))
    with c2:
        st.markdown(legend_html("Price index (median = 100)", [(t, c) for *_, t, c in INDEX_CLASSES]), unsafe_allow_html=True)
        st.write(f"Median = **{med:,.0f} TL/m²** = 100")
        st.caption(f"Reference parcel: {ref['area_m2']:,.0f} m², {zon}")
        click = (out or {}).get("last_clicked")
        if click:
            v = B.value_at(idx, click["lng"], click["lat"])
            if np.isfinite(v):
                st.metric("Index at click", f"{v:.0f}")
        share = pd.Series(pd.cut(idx[np.isfinite(idx)], [0, 50, 80, 120, 200, np.inf],
                                 labels=[t for *_, t, _ in INDEX_CLASSES])).value_counts(normalize=True).sort_index()
        st.dataframe((share * 100).round(1).rename("% of area"))
        st.download_button("Download index GeoTIFF", B.to_geotiff(idx, "price index, median=100"),
                           "price_index_90m.tif", "image/tiff")

elif page == PAGES[6]:
    t1, t2, t3 = st.tabs(["1 · New listings (labels)", "2 · New feature data", "3 · Retrain & compare"])
    with t1:
        tmpl = pd.DataFrame([{"latitude": 39.80, "longitude": 30.48, "listing_date": "2026-12-18",
                              "zoning_status": "Tarla", "area_m2": 5000, "price_try": 2500000,
                              "far_kaks": "", "gabari": "", "deed_status": "Müstakil Tapulu"}])
        st.download_button("Download CSV template", tmpl.to_csv(index=False), "listings_template.csv", "text/csv")
        st.caption("Required: " + ", ".join(C.LISTING_REQUIRED) + ". Coordinates in WGS84 (EPSG:4326). "
                   "GeoJSON points with the same properties are also accepted.")
        f = st.file_uploader("Upload listings (CSV or GeoJSON)", type=["csv", "geojson", "json"], key="up_l")
        if f is not None:
            try:
                if f.name.lower().endswith("csv"):
                    raw = read_csv_any(f.getvalue())
                else:
                    g = gpd.read_file(f)
                    if g.crs is not None:
                        g = g.to_crs(C.CRS_LL)
                    if not (g.geom_type == "Point").all():
                        raise ValueError("GeoJSON must contain Point geometries.")
                    raw = pd.DataFrame(g.drop(columns="geometry")).assign(latitude=g.geometry.y, longitude=g.geometry.x)
                ok, errs = validate_listings(raw, B.boundary)
                for e in errs:
                    st.error(e)
                st.success(f"{len(ok)} valid rows out of {len(raw)}.")
                if len(ok):
                    st.dataframe(ok.head(20), width="stretch")
                    if st.button("Add valid rows to the dataset", type="primary"):
                        B.add_listings(ok); st.cache_data.clear()
                        st.success(f"Added. The dataset now has {len(B.listings)} listings. Retrain in tab 3.")
            except Exception as e:
                st.error(f"Could not read the file: {e}")
    with t2:
        st.caption("Upload new objects for a feature layer (e.g. a new tram line's stops, a new park). "
                   "Distances and counts are recomputed locally on the backend.")
        layer = st.selectbox("Feature layer", [n for n in C.OSM_TAGS if f"dist_{n}_m" in B.stack.names])
        ft = pd.DataFrame([{"latitude": 39.7905, "longitude": 30.4712, "name": "Example object 1"},
                           {"latitude": 39.7958, "longitude": 30.4631, "name": "Example object 2"}])
        c1, c2 = st.columns(2)
        c1.download_button("Download CSV template", ft.to_csv(index=False), "features_template.csv", "text/csv",
                           key="tmpl_f_csv")
        c2.download_button("Download GeoJSON template",
                           gpd.GeoDataFrame(ft[["name"]], geometry=gpd.points_from_xy(ft.longitude, ft.latitude),
                                            crs=C.CRS_LL).to_json(),
                           "features_template.geojson", "application/geo+json", key="tmpl_f_gj")
        st.caption("CSV: one point per row, required: " + ", ".join(C.FEATURE_REQUIRED) +
                   " in WGS84 (EPSG:4326); name is optional. Use GeoJSON for lines and polygons (any CRS).")
        f2 = st.file_uploader("Upload feature data (CSV or GeoJSON)", type=["csv", "geojson", "json"], key="up_f")
        if f2 is not None:
            try:
                if f2.name.lower().endswith("csv"):
                    g, errs = validate_feature_points(read_csv_any(f2.getvalue()), B.boundary)
                    for e in errs:
                        st.error(e)
                else:
                    g = gpd.read_file(f2)
                if g.crs is None:
                    st.warning("No CRS in the file: assuming EPSG:4326."); g = g.set_crs(C.CRS_LL)
                g = g[g.geometry.notna() & ~g.geometry.is_empty]
                inside = g.to_crs(C.CRS_LL).intersects(B.boundary.unary_union.buffer(0.1))
                if len(g) == 0:
                    st.error("The file has no valid objects to add.")
                elif not inside.any():
                    st.error("No geometry is near the study area. Check the coordinate system.")
                else:
                    st.success(f"{int(inside.sum())} objects ready ({g.geom_type.unique().tolist()}).")
                    if st.button("Add to feature layer", type="primary"):
                        B.add_feature_layer(layer, g[inside], pd.Timestamp.now().strftime("%Y%m%d%H%M%S"))
                        st.cache_data.clear()
                        st.success("Feature layer updated. Predictions and maps now use it; retrain in tab 3.")
            except Exception as e:
                st.error(f"Could not read the file: {e}")
    with t3:
        st.write(f"Current dataset: **{len(B.listings)} listings** "
                 f"({int((B.listings.source == 'uploaded').sum())} uploaded).")
        if st.button("Retrain model and run the prediction again", type="primary"):
            ref = B.reference()
            old_ver = VER
            old_grid = grid_cached(old_ver, ref_key(ref))
            with st.spinner("Retraining with spatial cross-validation…"):
                before, after = B.retrain()
            st.cache_data.clear()
            new_grid = B.predict_grid(ref)
            st.session_state["last_update"] = (before, after)
            st.success(f"New model {after['version']} saved at {after['trained_at']}.")
            mb, ma = before["metrics"], after["metrics"]
            st.table(pd.DataFrame({"before (" + before["version"] + ")": [before["n_samples"], mb["R2_TL"], mb["RMSE_TL_m2"], mb["MAE_TL_m2"]],
                                   "after (" + after["version"] + ")": [after["n_samples"], ma["R2_TL"], ma["RMSE_TL_m2"], ma["MAE_TL_m2"]]},
                                  index=["n listings", "R² (TL/m²)", "RMSE (TL/m²)", "MAE (TL/m²)"]).round(3))
            c1, c2 = st.columns(2)
            for col, g, t in [(c1, old_grid, f"Index before ({old_ver})"), (c2, new_grid, f"Index after ({after['version']})")]:
                with col:
                    st.markdown(f"**{t}**")
                    mm = base_map(9)
                    add_overlay(mm, g / np.nanmedian(g) * 100, t, classes=INDEX_CLASSES)
                    show_map(mm, height=330, use_container_width=True, returned_objects=[], key=f"upd_{t}")
        st.markdown("**Model versions**")
        st.dataframe(pd.DataFrame([{"version": e["version"], "trained_at": e["trained_at"], "model": e["model"],
                                    "n": e["n_samples"], "R2": round(e["metrics"]["R2_TL"], 3),
                                    "RMSE TL/m2": round(e["metrics"]["RMSE_TL_m2"], 0), "note": e.get("note", "")}
                                   for e in B.registry.entries]), hide_index=True, width="stretch")

elif page == PAGES[7]:
    out = L[["id", "latitude", "longitude", "zoning_status", "area_m2", "price_try", "unit_tl_m2",
             "pred_tl_m2", "value_ratio", "value_class"]].copy()
    out["model_version"] = VER
    st.download_button("Listings with predicted values (CSV)", out.to_csv(index=False), "valuation_listings.csv", "text/csv")
    gj = gpd.GeoDataFrame(out, geometry=gpd.points_from_xy(out.longitude, out.latitude), crs=C.CRS_LL).to_json()
    st.download_button("Listings with predicted values (GeoJSON)", gj, "valuation_listings.geojson", "application/geo+json")
    ref = B.reference()
    g = grid_cached(VER, ref_key(ref))
    st.download_button("Predicted TL/m² grid (GeoTIFF, 90 m)", B.to_geotiff(g, "predicted TL/m2"), "predicted_value_90m.tif", "image/tiff")
    st.download_button("Price index grid (GeoTIFF, 90 m)", B.to_geotiff(g / np.nanmedian(g) * 100, "price index"), "price_index_90m.tif", "image/tiff")
    st.download_button("Model versions (JSON)", json.dumps(B.registry.entries, ensure_ascii=False, indent=2), "model_registry.json")
    st.dataframe(out.head(50), hide_index=True, width="stretch")

st.divider()
st.caption(f"{C.PROJECT_TITLE} · {', '.join(C.MEMBERS)} · Supervisor: {C.SUPERVISOR}")
