// CME434 - Parcel Valuation | Adım 2: GEE özellik katmanlarını dışa aktarma
// Çıktı: Tepebaşı için 30 m, EPSG:32636, 9 bantlı GeoTIFF + ilçe sınırı (GeoJSON)

// 1) İlçe sınırı (1. script ile aynı kaynak) + 1 km tampon
var esk = ee.Geometry.Rectangle([29.8, 39.4, 31.4, 40.3]);
var aoi = ee.FeatureCollection('WM/geoLab/geoBoundaries/600/ADM2')
  .filterBounds(esk)
  .filter(ee.Filter.or(ee.Filter.stringContains('shapeName', 'Tepeba'),
                       ee.Filter.stringContains('shapeName', 'TEPEBA')));
var aoiGeom = aoi.geometry();
var region = aoiGeom.buffer(1000);          // sınırdaki ilanlar için 1 km pay
print('Sınır kayıt sayısı (1 olmalı):', aoi.size());

// 2) Sentinel-2 indeksleri: 2026 yaz–sonbahar bulutsuz medyanı
var S2_START = '2026-05-01', S2_END = '2026-10-31';
var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(region).filterDate(S2_START, S2_END)
  .map(function (img) {
    var scl = img.select('SCL');
    var clear = scl.neq(3).and(scl.neq(8)).and(scl.neq(9)).and(scl.neq(10));
    return img.updateMask(clear).divide(10000);
  })
  .median();
var ndvi  = s2.normalizedDifference(['B8', 'B4']).rename('ndvi');
var ndbi  = s2.normalizedDifference(['B11', 'B8']).rename('ndbi');
var mndwi = s2.normalizedDifference(['B3', 'B11']).rename('mndwi');

// 3) VIIRS gece ışığı: son 12 ay ortalama radyans
var viirs = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG')
  .filterDate('2025-06-01', '2026-12-01').select('avg_rad')
  .median().rename('viirs');

// 4) Rakım ve eğim (SRTM 30 m)
var dem = ee.Image('USGS/SRTMGL1_003').select('elevation').rename('elev');
var slope = ee.Terrain.slope(dem).rename('slope');

// 5) Arazi örtüsü (ESA WorldCover 2021, 10 m, sınıf kodu)
var lc = ee.ImageCollection('ESA/WorldCover/v200').first().select('Map').rename('landcover');

// 6) Yapılaşma oranı ve değişimi (GHSL, 100 m)
var b2020 = ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S/2020').select('built_surface').divide(10000);
var b2010 = ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S/2010').select('built_surface').divide(10000);
var built = b2020.rename('built_share');
var builtChange = b2020.subtract(b2010).rename('built_change');

// 7) Tek bir yığın
var stack = ee.Image.cat([ndvi, ndbi, mndwi, viirs, dem, slope, lc, built, builtChange])
  .toFloat().clip(region);
print('Bantlar:', stack.bandNames());
print('Örnek ortalamalar (boş olmamalı):', stack.reduceRegion({
  reducer: ee.Reducer.mean(), geometry: aoiGeom, scale: 300, maxPixels: 1e10}));

// Önizleme
Map.centerObject(aoiGeom, 10);
Map.addLayer(ndvi.clip(aoiGeom), {min: 0, max: 0.6, palette: ['brown', 'yellow', 'green']}, 'NDVI');
Map.addLayer(viirs.clip(aoiGeom), {min: 0, max: 40, palette: ['black', 'yellow', 'white']}, 'VIIRS', false);
Map.addLayer(slope.clip(aoiGeom), {min: 0, max: 30}, 'Eğim', false);
Map.addLayer(ee.Image().byte().paint(aoi, 1, 2), {palette: ['red']}, 'Sınır');

// 8) Dışa aktarma (Tasks sekmesinden iki görevi de Run edin)
Export.image.toDrive({
  image: stack, description: 'Tepebasi_features_30m', folder: 'CME434',
  region: region, scale: 30, crs: 'EPSG:32636', maxPixels: 1e10
});
Export.table.toDrive({
  collection: aoi, description: 'Tepebasi_boundary', folder: 'CME434',
  fileFormat: 'GeoJSON'
});

// NDVI legend (figure for the report)
var legend = ui.Panel({style: {position: 'bottom-left', padding: '6px 10px'}});
legend.add(ui.Label('NDVI – Sentinel-2 medyan (Mayıs–Ekim 2026)', {fontWeight: 'bold'}));
legend.add(ui.Thumbnail({
  image: ee.Image.pixelLonLat().select(0),
  params: {bbox: [0, 0, 1, 0.1], dimensions: '200x15', format: 'png',
           min: 0, max: 1, palette: ['brown', 'yellow', 'green']},
  style: {margin: '4px 0'}}));
legend.add(ui.Panel([ui.Label('0 (çıplak toprak)'), ui.Label('0.6+ (yoğun bitki)', {margin: '0 0 0 40px'})],
  ui.Panel.Layout.flow('horizontal')));
legend.add(ui.Label('Tepebaşı, Eskişehir | 30 m', {fontSize: '11px'}));
Map.add(legend);
