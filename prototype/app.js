(function () {
  'use strict';

  var P = window.PROTO;
  var HOME = P.home;
  var LINES = ['#0f766e', '#c0392b', '#2f6fed', '#a3541f'];
  var WALK_KMH = 4.8;

  var app = document.getElementById('app');
  var bar = document.getElementById('bar');
  var chrome, sheet, mapEl;

  var state = { variant: 'd' };
  var V = {
    d: { step: 'near', stopId: null, dest: null, journey: null, query: '', route: null },
    e: { from: { id: HOME.stops[0].id, name: 'My location', lat: HOME.lat, lon: HOME.lon }, to: null, armed: 'to', journey: null },
    f: { open: null, journey: null, key: null }
  };

  // ---------- format ----------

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
    return best ? { stop: best, metres: Math.round(bestMetres), minutes: walkMin(bestMetres) } : null;
  }

  function searchStops(query, limit) {
    var q = query.trim().toLowerCase();
    if (!q) return [];
    var hits = P.stopsAll.filter(function (stop) { return stop.name.toLowerCase().indexOf(q) >= 0; });
    hits.sort(function (a, b) { return a.name.length - b.name.length; });
    return hits.slice(0, limit || 8);
  }

  // ---------- data requests ----------

  var cache = {};

  function request(url) {
    return fetch(url).then(function (response) { return response.json(); });
  }

  function planBetween(fromId, toId, done) {
    var key = fromId + '>' + toId;
    if (cache[key]) return done(cache[key]);
    request('/plan?fromId=' + fromId + '&toId=' + toId + '&time=08:00').then(function (data) {
      cache[key] = data;
      done(data);
    }).catch(function () { done({ error: 'The planner did not answer.' }); });
  }

  function routeDetail(routeId, done) {
    var key = 'route:' + routeId;
    if (cache[key]) return done(cache[key]);
    request('/route?id=' + encodeURIComponent(routeId)).then(function (data) {
      cache[key] = data;
      done(data);
    }).catch(function () { done({ error: 'No route detail.' }); });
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
        showsScale: false,
        showsUserLocationControl: false
      });
      window.__map = map;
      map.addEventListener('single-tap', function (event) {
        if (state.variant !== 'e') return;
        var point = event.pointOnPage;
        if (!point || typeof map.convertPointOnPageToCoordinate !== 'function') return;
        var coordinate = map.convertPointOnPageToCoordinate(point);
        mapTapped(coordinate.latitude, coordinate.longitude);
      });
    } catch (error) {
      mapBroken = true;
    }
  }

  function coastPath(pr) {
    var points = P.coast.map(function (point) { return pr(point[0], point[1]); });
    return 'M' + points.map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join('L') + 'Z';
  }

  function mercY(lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); }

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
    var out = '<svg class="fallback" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="xMidYMid slice">';
    out += '<rect width="' + w + '" height="' + h + '" fill="#cfe0e6"/>';
    out += '<path d="' + coastPath(pr) + '" fill="#eef0ea"/>';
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

  function mapView() {
    var view = { paths: [], pins: [], points: [], region: null, circle: null };
    var me = { lat: HOME.lat, lon: HOME.lon };
    var d = V.d;
    var e = V.e;
    var f = V.f;

    if (state.variant === 'd') {
      view.pins.push({ lat: me.lat, lon: me.lon, cls: 'me' });
      view.points.push(me);
      if (d.step === 'near' || d.step === 'search') {
        HOME.stops.forEach(function (stop) {
          view.pins.push({ lat: stop.lat, lon: stop.lon, cls: 'small' });
          view.points.push({ lat: stop.lat, lon: stop.lon });
        });
        view.points.forEach(function (p) { view.points = view.points; });
        view.circle = { lat: me.lat, lon: me.lon, radius: 400 };
        if (HOME.stops.length) {
          var close = HOME.stops[0];
          view.paths.push({ points: [me, { lat: close.lat, lon: close.lon }], color: '#7f8b96', width: 3 });
        }
      }
      if (d.step === 'stop' && d.stopId) {
        var stop = stopById(d.stopId);
        view.pins.push({ lat: stop.lat, lon: stop.lon, cls: 'end' });
        view.points.push({ lat: stop.lat, lon: stop.lon });
      }
      if (d.journey && d.journey.journey) addJourney(view, d.journey.journey);
      if (d.step === 'route' && d.route) {
        d.route.stops.forEach(function (s) {
          view.points.push({ lat: s.lat, lon: s.lon });
          view.pins.push({ lat: s.lat, lon: s.lon, cls: 'small' });
        });
        view.paths.push({ points: d.route.stops, color: LINES[0], width: 4 });
      }
    }

    if (state.variant === 'e') {
      view.pins.push({ lat: e.from.lat, lon: e.from.lon, cls: 'me' });
      view.points.push(e.from);
      view.circle = { lat: e.from.lat, lon: e.from.lon, radius: 400 };
      if (e.to) {
        view.pins.push({ lat: e.to.lat, lon: e.to.lon, cls: 'end', label: e.to.name });
        view.points.push(e.to);
      }
      if (e.journey && e.journey.journey) addJourney(view, e.journey.journey);
    }

    if (state.variant === 'f') {
      view.pins.push({ lat: me.lat, lon: me.lon, cls: 'me' });
      view.points.push(me);
      HOME.stops.forEach(function (stop) {
        view.pins.push({ lat: stop.lat, lon: stop.lon, cls: 'small' });
        view.points.push({ lat: stop.lat, lon: stop.lon });
      });
      view.circle = { lat: me.lat, lon: me.lon, radius: 800 };
      if (f.journey && f.journey.journey) addJourney(view, f.journey.journey);
    }

    view.region = regionFor(view.points, state.variant === 'd' && d.step === 'near' ? 0.012 : 0.02);
    return view;
  }

  function addJourney(view, journey) {
    var rides = 0;
    journey.legs.forEach(function (leg, index) {
      var color = leg.type === 'ride' ? LINES[rides++ % LINES.length] : '#8b98a3';
      if (leg.path && leg.path.length > 1) {
        view.paths.push({ points: leg.path, color: color, width: leg.type === 'ride' ? 5 : 3 });
      }
      if (leg.type === 'ride' && leg.path && leg.path.length) {
        var first = leg.path[0];
        var last = leg.path[leg.path.length - 1];
        view.points.push({ lat: first.lat, lon: first.lon }, { lat: last.lat, lon: last.lon });
        view.pins.push({ lat: first.lat, lon: first.lon, cls: 'small' });
        view.pins.push({ lat: last.lat, lon: last.lon, cls: 'change' });
      }
    });
  }

  function regionFor(points, minSpan) {
    if (!points.length || typeof mapkit === 'undefined') return null;
    var lats = points.map(function (p) { return p.lat; });
    var lons = points.map(function (p) { return p.lon; });
    var minLat = Math.min.apply(null, lats);
    var maxLat = Math.max.apply(null, lats);
    var minLon = Math.min.apply(null, lons);
    var maxLon = Math.max.apply(null, lons);
    var spanLat = Math.max(maxLat - minLat, minSpan || 0.02) * 1.5;
    var spanLon = Math.max(maxLon - minLon, minSpan || 0.02) * 1.5;
    return new mapkit.CoordinateRegion(
      new mapkit.Coordinate((minLat + maxLat) / 2, (minLon + maxLon) / 2),
      new mapkit.CoordinateSpan(spanLat, spanLon)
    );
  }

  function renderMap() {
    if (!map) {
      mapEl.innerHTML = fallbackMap(mapView());
      return;
    }
    if (mapEl.firstChild && mapEl.firstChild.className === 'fallback') mapEl.innerHTML = '';
    var view = mapView();
    map.removeOverlays(map.overlays.slice());
    map.removeAnnotations(map.annotations.slice());

    if (view.circle && typeof mapkit.CircleOverlay === 'function') {
      map.addOverlay(new mapkit.CircleOverlay(new mapkit.Coordinate(view.circle.lat, view.circle.lon), view.circle.radius,
        { style: new mapkit.Style({ strokeColor: 'rgba(15,118,110,.45)', lineWidth: 1, fillColor: 'rgba(15,118,110,.08)' }) }));
    }

    view.paths.forEach(function (line) {
      if (!line.points || line.points.length < 2) return;
      map.addOverlay(new mapkit.PolylineOverlay(
        line.points.map(function (p) { return new mapkit.Coordinate(p.lat, p.lon); }),
        { style: new mapkit.Style({ strokeColor: line.color, lineWidth: line.width, lineCap: 'round', lineJoin: 'round', strokeOpacity: line.width < 4 ? 0.8 : 1 }) }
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

  function mapTapped(lat, lon) {
    var near = nearestStop(lat, lon);
    if (!near) return;
    var e = V.e;
    if (e.armed === 'to') {
      e.to = { id: near.stop.id, name: near.stop.name, lat: near.stop.lat, lon: near.stop.lon, metres: near.metres, minutes: near.minutes };
    } else if (e.armed === 'from') {
      e.from = { id: near.stop.id, name: near.stop.name, lat: near.stop.lat, lon: near.stop.lon, metres: near.metres, minutes: near.minutes };
    } else {
      return;
    }
    e.armed = null;
    e.journey = null;
    render();
  }

  // ---------- variant D ----------

  function dNear() {
    var stops = HOME.stops;
    var rows = stops.map(function (stop) {
      return '<button class="row" data-act="d-stop" data-val="' + stop.id + '">' +
        '<span class="walkbadge">' + stop.minutes + '<small>min</small></span>' +
        '<span><span class="name">' + esc(stop.name) + '</span><span class="meta">' + stop.metres + ' m · ' + plural(stop.routes, 'route', 'routes') + '</span></span>' +
        '<span class="right">' + (stop.options.length ? stop.options.length + ' destinations' : '') + '</span></button>';
    }).join('');
    return '<div class="sheet-head"><div class="grab"></div><h1 class="sheet-title">You are here</h1>' +
      '<p class="sheet-sub">' + esc(HOME.label) + ' · ' + plural(stops.length, 'stop', 'stops') + ' within ' + Math.max.apply(null, stops.map(function (s) { return s.minutes; })) + ' min walk</p></div>' +
      '<div class="sheet-body"><div class="label">Closest stops <em>tap one</em></div>' + rows + '</div>' +
      '<div class="sheet-foot"><button class="pill-btn" style="width:100%;padding:12px" data-act="d-search">Where do you want to go?</button></div>';
  }

  function dStop() {
    var stop = stopById(V.d.stopId);
    var rows = V.d.options.map(function (option) {
      return '<button class="row" data-act="d-plan" data-val="' + option.route_id + '|' + option.end.id + '">' +
        '<span class="tag">' + esc(option.number) + '</span>' +
        '<span><span class="name">' + esc(option.end.name) + '</span><span class="meta">' + option.minutes + ' min ride</span></span>' +
        '<span class="right"><span class="freq">' + every(option.headway) + '</span></span></button>';
    }).join('');
    return '<div class="sheet-head"><div class="grab"></div>' +
      '<button class="link" data-act="d-near">All stops</button>' +
      '<h1 class="sheet-title">' + esc(stop.name) + '</h1>' +
      '<p class="sheet-sub">' + plural(V.d.stopMeta.minutes, 'min', 'min') + ' walk · ' + plural(stop.numbers.length, 'route', 'routes') + ' · pick a destination</p></div>' +
      '<div class="sheet-body"><div class="label">Direct from here</div>' + rows + '</div>';
  }

  function dJourney() {
    var data = V.d.journey;
    if (!data || data.error || !data.journey) {
      return '<div class="sheet-head"><div class="grab"></div><h1 class="sheet-title">No route</h1>' +
        '<p class="sheet-sub">Nothing connects these two stops without a car.</p></div>' +
        '<div class="sheet-body"><div class="empty"><b>No bus route found</b>The two stops are not connected in the published data.</div></div>' +
        '<div class="sheet-foot"><button class="pill-btn" style="width:100%" data-act="d-near">Back to nearby stops</button></div>';
    }
    var journey = data.journey;
    var rides = journey.legs.filter(function (leg) { return leg.type === 'ride'; });
    var rideIndex = 0;
    var body = journey.legs.map(function (leg, index) {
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
        '<button class="link" data-act="d-route" data-val="' + esc(leg.route_id) + '">See the whole route</button></div></div>';
    }).join('');
    var changes = rides.length > 1 ? '<div class="change"><i></i>Change at ' + esc(rides[0].to) + '</div>' : '';
    return '<div class="sheet-head"><div class="grab"></div>' +
      '<button class="link" data-act="d-near">All stops</button>' +
      '<h1 class="sheet-title">To ' + esc(V.d.destName) + '</h1>' +
      '<p class="sheet-sub">From ' + esc(stopById(V.d.stopId).name) + ' · Mon–Fri 08:00</p></div>' +
      '<div class="sheet-body">' +
      '<div class="journey-total"><b>' + span(journey.minutes) + '</b><span>' + plural(rides.length, 'ride', 'rides') + ' · ' + journey.legs.filter(function (l) { return l.type === 'walk'; }).length + ' walks</span></div>' +
      body + changes + '</div>' +
      '<div class="sheet-foot"><button class="pill-btn" style="width:100%;padding:12px" data-act="d-near">Plan another trip</button></div>';
  }

  function dSearch() {
    return '<div class="sheet-head"><div class="grab"></div><h1 class="sheet-title">Where to?</h1>' +
      '<div class="searchbox" style="margin-top:10px"><input id="q" type="search" placeholder="Stop name" value="' + esc(V.d.query) + '" autocomplete="off"><button class="link" data-act="d-clear">clear</button></div></div>' +
      '<div class="sheet-body">' + dSearchBody() + '</div>' +
      '<div class="sheet-foot"><button class="pill-btn" style="width:100%;padding:12px" data-act="d-near">Back to nearby stops</button></div>';
  }

  function dRoute() {
    var route = V.d.route;
    if (!route) return '<div class="sheet-head"><div class="grab"></div><h1 class="sheet-title">Route</h1></div><div class="sheet-body"><p class="sheet-sub">Loading…</p></div>';
    var stops = route.stops.map(function (stop, index) {
      return '<div class="row" style="grid-template-columns:18px 1fr auto">' +
        '<span class="dot" style="background:' + (index === 0 || index === route.stops.length - 1 ? '#0f766e' : '#fff') + ';border:2px solid #0f766e;width:12px;height:12px"></span>' +
        '<span class="name">' + esc(stop.name) + '</span><span class="right mono">+' + stop.offset + '</span></div>';
    }).join('');
    return '<div class="sheet-head"><div class="grab"></div>' +
      '<button class="link" data-act="d-back">Back to the trip</button>' +
      '<h1 class="sheet-title">Route ' + esc(route.number) + '</h1>' +
      '<p class="sheet-sub">' + esc(route.from) + ' → ' + esc(route.to) + ' · ' + plural(route.stops.length, 'stop', 'stops') + ' · ' + every(route.headway) + '</p></div>' +
      '<div class="sheet-body"><div class="label">Stops <em>minutes from the start</em></div>' + stops + '</div>';
  }

  // ---------- variant E ----------

  function eChrome() {
    var e = V.e;
    var from = e.from.name === 'My location' ? 'My location · nearest stop ' + HOME.stops[0].name : e.from.name + ' · ' + e.from.minutes + ' min walk';
    var to = e.to ? e.to.name + ' · ' + e.to.minutes + ' min walk' : 'Tap the map';
    return '<div class="pinbar">' +
      '<button class="field' + (e.armed === 'from' ? ' armed' : '') + '" data-act="e-arm" data-val="from"><span class="dot"></span><span><b>From</b><small>' + esc(from) + '</small></span></button>' +
      '<button class="field' + (e.armed === 'to' ? ' armed' : '') + '" data-act="e-arm" data-val="to"><span class="dot end"></span><span><b>To</b><small>' + esc(to) + '</small></span></button>' +
      '</div>';
  }

  function eSheet() {
    if (!V.e.journey) {
      return '<div class="sheet-head"><div class="grab"></div><h1 class="sheet-title">Where are you going?</h1>' +
        '<p class="sheet-sub">Tap the map to drop a destination pin. It snaps to the nearest stop we know.</p></div>' +
        '<div class="sheet-body"><div class="label">Near you</div>' + HOME.stops.map(function (stop) {
          return '<div class="row"><span class="walkbadge">' + stop.minutes + '<small>min</small></span><span><span class="name">' + esc(stop.name) + '</span>' +
            '<span class="meta">' + plural(stop.routes, 'route', 'routes') + '</span></span><span class="right"></span></div>';
        }).join('') + '</div>' +
        '<div class="sheet-foot"><button class="pill-btn" style="width:100%;padding:12px" data-act="e-plan"' + (V.e.to ? '' : ' disabled') + '>' +
        (V.e.to ? 'Plan to ' + esc(V.e.to.name) : 'Set a destination on the map') + '</button></div>';
    }
    var data = V.e.journey;
    if (!data.journey) {
      return '<div class="sheet-head"><div class="grab"></div><h1 class="sheet-title">No route</h1><p class="sheet-sub">' +
        esc(V.e.from.name) + ' → ' + esc(V.e.to.name) + '</p></div>' +
        '<div class="sheet-body"><div class="empty"><b>No bus route found</b>These two stops are not connected in the published data.</div></div>' +
        '<div class="sheet-foot"><button class="pill-btn" style="width:100%" data-act="e-reset">Start again</button></div>';
    }
    var journey = data.journey;
    var rides = journey.legs.filter(function (leg) { return leg.type === 'ride'; });
    var rideIndex = 0;
    return '<div class="sheet-head"><div class="grab"></div>' +
      '<h1 class="sheet-title">' + esc(V.e.from.name) + ' → ' + esc(V.e.to.name) + '</h1>' +
      '<p class="sheet-sub">' + plural(rides.length, 'ride', 'rides') + ' · ' + (rides.length > 1 ? 'change at ' + esc(rides[0].to) : 'no change') + '</p></div>' +
      '<div class="sheet-body">' +
      '<div class="journey-total"><b>' + span(journey.minutes) + '</b><span>door to door, walking included</span></div>' +
      journey.legs.map(function (leg) {
        if (leg.type === 'walk') return '<div class="leg"><span class="bar walk"></span><div><div class="leg-top"><b>Walk ' + leg.minutes + ' min</b><span>' + leg.metres + ' m</span></div><div class="leg-main">' + esc(leg.from) + ' → ' + esc(leg.to) + '</div></div></div>';
        return '<div class="leg"><span class="bar" style="--c:' + LINES[rideIndex++ % LINES.length] + '"></span><div>' +
          '<div class="leg-top"><b>' + esc(leg.route_number) + '</b><span>' + every(leg.headway) + '</span></div>' +
          '<div class="leg-main">' + esc(leg.from) + ' → <b>' + esc(leg.to) + '</b></div>' +
          '<div class="leg-when">' + leg.depart + ' → ' + leg.arrive + ' · ' + leg.minutes + ' min</div></div></div>';
      }).join('') + '</div>' +
      '<div class="sheet-foot"><button class="pill-btn" style="width:100%;padding:12px" data-act="e-reset">New trip</button></div>';
  }

  // ---------- variant F ----------

  function fGroups() {
    var f = V.f;
    return HOME.stops.map(function (stop) {
      var rows = stop.options.map(function (option) {
        var key = stop.id + '|' + option.route_id + '|' + option.end.id;
        var open = f.key === key;
        var body = '';
        if (open && f.journey) {
          if (!f.journey.journey) {
            body = '<div class="empty"><b>No through service</b>This route does not connect all the way here.</div>';
          } else {
            var journey = f.journey.journey;
            body = '<div style="padding:6px 0 10px 63px">' + journey.legs.map(function (leg) {
              return '<div class="leg" style="padding:6px 0"><span class="bar' + (leg.type === 'walk' ? ' walk' : '') + '" style="--c:' + LINES[0] + '"></span><div>' +
                '<div class="leg-top"><b>' + (leg.type === 'walk' ? 'Walk ' + leg.minutes + ' min' : esc(leg.route_number)) + '</b><span>' + (leg.type === 'walk' ? leg.metres + ' m' : every(leg.headway)) + '</span></div>' +
                '<div class="leg-main">' + esc(leg.from) + ' → ' + esc(leg.to) + '</div></div></div>';
            }).join('') +
            '<div class="meta" style="margin-top:6px">' + span(journey.minutes) + ' total · leaves ' + journey.depart + ' · ' + plural(journey.rides, 'ride', 'rides') + '</div></div>';
          }
        }
        return '<button class="row' + (open ? ' on' : '') + '" data-act="f-open" data-val="' + key + '">' +
          '<span class="tag">' + esc(option.number) + '</span>' +
          '<span><span class="name">' + esc(option.end.name) + '</span><span class="meta">' + option.minutes + ' min ride</span></span>' +
          '<span class="right"><span class="freq">' + every(option.headway) + '</span></span></button>' + body;
      }).join('');
      return '<div class="group"><div class="group-head"><b>' + esc(stop.name) + '</b><span>' + stop.minutes + ' min walk · ' + plural(stop.routes, 'route', 'routes') + '</span></div>' + rows + '</div>';
    }).join('');
  }

  function fPanel() {
    return '<div class="panel-head"><h1 class="sheet-title">What you can reach</h1>' +
      '<p class="sheet-sub">' + esc(HOME.label) + ' · straight there, no changes</p></div>' +
      '<div class="panel-body">' + fGroups() + '</div>';
  }

  // ---------- shell ----------

  function chromeHTML() {
    var right = '';
    if (state.variant === 'e') return eChrome();
    if (state.variant === 'd') {
      if (V.d.step === 'search') right = '<button class="pill-btn" data-act="d-near">Close</button>';
    }
    if (state.variant === 'f' && V.f.journey) right = '<button class="pill-btn" data-act="f-clear">Clear</button>';
    return '<div class="brand">BBBR <span>bus routes</span></div><div class="chrome-right">' + right + '</div>';
  }

  function sheetHTML() {
    if (state.variant === 'f') return fPanel();
    if (state.variant === 'e') return eSheet();
    if (V.d.step === 'stop') return dStop();
    if (V.d.step === 'journey') return dJourney();
    if (V.d.step === 'search') return dSearch();
    if (V.d.step === 'route') return dRoute();
    return dNear();
  }

  function render() {
    document.body.setAttribute('data-variant', state.variant);
    chrome = document.getElementById('chrome');
    sheet = document.getElementById('sheet');
    mapEl = document.getElementById('map');
    chrome.innerHTML = chromeHTML();
    sheet.className = state.variant === 'f' ? 'panel' : 'sheet';
    sheet.innerHTML = sheetHTML();
    var label = document.getElementById('label');
    if (label) label.textContent = state.variant.toUpperCase() + ' — ' + { d: 'nearby → destination', e: 'two pins', f: 'what you can reach' }[state.variant];
    Array.prototype.forEach.call(bar.querySelectorAll('a'), function (a) {
      a.classList.toggle('on', a.getAttribute('data-val') === state.variant);
    });
    renderMap();
    var input = document.getElementById('q');
    if (input) {
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
      input.addEventListener('input', function () {
        V.d.query = input.value;
        var body = document.querySelector('.sheet-body');
        if (body) body.innerHTML = dSearchBody();
      });
    }
  }

  function openStop(stopId) {
    var stop = stopById(stopId);
    var near = nearestStop(stop.lat, stop.lon);
    V.d.stopId = stopId;
    V.d.stopMeta = { minutes: near ? Math.max(1, Math.round(haversine(HOME.lat, HOME.lon, stop.lat, stop.lon) / 1000 / WALK_KMH * 60)) : 0 };
    V.d.options = [];
    V.d.step = 'stop';
    V.d.journey = null;
    HOME.stops.forEach(function (homeStop) {
      if (homeStop.id === stopId) V.d.options = homeStop.options;
    });
    if (!V.d.options.length) {
      request('/stop?id=' + stopId).then(function (data) {
        V.d.options = data.options || [];
        render();
      });
    }
    render();
  }

  function dGo(stopId) {
    var nearest = null;
    var best = Infinity;
    HOME.stops.forEach(function (stop) {
      var metres = haversine(stop.lat, stop.lon, stopById(stopId).lat, stopById(stopId).lon);
      if (metres < best) { best = metres; nearest = stop; }
    });
    V.d.stopId = nearest.id;
    V.d.destName = stopById(stopId).name;
    V.d.destId = stopId;
    V.d.step = 'journey';
    V.d.journey = null;
    render();
    planBetween(nearest.id, stopId, function (data) {
      V.d.journey = data;
      render();
    });
  }

  function planTo(routeId, endId) {
    V.d.destId = endId;
    V.d.destName = stopById(endId) ? stopById(endId).name : 'destination';
    V.d.step = 'journey';
    V.d.journey = null;
    render();
    planBetween(V.d.stopId, endId, function (data) {
      V.d.journey = data;
      render();
    });
  }

  function dSearchBody() {
    var hits = searchStops(V.d.query, 10);
    return '<div class="label">' + (V.d.query ? plural(hits.length, 'match', 'matches') : 'Type a stop name') + '</div>' +
      hits.map(function (stop) {
        return '<button class="row" data-act="d-go" data-val="' + stop.id + '">' +
          '<span class="tag">' + stop.numbers.length + '</span>' +
          '<span><span class="name">' + esc(stop.name) + '</span><span class="meta">' + esc(stop.parish) + ' · ' + plural(stop.numbers.length, 'route', 'routes') + '</span></span>' +
          '<span class="right"></span></button>';
      }).join('');
  }

  document.addEventListener('click', function (event) {
    var target = event.target.closest('[data-act]');
    if (!target) return;
    var act = target.getAttribute('data-act');
    var val = target.getAttribute('data-val');
    var e = V.e;

    if (act === 'd-stop') openStop(Number(val));
    else if (act === 'd-near') { V.d.step = 'near'; V.d.journey = null; render(); }
    else if (act === 'd-search') { V.d.step = 'search'; V.d.query = ''; render(); }
    else if (act === 'd-clear') { V.d.query = ''; render(); }
    else if (act === 'd-go') { dGo(Number(val)); }
    else if (act === 'd-plan') { var parts = val.split('|'); planTo(parts[0], Number(parts[1])); }
    else if (act === 'd-route') {
      V.d.route = null;
      V.d.step = 'route';
      render();
      routeDetail(val, function (data) { V.d.route = data; render(); });
    }
    else if (act === 'd-back') { V.d.step = 'journey'; render(); }
    else if (act === 'e-arm') { e.armed = val; render(); }
    else if (act === 'e-plan') {
      if (!e.to) return;
      e.journey = null;
      planBetween(e.from.id || HOME.stops[0].id, e.to.id, function (data) { e.journey = data; render(); });
    }
    else if (act === 'e-reset') { e.to = null; e.journey = null; e.armed = 'to'; render(); }
    else if (act === 'f-open') {
      V.f.key = V.f.key === val ? null : val;
      V.f.journey = null;
      render();
      if (V.f.key) {
        var bits = val.split('|');
        planBetween(Number(bits[0]), Number(bits[2]), function (data) { V.f.journey = data; render(); });
      }
    }
    else if (act === 'f-clear') { V.f.key = null; V.f.journey = null; render(); }
    else if (act === 'switch') { state.variant = val; render(); }
    else return;
  });

  document.addEventListener('keydown', function (event) {
    var t = event.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    var keys = ['d', 'e', 'f'];
    var index = keys.indexOf(state.variant) + (event.key === 'ArrowRight' ? 1 : -1);
    state.variant = keys[(index + keys.length) % keys.length];
    render();
  });

  document.getElementById('prev').addEventListener('click', function () { cycle(-1); });
  document.getElementById('next').addEventListener('click', function () { cycle(1); });

  function cycle(step) {
    var keys = ['d', 'e', 'f'];
    state.variant = keys[(keys.indexOf(state.variant) + step + keys.length) % keys.length];
    render();
  }

  // ---------- boot ----------

  app.innerHTML = '<div id="map"></div><div id="chrome"></div><div id="sheet"></div>';
  chrome = document.getElementById('chrome');
  sheet = document.getElementById('sheet');
  mapEl = document.getElementById('map');

  ensureMap();
  render();
  setTimeout(function () { if (!map) { mapBroken = true; render(); } }, 2500);
})();
