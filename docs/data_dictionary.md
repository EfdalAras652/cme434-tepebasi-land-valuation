# Data dictionary

Study area: Tepebaşı, Eskişehir. CRS: EPSG:32636. Listings: Emlakjet 'Satılık Arsa', n = 300.

| Column | Unit | Source / description |
|---|---|---|
| id | - | Sequential id (public) |
| ilan_no | - | Emlakjet listing number (private appendix only) |
| latitude | deg | WGS84 latitude of the parcel centroid (listing map) |
| longitude | deg | WGS84 longitude of the parcel centroid (listing map) |
| x | m | UTM 36N easting (EPSG:32636) |
| y | m | UTM 36N northing (EPSG:32636) |
| unit_tl_m2 | TL/m² | LABEL: price / area (Emlakjet, collected 17.11–17.12.2026) |
| area_m2 | m² | Parcel area (listing) |
| log_area | ln m² | Natural log of the parcel area |
| far_kaks_f | ratio | Emsal / KAKS (listing); 0 when not given |
| has_kaks | 0/1 | 1 if KAKS is given in the listing |
| gabari_f | m | Gabari (listing); 0 when not given |
| has_gabari | 0/1 | 1 if gabari is given |
| imar_Arazi | 0/1 | İmar durumu = Arazi (listing, one-hot) |
| imar_Bag_ve_Bahce | 0/1 | İmar durumu = Bag_ve_Bahce (listing, one-hot) |
| imar_Konut_Imarli | 0/1 | İmar durumu = Konut_Imarli (listing, one-hot) |
| imar_Konut_Ticaret_Alani | 0/1 | İmar durumu = Konut_Ticaret_Alani (listing, one-hot) |
| imar_Tarla | 0/1 | İmar durumu = Tarla (listing, one-hot) |
| imar_Villa_Imarli | 0/1 | İmar durumu = Villa_Imarli (listing, one-hot) |
| imar_Diger | 0/1 | İmar durumu = Diger (listing, one-hot) |
| tapu_Hisseli_Tapu | 0/1 | Tapu durumu = Hisseli_Tapu (listing, one-hot) |
| tapu_Kooperatiften_Tapu | 0/1 | Tapu durumu = Kooperatiften_Tapu (listing, one-hot) |
| tapu_Mustakil_Tapulu | 0/1 | Tapu durumu = Mustakil_Tapulu (listing, one-hot) |
| tapu_Diger | 0/1 | Tapu durumu = Diger (listing, one-hot) |
| ndvi | - | Sentinel-2 L2A median NDVI (B8,B4), May–Oct 2026, 10 m; 250 m mean |
| ndbi | - | Sentinel-2 L2A median NDBI (B11,B8), May–Oct 2026, 20 m; 250 m mean |
| mndwi | - | Sentinel-2 L2A median MNDWI (B3,B11), May–Oct 2026, 20 m; 250 m mean |
| viirs | nW/cm²/sr | VIIRS DNB monthly (VCMSLCFG) median radiance, Jun 2025–Nov 2026, ~460 m; 250 m mean |
| elev | m | SRTM GL1 elevation, 30 m; 250 m mean |
| slope | deg | Slope from SRTM, 30 m; 250 m mean |
| built_share | ratio | GHSL P2023A built-up surface share 2020, 100 m; 250 m mean |
| built_change | ratio | GHSL built-up share change 2010→2020, 100 m; 250 m mean |
| wc_tree_frac | ratio | ESA WorldCover v200 (2021, 10 m) share of class 10 within 250 m |
| wc_grass_frac | ratio | ESA WorldCover v200 (2021, 10 m) share of class 30 within 250 m |
| wc_crop_frac | ratio | ESA WorldCover v200 (2021, 10 m) share of class 40 within 250 m |
| wc_built_frac | ratio | ESA WorldCover v200 (2021, 10 m) share of class 50 within 250 m |
| wc_bare_frac | ratio | ESA WorldCover v200 (2021, 10 m) share of class 60 within 250 m |
| wc_water_frac | ratio | ESA WorldCover v200 (2021, 10 m) share of class 80 within 250 m |
| dist_main_road_m | m | Distance to nearest OSM 'main_road' ({'highway': ['motorway', 'trunk', 'primary', 'secondary', 'motorway_link', 'trunk_link', 'primary_link']}), OSM see OSM layer, 30 m grid |
| dist_tram_stop_m | m | Distance to nearest OSM 'tram_stop' ({'railway': 'tram_stop'}), OSM see OSM layer, 30 m grid |
| dist_bus_stop_m | m | Distance to nearest OSM 'bus_stop' ({'highway': 'bus_stop'}), OSM see OSM layer, 30 m grid |
| n_bus_stop_1km | count | Number of OSM 'bus_stop' within 1 km, OSM see OSM layer |
| dist_rail_station_m | m | Distance to nearest OSM 'rail_station' ({'railway': 'station'}), OSM see OSM layer, 30 m grid |
| dist_school_m | m | Distance to nearest OSM 'school' ({'amenity': 'school'}), OSM see OSM layer, 30 m grid |
| n_school_1km | count | Number of OSM 'school' within 1 km, OSM see OSM layer |
| dist_hospital_m | m | Distance to nearest OSM 'hospital' ({'amenity': 'hospital'}), OSM see OSM layer, 30 m grid |
| dist_park_m | m | Distance to nearest OSM 'park' ({'leisure': 'park'}), OSM see OSM layer, 30 m grid |
| dist_university_m | m | Distance to nearest OSM 'university' ({'amenity': 'university'}), OSM see OSM layer, 30 m grid |
| dist_river_m | m | Distance to nearest OSM 'river' ({'waterway': 'river'}), OSM see OSM layer, 30 m grid |
| dist_industrial_m | m | Distance to nearest OSM 'industrial' ({'landuse': 'industrial'}), OSM see OSM layer, 30 m grid |
| dist_center_m | m | Euclidean distance to Eskişehir centre (Köprübaşı) |
