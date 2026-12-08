/* BECC Metro TOD Access Viewer (version 1)
   Built on the Bengaluru Metro Station Viewer (JUSP-Metro-Walkability, version 4).
   All data is read from data/config.json and the files it names, so any layer can be
   replaced without changing this code. Map library: OpenLayers (lib/ol.js). */
(function () {
  'use strict';

  var CFG = null, map = null, STATIONS = [], selected = null, L = {}, stById = {};
  var $ = function (id) { return document.getElementById(id) || DUMMY; };
  var DUMMY = { style: {}, dataset: {}, classList: { add: function () {}, remove: function () {}, toggle: function () {}, contains: function () { return false; } },
    appendChild: function () {}, addEventListener: function () {}, querySelectorAll: function () { return []; }, getBoundingClientRect: function () { return { right: 0 }; }, hidden: true, value: '' };
  var esc = function (t) { return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var num = function (v) { var n = parseFloat(v); return isNaN(n) ? null : n; };
  var f2 = function (v) { var n = num(v); return n == null ? '–' : n.toFixed(2); };
  var f1 = function (v) { var n = num(v); return n == null ? '–' : n.toFixed(1); };
  var f0 = function (v) { var n = num(v); return n == null ? '–' : Math.round(n).toLocaleString('en-IN'); };
  function setStatus(msg, warn) { var s = $('status'); s.innerHTML = msg || ''; s.className = 'status' + (warn ? ' warn' : ''); }

  // ------------------------------------------------------------ loading
  // On a web server the data files are fetched. Opened straight from a folder, browsers block
  // that, so the viewer loads data/fallback-data.js (built by tools/make_fallback.py) instead.
  var FALLBACK = null;
  function loadFallback() {
    if (FALLBACK) return Promise.resolve(FALLBACK);
    return new Promise(function (ok) {
      var s = document.createElement('script'); s.src = 'data/fallback-data.js';
      s.onload = function () { FALLBACK = window.FALLBACK_DATA || {}; ok(FALLBACK); };
      s.onerror = function () { FALLBACK = {}; ok(FALLBACK); };
      document.head.appendChild(s);
    });
  }
  function getText(key, url) {
    if (!url) return Promise.resolve(null);
    var viaFile = function () { return loadFallback().then(function (f) { return f[key] || null; }); };
    if (location.protocol === 'file:') return viaFile();
    return fetch(url, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(url); return r.text(); }).catch(viaFile);
  }

  var KEYS = ['stations', 'lines', 'boundary', 'wards', 'entrances', 'roads', 'circles'];
  function boot() {
    getText('config', 'data/config.json').then(function (t) {
      if (!t) { setStatus('Could not read data/config.json.', true); return; }
      CFG = JSON.parse(t);
      $('appTitle').textContent = CFG.title; $('appSub').textContent = CFG.subtitle || ''; document.title = CFG.title;
      initMap();
      return Promise.all(KEYS.map(function (k) { return getText(k, CFG.data[k]); })).then(function (r) {
        var d = {}; KEYS.forEach(function (k, i) { d[k] = r[i]; });
        [['lines', L.lines], ['boundary', L.boundary], ['wards', L.wards], ['entrances', L.entr], ['roads', L.roads],
         ['circles', L.circles]].forEach(function (p) { if (d[p[0]]) addGeoJSON(p[1], d[p[0]]); });
        if (d.stations) setStations(d.stations); else setStatus('No station file found.', true);
        buildLegends(); buildRank();
        if (location.protocol === 'file:') setStatus('Opened from a folder: using the copy of the data built into the viewer. On GitHub Pages it reads the files in <code>data</code> directly.', false);
        if (!openFromHash()) fitAll();
        if (window.innerWidth <= 760 && !selected) togglePanel(true);
      });
    }).catch(function (e) { console.error(e); setStatus('Something went wrong while loading: ' + esc(e.message), true); });
  }

  // ------------------------------------------------------------ CSV
  function parseCSV(text) {
    var rows = [], row = [], f = '', q = false;
    text = text.replace(/^﻿/, '');
    for (var i = 0; i < text.length; i++) {
      var c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
      else if (c === '"') q = true;
      else if (c === ',') { row.push(f); f = ''; }
      else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(f); rows.push(row); row = []; f = ''; }
      else f += c;
    }
    if (f !== '' || row.length) { row.push(f); rows.push(row); }
    var head = rows.shift().map(function (h) { return h.trim(); });
    return rows.filter(function (r) { return r.join('').trim() !== ''; }).map(function (r) {
      var o = {}; head.forEach(function (h, k) { o[h] = (r[k] || '').trim(); }); return o;
    });
  }

  // ------------------------------------------------------------ map and layers
  var gj = new ol.format.GeoJSON();
  function addGeoJSON(layer, text) {
    var feats = gj.readFeatures(JSON.parse(text), { dataProjection: 'EPSG:4326', featureProjection: 'EPSG:3857' });
    layer.getSource().clear(); layer.getSource().addFeatures(feats);
  }
  function hexA(hex, a) { var h = hex.replace('#', ''); return 'rgba(' + parseInt(h.substr(0, 2), 16) + ',' + parseInt(h.substr(2, 2), 16) + ',' + parseInt(h.substr(4, 2), 16) + ',' + a + ')'; }
  function bandCol(b) { return (CFG.bands || {})[b] || '#999'; }
  function lineCol(n) { return CFG.lines[n] || '#777'; }

  function initMap() {
    L.osm = new ol.layer.Tile({ source: new ol.source.OSM({ crossOrigin: 'anonymous' }) });
    L.sat = new ol.layer.Tile({ visible: false, source: new ol.source.XYZ({
      url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      maxZoom: 19, crossOrigin: 'anonymous', attributions: 'Imagery &copy; Esri' }) });
    L.plans = {};
    (CFG.planImages || []).forEach(function (p) {
      var lyr = new ol.layer.Tile({ visible: false, opacity: 0.7, source: new ol.source.XYZ({ url: p.url, maxZoom: 20, crossOrigin: 'anonymous', attributions: p.label }) });
      lyr.set('cfg', p); L.plans[p.id] = lyr;
      var o = document.createElement('option'); o.value = p.id; o.textContent = p.label; $('planSel').appendChild(o);
    });
    L.landuse = new ol.layer.Vector({ visible: false, opacity: 0.6, source: new ol.source.Vector(), style: landuseStyle });
    L.wards = new ol.layer.Vector({ visible: false, source: new ol.source.Vector(), style: wardStyle, declutter: true });
    L.roads = new ol.layer.Vector({ source: new ol.source.Vector(), style: roadStyle });
    L.circles = new ol.layer.Vector({ visible: false, source: new ol.source.Vector(), style: circleStyle });
    L.boundary = new ol.layer.Vector({ source: new ol.source.Vector(), style: boundaryStyle });
    L.lines = new ol.layer.Vector({ source: new ol.source.Vector(), style: lineStyle });
    L.entr = new ol.layer.Vector({ source: new ol.source.Vector(), style: entrStyle });
    L.halo = new ol.layer.Vector({ source: new ol.source.Vector(), style: haloStyle });
    L.stations = new ol.layer.Vector({ source: new ol.source.Vector(), style: stationStyle, declutter: true });
    var plans = Object.keys(L.plans).map(function (k) { return L.plans[k]; });
    map = new ol.Map({
      target: 'map',
      layers: [L.osm, L.sat].concat(plans).concat([L.landuse, L.wards, L.circles, L.boundary, L.roads, L.lines, L.entr, L.halo, L.stations]),
      view: new ol.View({ center: ol.proj.fromLonLat(CFG.center), zoom: CFG.zoom, minZoom: 10.5, maxZoom: 20,
        extent: ol.proj.transformExtent(CFG.extent, 'EPSG:4326', 'EPSG:3857'), constrainOnlyCenter: true }),
      controls: ol.control.defaults.defaults({ attributionOptions: { collapsible: true } }).extend([new ol.control.ScaleLine()])
    });
    var tipEl = document.createElement('div'); tipEl.className = 'ol-tooltip';
    var tip = new ol.Overlay({ element: tipEl, offset: [12, -6], positioning: 'bottom-left' }); map.addOverlay(tip);
    var hitStation = function (px) { return map.forEachFeatureAtPixel(px, function (f) { return f; }, { layerFilter: function (l) { return l === L.stations; }, hitTolerance: 4 }); };
    var hitRoad = function (px) { return map.forEachFeatureAtPixel(px, function (f) { return f; }, { layerFilter: function (l) { return l === L.roads; }, hitTolerance: 4 }); };
    map.on('pointermove', function (e) {
      var ll = ol.proj.toLonLat(e.coordinate); $('coords').textContent = ll[1].toFixed(5) + ', ' + ll[0].toFixed(5);
      if (e.dragging) return;
      var f = hitStation(e.pixel); map.getTargetElement().style.cursor = f ? 'pointer' : '';
      if (f) { tipEl.textContent = f.get('st').short + ' station'; tip.setPosition(e.coordinate); return; }
      var g = map.forEachFeatureAtPixel(e.pixel, function (x, l) { return [x, l]; },
        { layerFilter: function (l) { return l === L.entr || l === L.roads || l === L.circles || l === L.wards || l === L.landuse; }, hitTolerance: 3 });
      if (g) { var t = featTip(g[0], g[1]); if (t) { tipEl.textContent = t; tip.setPosition(e.coordinate); if (g[1] === L.roads) map.getTargetElement().style.cursor = 'pointer'; return; } }
      tip.setPosition(undefined);
    });
    map.on('singleclick', function (e) {
      var f = hitStation(e.pixel); if (f) { select(f.get('st'), false); return; }
      var z = hitRoad(e.pixel); if (z && stById[z.get('station_id')]) select(stById[z.get('station_id')], false);
    });
    map.getView().on('change:resolution', function () { L.stations.changed(); });
    wire();
  }

  // ------------------------------------------------------------ styles
  var styleCache = {};
  function stationStyle(f, res) {
    var s = f.get('st'), lbl = res < 40, sel = selected && selected.id === s.id, key = s.id + lbl + sel;
    if (styleCache[key]) return styleCache[key];
    var out = [new ol.style.Style({ image: new ol.style.Circle({ radius: 7, fill: new ol.style.Fill({ color: lineCol(s.line) }),
      stroke: new ol.style.Stroke({ color: '#fff', width: 2.5 }) }), zIndex: 10 })];
    if (lbl) out.push(new ol.style.Style({ text: new ol.style.Text({ text: s.short, offsetY: -17, font: 'bold 11.5px Verdana, sans-serif',
      fill: new ol.style.Fill({ color: '#0E0F0F' }), stroke: new ol.style.Stroke({ color: '#fff', width: 3.5 }) }), zIndex: sel ? 20 : 5 }));
    styleCache[key] = out; return out;
  }
  function lineStyle(f) {
    return [new ol.style.Style({ stroke: new ol.style.Stroke({ color: '#fff', width: 8 }) }),
            new ol.style.Style({ stroke: new ol.style.Stroke({ color: f.get('colour') || lineCol(f.get('line')), width: 4.5 }) })];
  }
  // reached roads: colour by time band, width by road type. Pedestrian-only links are used for routing but not drawn
  // (road-centreline method).
  // With a station selected, the other stations' roads are dimmed.
  var roadSt = {};
  var WIDTH = { 'Arterial': 5, 'Sub-arterial': 4.2, 'Collector': 3.6, 'Local': 2.6, 'Service road': 2, 'Track': 2 };
  function isPath(rc) { return !WIDTH[rc]; }
  function band(f) { return f.get('band') || (+f.get('minutes') === 6 ? '0-6 min' : '6-12 min'); }
  function roadStyle(f, res) {
    var rc = f.get('road_class'), b = band(f), sel = selected && selected.id === f.get('station_id'), dim = selected && !sel;
    if (isPath(rc)) return null;
    var zoomOut = res > 12, k = rc + b + sel + dim + zoomOut;
    if (!roadSt[k]) {
      var w = isPath(rc) ? 1.6 : WIDTH[rc]; if (zoomOut) w = Math.max(1.2, w * 0.6);
      roadSt[k] = new ol.style.Style({ stroke: new ol.style.Stroke({ color: hexA(bandCol(b), dim ? 0.25 : 0.95), width: w,
        lineDash: isPath(rc) ? [4, 3] : undefined, lineCap: 'round' }), zIndex: (sel ? 20 : 0) + (b === '0-6 min' ? 2 : 1) });
    }
    return roadSt[k];
  }
  var circSt = { 500: new ol.style.Style({ stroke: new ol.style.Stroke({ color: '#0E0F0F', width: 1.2, lineDash: [6, 5] }) }),
                 1000: new ol.style.Style({ stroke: new ol.style.Stroke({ color: '#0E0F0F', width: 1.1, lineDash: [2, 4] }) }) };
  // with a station selected, only its own circles are drawn
  function circleStyle(f) { if (selected && f.get('station_id') !== selected.id) return null; return circSt[f.get('radius_m')] || circSt[500]; }
  var boundSt = [new ol.style.Style({ stroke: new ol.style.Stroke({ color: '#fff', width: 6 }) }),
                 new ol.style.Style({ stroke: new ol.style.Stroke({ color: '#0E0F0F', width: 2.6 }) })];
  function boundaryStyle() { return boundSt; }
  function wardStyle(f, res) {
    var st = [new ol.style.Style({ fill: new ol.style.Fill({ color: 'rgba(255,255,255,0.01)' }), stroke: new ol.style.Stroke({ color: 'rgba(14,15,15,0.45)', width: 0.9 }) })];
    if (res < 12) st.push(new ol.style.Style({ text: new ol.style.Text({ text: f.get('ward_name'), font: '11px Verdana, sans-serif', overflow: false,
      fill: new ol.style.Fill({ color: '#5C5C5C' }), stroke: new ol.style.Stroke({ color: '#fff', width: 3 }) }) }));
    return st;
  }
  var entrSt = new ol.style.Style({ image: new ol.style.RegularShape({ points: 4, radius: 5, angle: Math.PI / 4,
    fill: new ol.style.Fill({ color: '#0E0F0F' }), stroke: new ol.style.Stroke({ color: '#fff', width: 1.2 }) }) });
  function entrStyle(f, res) { return res < 6 ? entrSt : null; }
  function haloStyle(f) {
    if (f.getGeometry().getType() === 'Point') return new ol.style.Style({ image: new ol.style.Circle({ radius: 15,
      fill: new ol.style.Fill({ color: 'rgba(254,218,10,0.35)' }), stroke: new ol.style.Stroke({ color: '#0E0F0F', width: 2 }) }) });
    return new ol.style.Style({ stroke: new ol.style.Stroke({ color: '#0E0F0F', width: 2.5 }) });
  }
  var luSt = {};
  function landuseStyle(f) {
    var v = f.get(CFG.landuse.field);
    if (!luSt[v]) luSt[v] = new ol.style.Style({ fill: new ol.style.Fill({ color: CFG.landuse.colours[v] || '#ddd' }) });
    return luSt[v];
  }
  function featTip(f, l) {
    if (l === L.entr) return f.get('entrance_name') || f.get('entrance_id');
    if (l === L.roads) { var s = stById[f.get('station_id')];
      return (f.get('name') ? f.get('name') + ', ' : '') + String(f.get('road_class') || '').toLowerCase() + ', ' + band(f) +
        ' from ' + (s ? s.short : f.get('station_id')) + ' (' + Math.round(+f.get('length_m') || 0) + ' m)'; }
    if (l === L.circles) return f.get('radius_m') + ' m straight-line circle (comparison only)';
    if (l === L.landuse) return f.get(CFG.landuse.field) + ' (2017)';
    if (l === L.wards) return 'Ward ' + f.get('ward_id') + ': ' + f.get('ward_name');
    return null;
  }

  // ------------------------------------------------------------ stations
  function setStations(text) {
    STATIONS = parseCSV(text).map(function (r) {
      return { row: r, id: r.station_id, name: r.station_name, short: r.short_name || r.station_name, line: r.line,
        lat: num(r.latitude), lon: num(r.longitude) };
    });
    stById = {}; STATIONS.forEach(function (s) { stById[s.id] = s; });
    var feats = STATIONS.filter(function (s) { return s.lat != null; }).map(function (s) {
      var f = new ol.Feature({ geometry: new ol.geom.Point(ol.proj.fromLonLat([s.lon, s.lat])) }); f.set('st', s); return f; });
    L.stations.getSource().clear(); L.stations.getSource().addFeatures(feats);
    var dl = $('stationList'); dl.innerHTML = '';
    STATIONS.slice().sort(function (a, b) { return a.short.localeCompare(b.short); })
      .forEach(function (s) { var o = document.createElement('option'); o.value = s.short; dl.appendChild(o); });
  }

  // ------------------------------------------------------------ station ranking
  var rankKey = 'roads_12min_km', rankAsc = false;
  function buildRank() {
    var cols = [['short', 'Station'], ['roads_6min_km', '6 min'], ['roads_12min_km', '12 min'], ['riders_wkday', 'Riders']];
    var val = function (s, k) { return k === 'short' ? s.short : num(s.row[k]); };
    var list = STATIONS.slice().sort(function (a, b) {
      var x = val(a, rankKey), y = val(b, rankKey), d;
      if (rankKey === 'short') d = String(x).localeCompare(String(y)); else d = (x == null ? -1 : x) - (y == null ? -1 : y);
      return rankAsc ? d : -d;
    });
    var h = '<thead><tr>' + cols.map(function (c) {
      return '<th data-k="' + c[0] + '"' + (c[0] === 'short' ? '' : ' class="v"') + (c[0] === rankKey ? ' aria-sort="' + (rankAsc ? 'ascending' : 'descending') + '"' : '') + '>' +
        c[1] + (c[0] === rankKey ? (rankAsc ? ' \u25B2' : ' \u25BC') : '') + '</th>';
    }).join('') + '</tr></thead><tbody>';
    h += list.map(function (s) {
      return '<tr data-id="' + esc(s.id) + '"' + (selected && selected.id === s.id ? ' class="sel"' : '') + ' tabindex="0">' +
        '<td>' + esc(s.short) + '</td><td class="v">' + f1(s.row.roads_6min_km) + '</td><td class="v">' + f1(s.row.roads_12min_km) + '</td>' +
        '<td class="v">' + (num(s.row.riders_wkday) == null ? '\u2013' : (num(s.row.riders_wkday) / 1000).toFixed(1) + 'k') + '</td></tr>';
    }).join('') + '</tbody>';
    var t = $('rankTable'); if (!t) return; t.innerHTML = h;
    Array.prototype.forEach.call(t.querySelectorAll('th'), function (th) {
      th.onclick = function () { var k = th.dataset.k; if (k === rankKey) rankAsc = !rankAsc; else { rankKey = k; rankAsc = k === 'short'; } buildRank(); };
    });
    Array.prototype.forEach.call(t.querySelectorAll('tbody tr'), function (tr) {
      var go = function () { var s = stById[tr.dataset.id]; if (s) select(s, true); };
      tr.onclick = go; tr.onkeydown = function (e) { if (e.key === 'Enter') go(); };
    });
  }

  // ------------------------------------------------------------ legends and station list
  function buildLegends() {
    var tot = { Core: 0, Standard: 0 };

    $('roadLegend').innerHTML = ['0-6 min', '6-12 min'].map(function (b) {
      return '<span class="sw line" style="background:' + bandCol(b) + '"></span><span>' + (b === '0-6 min' ? 'Within 6 minutes (500 m)' : '6 to 12 minutes (1,000 m)') + '</span><span class="n"></span>';
    }).join('') +
      (CFG.combined ? '<span></span><span class="n" style="grid-column:2 / 4">All stations, each road counted once: ' + f1(CFG.combined.roads_6min_km) + ' km within 6 min, ' + f1(CFG.combined.roads_12min_km) + ' km within 12 min</span>' : '');
    $('lineLegend').innerHTML = Object.keys(CFG.lines).map(function (l) {
      return '<span class="sw line" style="background:' + lineCol(l) + '"></span><span>' + l + ' Line</span><span class="n">' + STATIONS.length + ' stations</span>';
    }).join('');
    $('luLegend').innerHTML = Object.keys(CFG.landuse.colours).map(function (k) {
      return '<span class="sw poly" style="background:' + CFG.landuse.colours[k] + '"></span><span>' + esc(k) + '</span><span></span>';
    }).join('');
  }
  // ------------------------------------------------------------ station card
  function roadFeats(id) { return L.roads.getSource().getFeatures().filter(function (f) { return f.get('station_id') === id; }); }
  function roadExtent(id) { var e = ol.extent.createEmpty(); roadFeats(id).forEach(function (f) { var g = f.getGeometry(); if (g) ol.extent.extend(e, g.getExtent()); }); return ol.extent.isEmpty(e) ? null : e; }
  function select(s, zoom) {
    selected = s; L.halo.getSource().clear(); styleCache = {}; roadSt = {};
    renderCard(s); buildRank();
    if (s.lat != null) {
      var c = ol.proj.fromLonLat([s.lon, s.lat]);
      L.halo.getSource().addFeature(new ol.Feature({ geometry: new ol.geom.Point(c) }));
      if (zoom) { var e = roadExtent(s.id); if (e) map.getView().fit(e, { padding: pad(), duration: 600, maxZoom: 16 }); else flyTo(c, 15); }
    }
    L.roads.changed(); L.stations.changed(); L.circles.changed();
    try { history.replaceState(null, '', '#st-' + encodeURIComponent(s.id)); } catch (e) {}
  }
  function closeCard() { $('card').hidden = true; selected = null; buildRank(); L.halo.getSource().clear(); styleCache = {}; roadSt = {}; L.roads.changed(); L.stations.changed(); L.circles.changed();
    try { history.replaceState(null, '', location.pathname); } catch (e) {} }
  function bar(pct, col) { return '<div class="bar"><i style="width:' + Math.min(100, pct) + '%;background:' + col + '"></i></div>'; }
  function renderCard(s) {
    var r = s.row, h = '', P = CFG.policy || {};
    h += '<h2><span>' + esc(s.short) + '</span></h2>';
    if (s.name !== s.short) h += '<div class="alt">' + esc(s.name) + '</div>';
    h += '<div class="chips"><span class="chip"><i style="background:' + lineCol(s.line) + '"></i>' + esc(s.line) + ' Line</span>' +
         (r.ward ? '<span class="chip">Ward: ' + esc(r.ward) + '</span>' : '') + '</div>';
    h += '<h3>Roads within walking time</h3>';
    h += '<div class="grid2"><div><div class="lab">6-minute walk (500 m)</div><div class="big">' + f1(r.roads_6min_km) + ' km</div></div>' +
         '<div><div class="lab">12-minute walk (1 km)</div><div class="big">' + f1(r.roads_12min_km) + ' km</div></div></div>';
    var T = [['Arterial', 'arterial'], ['Sub-arterial', 'sub_arterial'], ['Collector', 'collector'], ['Local street', 'local'], ['Service road', 'service']];
    h += '<table><tr><td class="small">Road type</td><td class="v small">6 min</td><td class="v small">12 min</td></tr>' +
         T.map(function (t) { return '<tr><td>' + t[0] + '</td><td class="v">' + f1(r[t[1] + '_6min_km']) + '</td><td class="v">' + f1(r[t[1] + '_12min_km']) + '</td></tr>'; }).join('') +
         '<tr><td>Station entrances</td><td class="v"></td><td class="v">' + esc(r.entrances) + '</td></tr></table>';
    h += '<p class="small">Road km is centreline length, each stretch counted once; roads stand in for the footpaths along them. Stairs, foot-over-bridges and stand-alone paths are used to find the routes but are not counted. Public streets and paths only, at ' + (P.walkSpeedKmh || 5) + ' km/h.</p>';
    var main6 = ['arterial', 'sub_arterial', 'collector', 'service'].reduce(function (a, k) { return a + (num(r[k + '_6min_km']) || 0); }, 0);
    h += '<h3>Footpath survey (within 6 minutes)</h3>';
    h += '<table><tr><td>Main roads, both sides</td><td class="v">' + f1(main6 * 2) + ' km</td></tr>' +
         '<tr><td>Local streets</td><td class="v">' + f1(r.local_6min_km) + ' km</td></tr></table>';
    h += '<p class="small">Main roads are surveyed on each side. Local streets 12 m wide or more are also surveyed on each side; narrower ones are surveyed as one line, as shared streets. Widths come from the KSRSAC 2017 road map.</p>';
    if (num(r.riders_wkday) != null) {
      var ph = num(r.peak_hour);
      var hr = function (x) { return (x % 12 || 12); }, ap = function (x) { return x < 12 ? ' am' : ' pm'; };
      var busy = ph == null ? '' : (ap(ph) === ap(ph + 1) ? hr(ph) + '\u2013' + hr(ph + 1) + ap(ph) : hr(ph) + ap(ph) + '\u2013' + hr(ph + 1) + ap(ph + 1));
      h += '<h3>Metro riders</h3>';
      h += '<div class="grid2"><div><div class="lab">Average weekday</div><div class="big">' + f0(r.riders_wkday) + '</div></div>' +
           '<div><div class="lab">Network rank</div><div class="big">' + esc(r.riders_rank) + ' <span class="of">of 83</span></div></div></div>';
      h += '<table class="kv">' +
           '<tr><td>Entries</td><td class="v">' + f0(r.entries_wkday) + '</td></tr>' +
           '<tr><td>Exits</td><td class="v">' + f0(r.exits_wkday) + '</td></tr>' +
           '<tr><td>Average weekend day</td><td class="v">' + f0(r.riders_weekend) + '</td></tr>' +
           (ph != null ? '<tr><td>Busiest hour</td><td class="v">' + busy + '</td></tr><tr><td>Movements in the busiest hour</td><td class="v">' + f0(r.peak_hour_movements) + '</td></tr>' : '') +
           '<tr><td>Entries in the morning (7\u201311 am)</td><td class="v">' + Math.round(num(r.am_entry_share) * 100) + '%</td></tr></table>';
      h += '<p class="small">Entries plus exits, September 2025 weekdays. Source: BMRCL station ridership (RTI), via OpenCity. A high morning entry share means most trips start here.</p>';
    }
    if (r.notes) h += '<h3>What shapes the reach</h3><ul>' + r.notes.split(' | ').map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul>';
    h += '<div class="actions"><button class="btn primary" id="cZoom">Zoom to roads</button><button class="btn" id="cLink">Copy link</button></div>';
    $('cardBody').innerHTML = h; $('card').hidden = false; $('card').scrollTop = 0;
    $('cZoom').onclick = function () { var e = roadExtent(s.id); if (e) map.getView().fit(e, { padding: pad(), duration: 600, maxZoom: 16 }); };
    $('cLink').onclick = function () {
      var u = location.href.split('#')[0] + '#st-' + encodeURIComponent(s.id);
      if (navigator.clipboard) navigator.clipboard.writeText(u).then(function () { $('cLink').textContent = 'Link copied'; }, function () {});
    };
  }

  // ------------------------------------------------------------ view helpers
  function pad() {
    var w = window.innerWidth, h = window.innerHeight;
    if (w <= 760) return [70, 30, $('card').hidden ? 80 : Math.round(h * 0.6) + 20, 30];
    var left = $('panel').classList.contains('collapsed') ? 30 : $('panel').getBoundingClientRect().right + 20;
    return [30, $('card').hidden ? 60 : 380, 40, left];
  }
  function flyTo(coord, zoom) {
    var view = map.getView(), size = map.getSize(), p = pad(), res = view.getResolutionForZoom(zoom);
    var px = (p[3] + size[0] - p[1]) / 2, py = (p[0] + size[1] - p[2]) / 2;
    view.animate({ center: [coord[0] + (size[0] / 2 - px) * res, coord[1] - (size[1] / 2 - py) * res], zoom: zoom, duration: 600 });
  }
  function fitAll() {
    var e = L.roads.getSource().getExtent();
    if (!e || !isFinite(e[0])) e = L.stations.getSource().getExtent();
    if (e && isFinite(e[0])) map.getView().fit(ol.extent.buffer(e, 300), { padding: pad(), maxZoom: 15 });
  }
  function openFromHash() {
    var m = /^#st-(.+)$/.exec(location.hash || ''); if (!m) return false;
    var s = stById[decodeURIComponent(m[1])]; if (s) { select(s, true); return true; } return false;
  }
  function togglePanel(force) {
    var p = $('panel'), c = force === true ? true : !p.classList.contains('collapsed');
    p.classList.toggle('collapsed', c); $('panelToggle').innerHTML = c ? '+' : '&#8211;';
  }

  // ------------------------------------------------------------ controls
  var landuseLoaded = false;
  function wire() {
    document.querySelectorAll('#baseSeg button').forEach(function (b) {
      b.onclick = function () {
        document.querySelectorAll('#baseSeg button').forEach(function (x) { x.classList.toggle('on', x === b); });
        L.osm.setVisible(b.dataset.v === 'osm'); L.sat.setVisible(b.dataset.v === 'sat');
      };
    });
    $('lyrRoads').onchange = function (e) { L.roads.setVisible(e.target.checked); };
    $('lyrCircles').onchange = function (e) { L.circles.setVisible(e.target.checked); };
    $('lyrStations').onchange = function (e) { L.stations.setVisible(e.target.checked); L.lines.setVisible(e.target.checked); L.halo.setVisible(e.target.checked); };
    $('lyrEntr').onchange = function (e) { L.entr.setVisible(e.target.checked); };
    $('lyrWards').onchange = function (e) { L.wards.setVisible(e.target.checked); };
    $('lyrLanduse').onchange = function (e) {
      var on = e.target.checked; L.landuse.setVisible(on); $('luLegend').hidden = !on;
      if (on && !landuseLoaded) {
        landuseLoaded = true; setStatus('Loading land use…');
        getText('landuse', CFG.data.landuse).then(function (t) {
          if (t) { addGeoJSON(L.landuse, t); setStatus(''); } else setStatus('Land-use file not found.', true);
        });
      }
    };
    $('planSel').onchange = function (e) {
      var id = e.target.value, op = parseFloat($('planOpacity').value);
      $('planNote').textContent = 'Plans show planned land use, not what is on the ground.';
      Object.keys(L.plans).forEach(function (k) {
        var lyr = L.plans[k], p = lyr.get('cfg'), on = k === id;
        lyr.setOpacity(op); lyr.setVisible(on);
        if (on) $('planNote').textContent = p.note || '';
      });
    };
    $('planOpacity').oninput = function (e) { Object.keys(L.plans).forEach(function (k) { L.plans[k].setOpacity(parseFloat(e.target.value)); }); };
    $('panelToggle').onclick = function () { togglePanel(); };
    $('cardClose').onclick = closeCard;
    $('aboutBtn').onclick = function () { $('about').hidden = false; };
    $('aboutClose').onclick = function () { $('about').hidden = true; };
    $('about').onclick = function (e) { if (e.target === this) this.hidden = true; };
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { if (!$('about').hidden) $('about').hidden = true; else if (!$('card').hidden) closeCard(); } });
    function doSearch() {
      var q = $('search').value.trim().toLowerCase(); if (!q) return;
      var s = STATIONS.filter(function (s) { return s.short.toLowerCase() === q || s.name.toLowerCase() === q; })[0] ||
              STATIONS.filter(function (s) { return s.short.toLowerCase().indexOf(q) >= 0 || s.name.toLowerCase().indexOf(q) >= 0; })[0];
      if (s) { setStatus(''); select(s, true); } else setStatus('No station matches “' + esc($('search').value) + '”.', false);
    }
    window.addEventListener('hashchange', openFromHash);
    $('search').addEventListener('change', doSearch);
    $('search').addEventListener('keydown', function (e) { if (e.key === 'Enter') doSearch(); });
  }

  window.TODViewer = { get map() { return map; }, get stations() { return STATIONS; }, layers: L };
  boot();
})();
