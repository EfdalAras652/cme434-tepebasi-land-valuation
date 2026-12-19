// =====================================================================
// CME434 - Parcel Valuation | Adım 1: Çalışma alanı + Sentinel-2 RGB
// Çalışma alanı: Tepebaşı, Eskişehir
// Result used in the report: image date 2026-11-09, area 1322 km² (geoBoundaries ADM2).
// =====================================================================

// ---------- Ayarlar ----------
var PROJECT_TITLE = 'A GIS and ML-Based Land Parcel Valuation System for Decision Support';
var STUDENTS      = 'Efdal Onur Aras, Hakan Bolat, Furkan Mortaş';
var SUPERVISOR    = 'Dr. Öğr. Üyesi Sohaib K. M. Abujayyab';
var START = '2026-09-15';      // arama penceresi (son ~3 ay)
var END   = '2026-12-18';
var MAX_CLOUD = 0.05;          // ilçe içinde en fazla %5 bulut
var MIN_COVER = 0.98;          // ilçenin en az %98'i görüntüde olsun
var MANUAL_DATE = null;        // ör. '2026-11-28' yazarsanız o tarih kullanılır

// ---------- 1) İlçe sınırı (geoBoundaries ADM2) ----------
var esk = ee.Geometry.Rectangle([29.8, 39.4, 31.4, 40.3]);   // Eskişehir çevresi
var nameF = function (field) {
  return ee.Filter.or(
    ee.Filter.stringContains(field, 'Tepeba'),
    ee.Filter.stringContains(field, 'TEPEBA'),
    ee.Filter.stringContains(field, 'tepeba'));
};
var geoBAll = ee.FeatureCollection('WM/geoLab/geoBoundaries/600/ADM2').filterBounds(esk);
var gaulAll = ee.FeatureCollection('FAO/GAUL/2015/level2').filterBounds(esk);
var geoB = geoBAll.filter(nameF('shapeName'));
var gaul = gaulAll.filter(nameF('ADM2_NAME'));
var bbox = ee.FeatureCollection([ee.Feature(
  ee.Geometry.Rectangle([30.15, 39.76, 30.75, 40.12]), {name: 'Tepebasi_bbox'})]);
var aoi = ee.FeatureCollection(ee.Algorithms.If(geoB.size().gt(0), geoB,
            ee.Algorithms.If(gaul.size().gt(0), gaul, bbox)));
var aoiGeom = aoi.geometry();
print('Sınır kaynağı (geoBoundaries / GAUL kayıt sayısı):', geoB.size(), gaul.size());
print('Tepebaşı alanı (km²):', aoiGeom.area(100).divide(1e6));   // 1322 km²

// ---------- 2) Sentinel-2 L2A koleksiyonu ----------
var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(aoiGeom)
  .filterDate(START, END)
  .map(function (img) { return img.set('date', img.date().format('YYYY-MM-dd')); });

// Her tarih için: ilçeyi kaplama oranı ve SCL bandından ilçe içi bulut oranı
var dates = ee.List(s2.aggregate_array('date')).distinct();
var stats = ee.FeatureCollection(dates.map(function (d) {
  var mos = s2.filter(ee.Filter.eq('date', d)).mosaic();
  var scl = mos.select('SCL');
  var cloud = scl.eq(3).or(scl.eq(8)).or(scl.eq(9)).or(scl.eq(10)).rename('cloud');
  var cover = mos.select('B4').mask().gt(0).unmask(0).rename('cover');
  var r = cloud.addBands(cover).reduceRegion({
    reducer: ee.Reducer.mean(), geometry: aoiGeom, scale: 200, maxPixels: 1e10});
  return ee.Feature(null, {date: d, cloud: r.get('cloud'), cover: r.get('cover')});
}));
print('Aday tarihler (cloud = bulut oranı, cover = kaplama):', stats.sort('date', false));

// En yeni, tam kaplayan ve bulutsuz tarih; yoksa en az bulutlu tam kaplayan tarih
var good = stats.filter(ee.Filter.gte('cover', MIN_COVER))
                .filter(ee.Filter.lte('cloud', MAX_CLOUD))
                .sort('date', false);
var fallback = stats.filter(ee.Filter.gte('cover', 0.9)).sort('cloud');
var autoDate = ee.String(ee.Algorithms.If(good.size().gt(0),
  good.first().get('date'), fallback.first().get('date')));
var bestDate = MANUAL_DATE ? ee.String(MANUAL_DATE) : autoDate;

// ---------- 3) Seçilen tarihin mozaiği ----------
var dayCol = s2.filter(ee.Filter.eq('date', bestDate));
var image = dayCol.mosaic().clip(aoiGeom);
print('Kullanılan Sentinel-2 sahneleri:', dayCol.aggregate_array('system:index'));

var rgbVis = {bands: ['B4', 'B3', 'B2'], min: 0, max: 2000, gamma: 1.2};
Map.setOptions('SATELLITE');
Map.centerObject(aoiGeom, 10);
Map.addLayer(image, rgbVis, 'Sentinel-2 RGB (B4-B3-B2)');
var outline = ee.Image().byte().paint({featureCollection: aoi, color: 1, width: 3});
Map.addLayer(outline, {palette: ['FF0000']}, 'Tepebaşı sınırı');

// (İsteğe bağlı) İlan noktaları: value_points.csv'yi Assets > New > CSV ile
// yükleyin (X = lon, Y = lat kolonlarını seçin), sonra aşağıdaki satırları açın.
// var pts = ee.FeatureCollection('projects/PROJE_ID/assets/value_points');
// Map.addLayer(pts, {color: 'yellow'}, 'İlanlar (n=300)');

// ---------- 4) Harita üstü etiketler (tarih açıklaması) ----------
bestDate.evaluate(function (d) {
  var title = ui.Panel({
    widgets: [
      ui.Label(PROJECT_TITLE, {fontWeight: 'bold', fontSize: '14px', margin: '2px 6px'}),
      ui.Label('Çalışma alanı: Tepebaşı, Eskişehir', {fontSize: '12px', margin: '2px 6px'}),
      ui.Label('Öğrenciler: ' + STUDENTS, {fontSize: '12px', margin: '2px 6px'}),
      ui.Label('Danışman: ' + SUPERVISOR, {fontSize: '12px', margin: '2px 6px'})
    ],
    style: {position: 'top-left', backgroundColor: 'rgba(255,255,255,0.85)'}
  });
  var dateBox = ui.Panel({
    widgets: [
      ui.Label('Sentinel-2 L2A doğal renk (B4-B3-B2), 10 m',
               {fontSize: '12px', margin: '2px 6px'}),
      ui.Label('Görüntü tarihi: ' + d,
               {fontWeight: 'bold', fontSize: '16px', color: 'b00000', margin: '2px 6px'})
    ],
    style: {position: 'bottom-left', backgroundColor: 'rgba(255,255,255,0.85)'}
  });
  Map.add(title);
  Map.add(dateBox);
  print('SEÇİLEN GÖRÜNTÜ TARİHİ:', d);
});

// ---------- 5) Rapor için PNG ve GeoTIFF ----------
var visImg = image.visualize(rgbVis).blend(outline.visualize({palette: ['FF0000']}));
print('Hızlı PNG önizleme linki (2048 px):', visImg.getThumbURL({
  region: aoiGeom.bounds(), dimensions: 2048, format: 'png'}));

// Tasks sekmesinden "Run" ile Google Drive'a 10 m GeoTIFF gönderilir
Export.image.toDrive({
  image: visImg,
  description: 'Tepebasi_S2_RGB_10m',
  folder: 'CME434',
  region: aoiGeom.bounds(),
  scale: 10,
  crs: 'EPSG:32636',
  maxPixels: 1e10
});
