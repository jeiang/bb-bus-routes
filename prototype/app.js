(function () {
  'use strict';

  var P = window.PROTO;
  var HOME = P.home;
  var LINES = ['#0f766e', '#c0392b', '#2f6fed', '#a3541f'];
  var WALK_KMH = 4.8;

  var app = document.getElementById('app');
  var chrome, sheet, mapEl;

  var state = window.__state = {
    from: null,
    to: null,
    journey: null,
    query: '',
    route: null,
    picking: 'to',
    error: null
  };

  function esc(value) {
    return String(value === null || value === undefined ? '' : value).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }

  function span(minutes) {
    var hours = Math.floor(minutes / 60);
    var rest = Math.round(minutes % 60);
    if (!hours) return rest + ' min';
    return hours + ' h' + (rest ? ' ' + rest : '');
  }

  function plural(n, one, many) {
    return n + ' ' + (n === 1 ? one : many);
  }

  function every(headway) {
    if (!headway) return 'no timetable';
    if (headway > 120) return 'a few times a day';
    return 'every ' + headway + ' min';
  }

  function walkMin(metres) {
    return Math.max(1, Math.round(metres / 1000 / WALK_KMH * 60));
  }

  function haversine(lat1, lon1, lat2, lon2) {
    var R = 6371000;
    var p1 = lat1 * Math.PI / 180;
    var p2 = lat2 * Math.PI / 180;
    var dp = p2 - p1;
    var dl = (lon2 - lon1) * Math.PI / 180;
    var a = Math.sin(dp / 2) * Math.sin(dp / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
    return 2 * R * Math.asin(Math.sqrt(a));
  }

  function stopById(id) {
    for (var i = 0; i < P.stopsAll.length; i++) if (P.stopsAll[i].id === id) return P.stopsAll[i];
    return null;
  }

  function nearestStop(lat, lon) {
    var best = null;
    var bestMetres = Infinity;
    P.stopsAll.forEach(function (stop) {
      var metres = haversine(lat, lon, stop.lat, stop.lon);
      if (metres < bestMetres) { bestMetres = metres; best = stop; }
    });
    if (!best) return null;
    return { id: best.id, name: best.name, lat: best.lat, lon: best.lon, metres: Math.round(bestMetres), minutes: walkMin(bestMetres) };
  }

  function searchStops(query, limit) {
    var q = query.trim().toLowerCase();
    if (!q) return [];
    var hits = P.stopsAll.filter(function (stop) { return stop.name.toLowerCase().indexOf(q) >= 0; });
    hits.sort(function (a, b) { return a.name.length - b.name.length; });
    return hits.slice(0, limit || 8);
  }

  var cache = {};

  function planBetween(fromId, toId, done) {
    var key = fromId + '>' + toId;
    if (cache[key]) return done(cache[key]);
    fetch('/plan?fromId=' + fromId + '&toId=' + toId + '&time=08:00')
      .then(function (response) { return response.json(); })
      .then(function (data) { cache[key] = data; done(data); })
      .catch(function () { done({ error: 'The planner did not answer.' }); });
  }

  function routeDetail(routeId, done) {
    var key = 'route:' + routeId;
    if (cache[key]) return done(cache[key]);
    fetch('/route?id=' + encodeURIComponent(routeId))
      .then(function (response) { return response.json(); })
      .then(function (data) { cache[key] = data; done(data); })
      .catch(function () { done({ error: 'No route detail.' }); });
  }

  // ---------- map ----------

  var map = null;
  var mapInit = false;
  var mapBroken = false;

  function ensureMap() {
    if (map || mapBroken) return;
    try {
      if (!mapInit) {
        mapkit.init({
          authorizationCallback: function (done) {
            fetch('/token').then(function (r) { return r.json(); }).then(function (j) { done(j.token); });
          }
        });
        mapInit = true;
      }
      map = new mapkit.Map('map', {
        center: new mapkit.Coordinate(HOME.lat, HOME.lon),
        zoom: 12,
        showsCompass: false,
        showsScale: false
      });
      window.__map = map;
      map.addEventListener('single-tap', function (event) {
        var point = event.pointOnPage;
        if (!point || typeof map.convertPointOnPageToCoordinate !== 'function') return;
        var coordinate = map.convertPointOnPageToCoordinate(point);
        var stop = nearestStop(coordinate.latitude, coordinate.longitude);
        if (!stop) return;
        setDestination(stop);
      });
    } catch (error) {
      mapBroken = true;
    }
  }

  function setDestination(stop) {
    if (stop.id === state.from.id) {
      state.error = 'same-stop';
      state.to = null;
      state.journey = null;
      return render();
    }
    state.to = stop;
    state.journey = null;
    state.error = null;
    state.query = '';
    state.browsingStart = false;
    render();
    planBetween(state.from.id, stop.id, function (data) {
      if (!data || data.error || !data.journey) { state.error = 'no-route'; return render(); }
      state.journey = data;
      render();
    });
  }

  function addJourney(view, journey) {
    var rides = 0;
    journey.legs.forEach(function (leg) {
      var color = leg.type === 'ride' ? LINES[rides++ % LINES.length] : '#8b98a3';
      if (leg.path && leg.path.length > 1) view.paths.push({ points: leg.path, color: color, width: leg.type === 'ride' ? 5 : 3 });
      if (leg.type === 'ride' && leg.path && leg.path.length) {
        var first = leg.path[0];
        var last = leg.path[leg.path.length - 1];
        view.points.push({ lat: first.lat, lon: first.lon }, { lat: last.lat, lon: last.lon });
        view.pins.push({ lat: first.lat, lon: first.lon, cls: 'small' });
        view.pins.push({ lat: last.lat, lon: last.lon, cls: 'change' });
      }
    });
  }

  function mapView() {
    var view = { paths: [], pins: [], points: [], region: null, circle: null };
    var me = { lat: HOME.lat, lon: HOME.lon };
    view.pins.push({ lat: me.lat, lon: me.lon, cls: 'me' });
    view.points.push(me);
    view.circle = { lat: me.lat, lon: me.lon, radius: 420 };

    if (state.journey && state.journey.journey) {
      if (state.from) view.paths.push({ points: [me, { lat: state.from.lat, lon: state.from.lon }], color: '#9aa5ae', width: 3 });
      addJourney(view, state.journey.journey);
    } else {
      HOME.stops.forEach(function (stop) {
        view.pins.push({ lat: stop.lat, lon: stop.lon, cls: 'small' });
        view.points.push({ lat: stop.lat, lon: stop.lon });
      });
      if (state.from) {
        var boarding = { lat: state.from.lat, lon: state.from.lon };
        view.paths.push({ points: [me, boarding], color: '#7f8b96', width: 3 });
        view.pins.push({ lat: boarding.lat, lon: boarding.lon, cls: 'end' });
      }
      if (state.to) view.pins.push({ lat: state.to.lat, lon: state.to.lon, cls: 'end', label: state.to.name });
    }
    view.region = regionFor(view.points, 0.014);
    return view;
  }

  function regionFor(points, minSpan) {
    if (!points.length || typeof mapkit === 'undefined') return null;
    var lats = points.map(function (p) { return p.lat; });
    var lons = points.map(function (p) { return p.lon; });
    var minLat = Math.min.apply(null, lats);
    var maxLat = Math.max.apply(null, lats);
    var minLon = Math.min.apply(null, lons);
    var maxLon = Math.max.apply(null, lons);
    return new mapkit.CoordinateRegion(
      new mapkit.Coordinate((minLat + maxLat) / 2, (minLon + maxLon) / 2),
      new mapkit.CoordinateSpan(Math.max(maxLat - minLat, minSpan) * 1.6, Math.max(maxLon - minLon, minSpan) * 1.6)
    );
  }

  function fallbackMap(view) {
    var w = 640;
    var h = 900;
    var pts = view.points.length ? view.points : [{ lat: HOME.lat, lon: HOME.lon }];
    var lats = pts.map(function (p) { return p.lat; });
    var lons = pts.map(function (p) { return p.lon; });
    var cx = (Math.min.apply(null, lons) + Math.max.apply(null, lons)) / 2;
    var cy = (Math.min.apply(null, lats) + Math.max.apply(null, lats)) / 2;
    var dx = Math.max(Math.max.apply(null, lons) - Math.min.apply(null, lons), 0.02);
    var dy = Math.max(mercY(Math.max.apply(null, lats)) - mercY(Math.min.apply(null, lats)), 0.02);
    var s = Math.min(w / (dx * Math.PI / 180), h / dy) / 1.4;
    var pr = function (lon, lat) { return [w / 2 + (lon - cx) * Math.PI / 180 * s, h / 2 - (mercY(lat) - mercY(cy)) * s]; };
    var coast = P.coast.map(function (point) { var q = pr(point[0], point[1]); return q[0].toFixed(1) + ',' + q[1].toFixed(1); });
    var out = '<svg class="fallback" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="xMidYMid slice">';
    out += '<rect width="' + w + '" height="' + h + '" fill="#cfe0e6"/>';
    out += '<path d="M' + coast.join('L') + 'Z" fill="#eef0ea"/>';
    view.paths.forEach(function (line) {
      if (!line.points || line.points.length < 2) return;
      out += '<path d="M' + line.points.map(function (p) { var q = pr(p.lon, p.lat); return q[0].toFixed(1) + ',' + q[1].toFixed(1); }).join('L') +
        '" fill="none" stroke="' + line.color + '" stroke-width="' + line.width + '" stroke-linecap="round"/>';
    });
    view.pins.forEach(function (pin) {
      var q = pr(pin.lon, pin.lat);
      out += '<circle cx="' + q[0].toFixed(1) + '" cy="' + q[1].toFixed(1) + '" r="' + (pin.cls === 'me' ? 7 : 4) + '" fill="' + (pin.cls === 'me' ? '#2f6fed' : '#fff') +
        '" stroke="' + (pin.cls === 'me' ? '#fff' : '#0f766e') + '" stroke-width="2.5"/>';
    });
    return out + '</svg>';
  }

  function mercY(lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); }

  function renderMap() {
    if (!map) {
      mapEl.innerHTML = fallbackMap(mapView());
      return;
    }
    var view = mapView();
    map.removeOverlays(map.overlays.slice());
    map.removeAnnotations(map.annotations.slice());
    if (view.circle && typeof mapkit.CircleOverlay === 'function') {
      map.addOverlay(new mapkit.CircleOverlay(new mapkit.Coordinate(view.circle.lat, view.circle.lon), view.circle.radius,
        { style: new mapkit.Style({ strokeColor: 'rgba(15,118,110,.4)', lineWidth: 1, fillColor: 'rgba(15,118,110,.07)' }) }));
    }
    view.paths.forEach(function (line) {
      if (!line.points || line.points.length < 2) return;
      map.addOverlay(new mapkit.PolylineOverlay(
        line.points.map(function (p) { return new mapkit.Coordinate(p.lat, p.lon); }),
        { style: new mapkit.Style({ strokeColor: line.color, lineWidth: line.width, lineCap: 'round', lineJoin: 'round' }) }
      ));
    });
    view.pins.forEach(function (pin) {
      map.addAnnotation(new mapkit.Annotation(
        new mapkit.Coordinate(pin.lat, pin.lon),
        function () {
          var el = document.createElement('div');
          el.className = 'pin ' + (pin.cls || '');
          if (pin.label) {
            var label = document.createElement('div');
            label.className = 'pin-label';
            label.textContent = pin.label;
            el.appendChild(label);
          }
          return el;
        },
        { animates: false }
      ));
    });
    if (view.region) map.setRegionAnimated(view.region, false);
  }

  // ---------- sheet ----------

  function tripBox() {
    var from = state.from;
    var to = state.to;
    return '<div class="tripbox">' +
      '<button class="slot' + (state.picking === 'from' ? ' on' : '') + '" data-act="pick-from">' +
        '<span class="dot"></span>' +
        '<span style="flex:1"><b>' + esc(from.name) + '</b><small>' + from.minutes + ' min walk from you</small></span>' +
        '<span class="slot-change">change</span>' +
      '</button>' +
      '<label class="slot' + (state.picking === 'to' ? ' on' : '') + '">' +
        '<span class="dot end"></span>' +
        '<input id="q" type="search" placeholder="Any stop, or tap the map" value="' + esc(state.query || (to ? to.name : '')) + '" autocomplete="off">' +
        (to ? '<button class="slot-change" data-act="clear-to">clear</button>' : '<span class="slot-change">on the map</span>') +
      '</label>' +
      '</div>';
  }

  function sameStopNote() {
    return state.error === 'same-stop' ? '<div class="note"><strong>That is where you are starting.</strong> Pick a stop further away, or change your start.</div>' : '';
  }

  function nearList() {
    var rows = HOME.stops.map(function (stop) {
      return '<button class="row' + (state.from.id === stop.id ? ' on' : '') + '" data-act="set-from" data-val="' + stop.id + '">' +
        '<span class="walkbadge">' + stop.minutes + '<small>min</small></span>' +
        '<span><span class="name">' + esc(stop.name) + '</span><span class="meta">' + stop.metres + ' m · ' + plural(stop.routes, 'route', 'routes') + '</span></span>' +
        '<span class="right">' + (state.from.id === stop.id ? 'start' : '') + '</span></button>';
    }).join('');
    return sameStopNote() + '<div class="label">Start from <em>walk times from you</em></div>' + rows +
      '<div class="note">Tap the map to drop a destination, or type a stop name above. Every route serves its own destinations; you can pick any stop in Barbados.</div>';
  }

  function matches() {
    var hits = searchStops(state.query, 8);
    if (!hits.length) return '<div class="label">No stop called that</div><div class="note">Try part of the name, for example "Oistins" or "Speightstown".</div>';
    return '<div class="label">' + plural(hits.length, 'stop', 'stops') + ' <em>tap to plan</em></div>' +
      hits.map(function (stop) {
        return '<button class="row" data-act="set-to" data-val="' + stop.id + '">' +
          '<span class="tag">' + stop.numbers.length + '</span>' +
          '<span><span class="name">' + esc(stop.name) + '</span><span class="meta">' + esc(stop.parish) + ' · ' + plural(stop.numbers.length, 'route', 'routes') + '</span></span>' +
          '<span class="right"></span></button>';
      }).join('');
  }

  function journeySheet() {
    if (state.error === 'no-route') {
      return '<div class="empty" style="margin-top:16px"><b>No bus route</b>Nothing connects ' + esc(state.from.name) + ' and ' + esc(state.to.name) +
        ' in the published data.</div><button class="link" data-act="clear-to">Pick another destination</button>';
    }
    var data = state.journey;
    if (!data) return '<div class="label">Planning</div>';
    var journey = data.journey;
    var rides = journey.legs.filter(function (leg) { return leg.type === 'ride'; });
    var rideIndex = 0;
    var access = state.from.minutes ? '<div class="leg"><span class="bar walk"></span><div>' +
      '<div class="leg-top"><b>Walk ' + state.from.minutes + ' min</b><span>' + state.from.metres + ' m</span></div>' +
      '<div class="leg-main">To ' + esc(state.from.name) + '</div></div></div>' : '';
    var body = journey.legs.map(function (leg) {
      if (leg.type === 'walk') {
        return '<div class="leg"><span class="bar walk"></span><div>' +
          '<div class="leg-top"><b>Walk ' + leg.minutes + ' min</b><span>' + leg.metres + ' m</span></div>' +
          '<div class="leg-main">' + esc(leg.from) + ' → ' + esc(leg.to) + '</div></div></div>';
      }
      var color = LINES[rideIndex++ % LINES.length];
      return '<div class="leg"><span class="bar" style="--c:' + color + '"></span><div>' +
        '<div class="leg-top"><b>' + esc(leg.route_number) + '</b><span>' + every(leg.headway) + '</span></div>' +
        '<div class="leg-main">' + esc(leg.from) + ' → <b>' + esc(leg.to) + '</b></div>' +
        '<div class="leg-when">' + leg.depart + ' → ' + leg.arrive + ' · ' + leg.minutes + ' min ride</div>' +
        '<button class="link" data-act="open-route" data-val="' + esc(leg.route_id) + '">See the whole route</button></div></div>';
    }).join('');
    var change = rides.length > 1 ? '<div class="change"><i></i>Change at ' + esc(rides[0].to) + '</div>' : '';
    var walks = journey.legs.filter(function (l) { return l.type === 'walk'; }).length + (state.from.minutes ? 1 : 0);
    return '<div class="journey-total"><b>' + span(journey.minutes + state.from.minutes) + '</b><span>door to door · ' +
      plural(rides.length, 'ride', 'rides') + ' · ' + plural(walks, 'walk', 'walks') + '</span></div>' + access + body + change;
  }

  function routeSheet() {
    var route = state.route;
    if (!route || route.error) return '<div class="label">Loading route</div>';
    var stops = route.stops.map(function (stop, index) {
      var terminal = index === 0 || index === route.stops.length - 1;
      return '<div class="row" style="grid-template-columns:16px 1fr auto">' +
        '<span class="dot" style="background:' + (terminal ? '#0f766e' : '#fff') + ';border:2px solid #0f766e;width:12px;height:12px"></span>' +
        '<span class="name">' + esc(stop.name) + '</span><span class="right mono">+' + stop.offset + '</span></div>';
    }).join('');
    return '<div class="label">Route ' + esc(route.number) + ' <em>' + every(route.headway) + '</em></div>' +
      '<div class="sheet-sub" style="margin-bottom:10px">' + esc(route.from) + ' → ' + esc(route.to) + ' · ' + plural(route.stops.length, 'stop', 'stops') + '</div>' +
      stops + '<button class="link" data-act="close-route">Back to the trip</button>';
  }

  function sheetBody() {
    if (state.route) return routeSheet();
    if (state.browsingStart) return nearList();
    if (state.query) return matches();
    if (state.to) return journeySheet();
    return nearList();
  }

  function render() {
    document.getElementById('chrome').innerHTML = '<div class="brand">BBBR <span>bus routes</span></div>';
    sheet.className = 'sheet';
    sheet.innerHTML =
      '<div class="sheet-head"><div class="grab"></div>' + tripBox() + '</div>' +
      '<div class="sheet-body">' + sheetBody() + '</div>';
    renderMap();
    var input = document.getElementById('q');
    if (input && document.activeElement !== input) {
      input.addEventListener('input', function () {
        state.query = input.value;
        state.route = null;
        var body = document.querySelector('.sheet-body');
        if (body) body.innerHTML = sheetBody();
      });
    }
  }

  function chooseFrom(stopId) {
    var home = null;
    HOME.stops.forEach(function (stop) { if (stop.id === stopId) home = stop; });
    if (!home) return;
    state.from = home;
    state.journey = null;
    state.error = null;
    state.browsingStart = false;
    state.picking = 'to';
    render();
    if (state.to) {
      planBetween(home.id, state.to.id, function (data) {
        if (!data || data.error || !data.journey) { state.error = 'no-route'; return render(); }
        state.journey = data;
        render();
      });
    }
  }

  function chooseTo(stopId) {
    var stop = stopById(stopId);
    if (!stop) return;
    setDestination({ id: stop.id, name: stop.name, lat: stop.lat, lon: stop.lon, metres: 0, minutes: 0 });
  }

  document.addEventListener('click', function (event) {
    var target = event.target.closest('[data-act]');
    if (!target) return;
    var act = target.getAttribute('data-act');
    var val = target.getAttribute('data-val');
    if (act === 'set-from') chooseFrom(Number(val));
    else if (act === 'set-to') chooseTo(Number(val));
    else if (act === 'clear-to') { state.to = null; state.journey = null; state.error = null; state.query = ''; state.route = null; state.browsingStart = false; state.picking = 'to'; render(); }
    else if (act === 'pick-from') { state.browsingStart = true; state.picking = 'from'; state.query = ''; state.route = null; render(); }
    else if (act === 'open-route') {
      state.route = null;
      render();
      routeDetail(val, function (data) { state.route = data; render(); });
    }
    else if (act === 'close-route') { state.route = null; render(); }
    else if (act === 'reset') { state.to = null; state.journey = null; state.error = null; state.query = ''; state.route = null; render(); }
  });

  app.innerHTML = '<div id="map"></div><div id="chrome"></div><div id="sheet"></div>';
  chrome = document.getElementById('chrome');
  sheet = document.getElementById('sheet');
  mapEl = document.getElementById('map');

  state.from = HOME.stops[0];
  ensureMap();
  render();
  setTimeout(function () { if (!map) { mapBroken = true; render(); } }, 2500);
})();
