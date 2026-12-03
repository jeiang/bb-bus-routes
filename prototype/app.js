(function () {
  'use strict';

  var P = window.PROTO;
  var COAST = P.coast;
  var SOURCE = { transportboard: 'Transport Board', transit246: 'Transit246' };
  var DAYS = [['weekday', 'Mon-Fri'], ['saturday', 'Saturday'], ['sunday', 'Sunday']];
  var COLORS = ['#2d6cdf', '#e4572e', '#1f9d55'];
  var MOCK_NOW = 480;

  var app = document.getElementById('app');
  var bar = document.getElementById('bar');
  var state = read();

  function read() {
    var q = new URLSearchParams(location.search);
    var r = {
      variant: (q.get('variant') || 'a').toLowerCase(),
      screen: q.get('screen') || 'route',
      route: Number(q.get('r') || 0),
      stop: Number(q.get('s') || 0),
      plan: Number(q.get('p') || 0),
      day: q.get('day') || 'weekday',
      opt: Number(q.get('o') || 0)
    };
    if ('abc'.indexOf(r.variant) < 0) r.variant = 'a';
    if (['route', 'stop', 'plan'].indexOf(r.screen) < 0) r.screen = 'route';
    r.route = Math.min(Math.max(0, r.route || 0), P.routes.length - 1);
    r.stop = Math.min(Math.max(0, r.stop || 0), P.stops.length - 1);
    r.plan = Math.min(Math.max(0, r.plan || 0), P.plans.length - 1);
    r.opt = Math.min(Math.max(0, r.opt || 0), 2);
    if (!DAYS.some(function (d) { return d[0] === r.day; })) r.day = 'weekday';
    return r;
  }

  function save() {
    var q = new URLSearchParams();
    q.set('variant', state.variant);
    q.set('screen', state.screen);
    q.set('r', state.route);
    q.set('s', state.stop);
    q.set('p', state.plan);
    q.set('day', state.day);
    q.set('o', state.opt || 0);
    history.replaceState(null, '', '?' + q.toString());
  }

  // ---------- formatting ----------

  function esc(s) {
    return String(s === null || s === undefined ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }

  function toMin(hhmm) {
    var p = hhmm.split(':');
    return Number(p[0]) * 60 + Number(p[1]);
  }

  function tmin(hhmm) {
    var m = toMin(hhmm);
    return m < 240 ? m + 1440 : m;
  }

  function clock(minutes) {
    var m = ((Math.round(minutes) % 1440) + 1440) % 1440;
    var h = Math.floor(m / 60);
    var mm = m % 60;
    return (h < 10 ? '0' : '') + h + ':' + (mm < 10 ? '0' : '') + mm;
  }

  function span(minutes) {
    var h = Math.floor(minutes / 60);
    var m = Math.round(minutes % 60);
    if (!h) return m + ' min';
    return h + ' h' + (m ? ' ' + m : '');
  }

  function plural(n, one, many) {
    return n + ' ' + (n === 1 ? one : many);
  }

  function dayOf(r, day) {
    return r.days[day] || { transportboard: [], transit246: [], verdict: 'no_times' };
  }

  function resolved(day) {
    var tb = day.transportboard;
    var t246 = day.transit246;
    var sorted = function (list) { return list.slice().sort(function (a, b) { return tmin(a) - tmin(b); }); };
    if (tb.length) return { name: 'transportboard', times: sorted(tb) };
    if (t246.length) return { name: 'transit246', times: sorted(t246) };
    return { name: null, times: [] };
  }

  function verdictText(day) {
    var tb = day.transportboard;
    var t246 = day.transit246;
    if (!tb.length && !t246.length) return 'Neither source publishes times for this day.';
    var onlyA = tb.filter(function (t) { return t246.indexOf(t) < 0; }).length;
    var onlyB = t246.filter(function (t) { return tb.indexOf(t) < 0; }).length;
    var map = {
      identical: 'Both sources list the same times.',
      transportboard_subset: 'Transport Board lists fewer departures than Transit246.',
      transit246_subset: 'Transit246 lists fewer departures than Transport Board.',
      differs: 'The two sources disagree on ' + (onlyA + onlyB) + ' departures.',
      only_transportboard: 'Only Transport Board publishes times for this day.',
      only_transit246: 'Only Transit246 publishes times for this day.',
      no_times: 'Neither source publishes times for this day.'
    };
    return map[day.verdict] || 'Sources compared.';
  }

  // ---------- geometry ----------

  function mercX(lon) { return lon * Math.PI / 180; }

  function mercY(lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); }

  function projector(w, h, pts) {
    var fit = pts && pts.length ? pts : COAST.map(function (p) { return { lon: p[0], lat: p[1] }; });
    var lons = fit.map(function (p) { return p.lon; });
    var lats = fit.map(function (p) { return p.lat; });
    var x0 = Math.min.apply(null, lons);
    var x1 = Math.max.apply(null, lons);
    var y0 = mercY(Math.min.apply(null, lats));
    var y1 = mercY(Math.max.apply(null, lats));
    var cx = (x0 + x1) / 2;
    var cy = (y0 + y1) / 2;
    var dx = Math.max(x1 - x0, 0.09);
    var dy = Math.max(y1 - y0, 0.09 * Math.PI / 180);
    var pad = 1.25;
    var s = Math.min(w / (dx * Math.PI / 180), h / dy) / pad;
    return function (lon, lat) {
      return [w / 2 + (lon - cx) * Math.PI / 180 * s, h / 2 - (mercY(lat) - cy) * s];
    };
  }

  function xy(p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }

  function smoothClosed(pts) {
    if (pts.length < 4) return 'M' + pts.map(xy).join('L') + 'Z';
    var n = pts.length;
    var d = 'M' + pts[0].map(function (v, i) { return ((v + pts[1][i]) / 2).toFixed(1); }).join(',');
    for (var i = 1; i <= n; i++) {
      var a = pts[i % n];
      var b = pts[(i + 1) % n];
      d += 'Q' + xy(a) + ' ' + [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2].map(function (v) { return v.toFixed(1); }).join(',');
    }
    return d + 'Z';
  }

  function linePath(pts) {
    return pts.length ? 'M' + pts.map(xy).join('L') : '';
  }

  function mapSvg(o) {
    var w = o.w || 640;
    var h = o.h || 420;
    var pr = projector(w, h, o.fit);
    var land = smoothClosed(COAST.map(function (p) { return pr(p[0], p[1]); }));
    var out = '<svg class="map" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="xMidYMid meet" role="img" aria-label="' + esc(o.label || 'Map') + '">';
    out += '<rect width="' + w + '" height="' + h + '" fill="' + (o.sea || '#cfe0e6') + '"/>';
    out += '<path d="' + land + '" fill="' + (o.land || '#eef0ea') + '"/>';
    (o.paths || []).forEach(function (p) {
      if (!p.points || p.points.length < 2) return;
      out += '<path d="' + linePath(p.points.map(function (q) { return pr(q.lon, q.lat); })) + '" fill="none" stroke="' + (p.color || '#0f766e') +
        '" stroke-width="' + (p.width || 3.5) + '" stroke-linecap="round" stroke-linejoin="round"' + (p.dash ? ' stroke-dasharray="' + p.dash + '"' : '') + '/>';
    });
    (o.dots || []).forEach(function (d) {
      if (d.lon === undefined || d.lat === undefined) return;
      var p = pr(d.lon, d.lat);
      out += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' + (d.r || 2.6) + '" fill="' + (d.fill || '#fff') +
        '" stroke="' + (d.stroke || '#0f766e') + '" stroke-width="' + (d.width || 1.6) + '"/>';
    });
    (o.labels || []).forEach(function (l) {
      if (l.lon === undefined) return;
      var p = pr(l.lon, l.lat);
      out += '<text x="' + (p[0] + (l.dx || 0)).toFixed(1) + '" y="' + (p[1] + (l.dy || 0)).toFixed(1) + '" text-anchor="' + (l.anchor || 'start') +
        '" font-size="' + (l.size || 11) + '" font-weight="600" fill="' + (l.fill || '#243038') + '" style="paint-order:stroke" stroke="' +
        (o.land || '#eef0ea') + '" stroke-width="3">' + esc(l.text) + '</text>';
    });
    return out + '</svg>';
  }

  // ---------- shared bits ----------

  function nav(variant, current) {
    var items = [['route', 'Route'], ['stop', 'Stop'], ['plan', 'Plan']];
    return items.map(function (it) {
      return '<button type="button" data-act="screen" data-val="' + it[0] + '"' + (current === it[0] ? ' class="on"' : '') + '>' + it[1] + '</button>';
    }).join('');
  }

  function routeChips(variant, current) {
    return P.routes.map(function (r, i) {
      return '<button type="button" class="' + variant + '-chip' + (i === current ? ' on' : '') + '" data-act="route" data-val="' + i + '">' +
        esc(r.number) + '</button>';
    }).join('');
  }

  function dayTabs(variant, current) {
    return DAYS.map(function (d) {
      return '<button type="button" data-act="day" data-val="' + d[0] + '"' + (current === d[0] ? ' class="on"' : '') + '>' + d[1] + '</button>';
    }).join('');
  }

  function planChips(variant, current) {
    return P.plans.map(function (p, i) {
      return '<button type="button" class="' + variant + '-pick' + (i === current ? ' on' : '') + '" data-act="plan" data-val="' + i + '">' +
        esc(p.query[0]) + ' to ' + esc(p.query[1]) + '</button>';
    }).join('');
  }

  function routePath(r) {
    return r.stops.map(function (s) { return { lon: s.lon, lat: s.lat }; });
  }

  function routeDots(r) {
    return r.stops.map(function (s, i) {
      return { lon: s.lon, lat: s.lat, r: i === 0 || i === r.stops.length - 1 ? 4.2 : 2.4 };
    });
  }

  // =========================================================
  // A - map + sheet
  // =========================================================

  function aHead(r) {
    var day = dayOf(r, state.day);
    var times = resolved(day);
    var perDay = times.times.length;
    var meta = plural(r.stops.length, 'stop', 'stops') + ' · ' + span(r.duration || 0) + ' end to end' +
      (perDay ? ' · ' + plural(perDay, 'departure', 'departures') + ' ' + DAYS.filter(function (d) { return d[0] === state.day; })[0][1] : '');
    return '<div class="A-head"><div class="A-badge">' + esc(r.number) + '</div><div><h1>' + esc(r.from) + ' → ' + esc(r.to) + '</h1><p class="A-meta">' + meta + '</p></div></div>';
  }

  function aGap(r) {
    if (r.covers && r.covers.to === false) {
      return '<div class="A-note"><strong>' + esc(r.to) + ' is not a stop in our data.</strong> The line is drawn to ' +
        esc(r.stops[r.stops.length - 1].name) + ', the last stop we can place on this service.</div>';
    }
    if (r.covers && r.covers.from === false) {
      return '<div class="A-note"><strong>' + esc(r.from) + ' is not a stop in our data.</strong> The line starts at ' +
        esc(r.stops[0].name) + '.</div>';
    }
    return '';
  }

  function aRoute() {
    var r = P.routes[state.route];
    var day = dayOf(r, state.day);
    var times = resolved(day);
    var count = times.times.length;
    var body = '';
    if (!count) {
      body = '<div class="A-note"><strong>No service.</strong> Neither source publishes a departure for this day.</div>';
    } else {
      var nextAt = times.times.findIndex(function (x) { return tmin(x) >= MOCK_NOW; });
      body = '<div class="A-times">' + times.times.map(function (t, i) {
        return '<span class="A-time' + (i === nextAt ? ' next' : '') + '">' + t + '</span>';
      }).join('') + '</div><p class="A-meta" style="margin-top:8px">' + verdictText(day) + '</p>';
    }
    return '<div class="A">' +
      '<div class="A-map">' + mapSvg({ w: 720, h: 430, fit: routePath(r), label: 'Route ' + r.number + ' on Barbados', paths: [{ points: routePath(r) }], dots: routeDots(r) }) +
        '<div class="A-top"><div class="A-brand">BBBR <span>bus routes</span></div><div class="A-nav">' + nav('A', 'route') + '</div></div>' +
        '<div class="A-pins"><span class="A-pin">' + plural(r.stops.length, 'stop', 'stops') + '</span><span class="A-pin">' + span(r.duration || 0) + '</span><span class="A-pin">' + esc(r.number) + '</span></div>' +
      '</div>' +
      '<div class="A-sheet"><div class="A-grab"></div>' + aHead(r) +
        '<div class="A-section"><div class="A-label">Route</div><div class="A-chips">' + routeChips('A', state.route) + '</div></div>' +
        '<div class="A-section"><div class="A-label">Departures <em>' + (times.name ? 'from ' + SOURCE[times.name] : 'none published') + '</em></div>' +
          '<div class="A-seg">' + dayTabs('A', state.day) + '</div><div style="height:10px"></div>' + body + '</div>' +
        aGap(r) +
        '<div class="A-section"><div class="A-label">Stops <em>' + plural(r.stops.length, 'call', 'calls') + '</em></div><div class="A-seq">' +
          r.stops.map(function (s, i) {
            return '<div class="A-stop' + (i === 0 || i === r.stops.length - 1 ? ' term' : '') + '"><span class="A-dot"><i></i></span>' +
              '<span class="A-name">' + esc(s.name) + '</span><span class="A-off mono">+' + s.offset + ' min</span></div>';
          }).join('') + '</div></div>' +
      '</div></div>';
  }

  function aStop() {
    var s = P.stops[state.stop];
    var rows = s.routes.slice(0, 8);
    return '<div class="A">' +
      '<div class="A-map">' + mapSvg({ w: 720, h: 430, fit: s.nearby.map(function (n) { return { lon: n.lon, lat: n.lat }; }).concat([{ lon: s.stop.lon, lat: s.stop.lat }]), label: 'Stops near ' + s.stop.name,
        paths: [{ points: s.nearby.map(function (n) { return { lon: n.lon, lat: n.lat }; }).concat([{ lon: s.stop.lon, lat: s.stop.lat }]), color: '#0f766e', width: 2, dash: '4 4' }],
        dots: s.nearby.map(function (n) { return { lon: n.lon, lat: n.lat, r: 3, fill: '#fff' }; }).concat([{ lon: s.stop.lon, lat: s.stop.lat, r: 6, fill: '#0f766e' }]) }) +
        '<div class="A-top"><div class="A-brand">BBBR <span>bus routes</span></div><div class="A-nav">' + nav('A', 'stop') + '</div></div>' +
        '<div class="A-pins"><span class="A-pin">' + esc(s.stop.parish) + '</span><span class="A-pin">cluster ' + s.stop.cluster + '</span></div>' +
      '</div>' +
      '<div class="A-sheet"><div class="A-grab"></div>' +
        '<div class="A-head"><div class="A-badge" style="background:#16202a">' + s.route_total + '</div><div><h1>' + esc(s.stop.name) + '</h1>' +
          '<p class="A-meta">' + plural(s.route_total, 'route', 'routes') + ' call here · next departures from 08:00</p></div></div>' +
        '<div class="A-section"><div class="A-label">Stop <em>three saved for the prototype</em></div><div class="A-chips">' +
          P.stops.map(function (x, i) {
            return '<button type="button" class="A-chip' + (i === state.stop ? ' on' : '') + '" data-act="stop" data-val="' + i + '">' + esc(x.stop.name) + '</button>';
          }).join('') + '</div></div>' +
        '<div class="A-section"><div class="A-label">Routes <em>' + rows.length + ' of ' + s.route_total + '</em></div>' +
          rows.map(function (row) {
            return '<div class="A-row"><span class="A-tag">' + esc(row.number) + '</span><div><div class="A-dest">to ' + esc(row.to) + '</div>' +
              '<div class="A-sub">' + plural(row.today_total, 'departure today', 'departures today') + '</div></div>' +
              '<span class="A-nexts">' + row.next.map(function (t) { return '<b>' + t + '</b>'; }).join('') + '</span></div>';
          }).join('') + '</div>' +
        (s.nearby.length ? '<div class="A-section"><div class="A-label">Within walking distance</div>' +
          s.nearby.map(function (n) {
            return '<div class="A-row"><span class="A-tag" style="background:#f2f4f6;color:#4b5761">' + n.minutes + '′</span><div class="A-dest">' + esc(n.name) + '</div>' +
              '<span class="A-sub">' + n.metres + ' m</span></div>';
          }).join('') + '</div>'
          : '<div class="A-section"><div class="A-label">Within walking distance</div><div class="A-meta">No other stop within 400 m.</div></div>') +
      '</div></div>';
  }

  function aPlan() {
    var q = P.plans[state.plan];
    var paths = [];
    var dots = [];
    if (q.found) {
      q.options[0].legs.forEach(function (leg, i) {
        if (!leg.path || leg.path.length < 1) return;
        var color = leg.type === 'ride' ? COLORS[i % COLORS.length] : '#8b98a3';
        paths.push({ points: leg.path, color: color, width: leg.type === 'ride' ? 5 : 3, dash: leg.type === 'ride' ? '' : '3 5' });
        leg.path.forEach(function (p) { dots.push({ lon: p.lon, lat: p.lat, r: 2.4, fill: '#fff', stroke: color }); });
      });
      dots.push({ lon: q.start.lon, lat: q.start.lat, r: 6, fill: '#0f766e', stroke: '#fff', width: 2.5 });
      dots.push({ lon: q.goal.lon, lat: q.goal.lat, r: 6, fill: '#c0392b', stroke: '#fff', width: 2.5 });
    }
    var sheet = '';
    if (!q.found) {
      sheet = '<div class="A-empty"><b>We cannot plan to ' + esc(q.query[1]) + '</b>' +
        'There is no stop for ' + esc(q.unresolved[0] || q.query[1]) + ' in the data, so no route can reach it. ' +
        'The closest place we know is a stop with a similar name, when one exists.</div>' +
        '<div class="A-section"><div class="A-label">Places with no stop</div><div class="A-chips">' +
        P.unreachable.slice(0, 8).map(function (n) { return '<span class="A-chip" style="cursor:default">' + esc(n) + '</span>'; }).join('') + '</div></div>';
    } else {
      var best = q.options[0];
      sheet = '<div class="A-plan">' + q.options.map(function (o, i) {
          return '<button type="button" class="A-option' + (i === state.opt ? ' on' : '') + '" data-act="opt" data-val="' + i + '">' +
            '<b>' + o.depart + ' → ' + o.arrive + '</b><b>' + span(o.minutes) + '</b>' +
            '<small>' + plural(o.rides, 'ride', 'rides') + ' · ' + o.legs.filter(function (l) { return l.type === 'walk'; }).length + ' walks</small></button>';
        }).join('') + '</div>' +
        '<div class="A-section"><div class="A-label">Steps</div>' + best.legs.map(function (leg) {
          if (leg.type === 'walk') {
            return '<div class="A-legrow walk"><div class="A-legtime mono">' + leg.minutes + ' min</div><div class="A-legmain"><em>Walk</em> ' +
              esc(leg.from) + ' → ' + esc(leg.to) + ' <em>(' + leg.metres + ' m)</em></div></div>';
          }
          return '<div class="A-legrow"><div class="A-legtime mono">' + leg.depart + '<br>' + leg.arrive + '</div><div class="A-legmain"><b>' + esc(leg.route_number) + '</b> ' +
            esc(leg.from) + ' → ' + esc(leg.to) + ' <em>(' + leg.minutes + ' min)</em></div></div>';
        }).join('') + '</div>';
    }
    return '<div class="A">' +
      '<div class="A-map">' + mapSvg({ w: 720, h: 430, fit: q.found ? allPoints(q.options[0]) : null, label: 'Journey map', paths: paths, dots: dots }) +
        '<div class="A-top"><div class="A-brand">BBBR <span>bus routes</span></div><div class="A-nav">' + nav('A', 'plan') + '</div></div>' +
        (q.found ? '<div class="A-pins"><span class="A-pin">' + q.query[0] + '</span><span class="A-pin">→</span><span class="A-pin">' + q.query[1] + '</span></div>' : '') +
      '</div>' +
      '<div class="A-sheet"><div class="A-grab"></div>' +
        '<div class="A-head"><div class="A-badge" style="background:#c0392b">' + (q.found ? q.options[0].depart.slice(0, 2) + ':' + q.options[0].depart.slice(3) : '—') + '</div>' +
          '<div><h1>Plan a trip</h1><p class="A-meta">Leaving 08:00, Mon-Fri · ' + esc(q.query[0]) + ' to ' + esc(q.query[1]) + '</p></div></div>' +
        '<div class="A-section"><div class="A-label">Saved searches</div><div class="A-chips">' + planChips('A', state.plan) + '</div></div>' +
        '<div class="A-section">' + sheet + '</div>' +
      '</div></div>';
  }

  // =========================================================
  // B - printed ledger
  // =========================================================

  function bHead(r) {
    var day = dayOf(r, state.day);
    var times = resolved(day);
    return '<div class="B-title"><div class="B-num">' + esc(r.number) + '</div><h1>' + esc(r.from) + ' → ' + esc(r.to) + '</h1></div>' +
      '<div class="B-stats">' +
        '<div class="B-stat"><span>Stops</span><b>' + r.stops.length + '</b></div>' +
        '<div class="B-stat"><span>Run</span><b>' + (r.duration || 0) + ' min</b></div>' +
        '<div class="B-stat"><span>' + DAYS.filter(function (d) { return d[0] === state.day; })[0][1] + '</span><b>' + (times.times.length || 'none') + '</b></div>' +
        '<div class="B-stat"><span>Source</span><b>' + (times.name ? SOURCE[times.name] : '—') + '</b></div>' +
      '</div>';
  }

  function bRoute() {
    var r = P.routes[state.route];
    var day = dayOf(r, state.day);
    var times = resolved(day);
    var hours = [];
    times.times.forEach(function (t) {
      var h = clock(tmin(t)).slice(0, 2);
      var row = hours.filter(function (x) { return x.h === h; })[0];
      if (!row) hours.push({ h: h, times: [t] });
      else row.times.push(t);
    });
    var gap = r.covers && r.covers.to === false
      ? '<div class="B-missing"><b>Path does not reach ' + esc(r.to) + '</b>The stop list published for this service stops at ' +
        esc(r.stops[r.stops.length - 1].name) + '. The timetable below is still the published one.</div>'
      : '';
    return '<div class="B"><div class="B-page">' +
      '<div class="B-mast"><span>Barbados bus routes</span><span>' + DAYS.filter(function (d) { return d[0] === state.day; })[0][1] + ' · leaving 08:00</span></div>' +
      '<div class="B-nav">' + nav('B', 'route') + '</div>' +
      bHead(r) +
      '<div class="B-locator">' + mapSvg({ w: 1060, h: 420, fit: routePath(r), sea: '#f3f1ea', land: '#e6e2d6', label: 'Route ' + r.number, paths: [{ points: routePath(r), color: '#a33f1f', width: 2.5 }], dots: routeDots(r).map(function (d) { return Object.assign(d, { stroke: '#a33f1f', width: 1.2, r: 2.2 }); }) }) + '</div>' +
      '<div style="margin-top:14px"><div class="B-picks">' + routeChips('B', state.route) + '</div></div>' +
      '<div class="B-cols">' +
        '<div><div class="B-h">Stops, minutes from origin</div><ol class="B-stoplist">' +
          r.stops.map(function (s, i) {
            return '<li class="' + (i === 0 || i === r.stops.length - 1 ? 'term' : '') + '"><i>' + (i + 1) + '</i><span>' + esc(s.name) + '</span><em>+' + s.offset + '</em></li>';
          }).join('') + '</ol></div>' +
        '<div><div class="B-h">Departures</div>' +
          (hours.length
            ? '<div class="B-hours">' + hours.map(function (row) {
                return '<div class="B-hour"><b>' + row.h + '</b><div>' + row.times.map(function (t) { return '<span>' + t.slice(3) + '</span>'; }).join('') + '</div></div>';
              }).join('') + '</div>'
            : '<p style="margin-top:10px;font-size:13px">No departures published for this day.</p>') +
          '<div class="B-source"><b>' + verdictText(day) + '</b><br>Showing ' + (times.name ? SOURCE[times.name] : 'nothing') + ' for this day.' +
            '<details><summary>Compare both sources</summary>' +
              '<div style="margin-top:8px">Transport Board: ' + (day.transportboard.length ? day.transportboard.join(' · ') : 'none') + '</div>' +
              '<div>Transit246: ' + (day.transit246.length ? day.transit246.join(' · ') : 'none') + '</div>' +
            '</details></div>' +
          '<div style="margin-top:14px" class="B-h">Day</div><div class="B-picks">' + DAYS.map(function (d) {
            return '<button type="button" class="B-pick' + (d[0] === state.day ? ' on' : '') + '" data-act="day" data-val="' + d[0] + '">' + d[1] + '</button>';
          }).join('') + '</div>' +
          gap +
        '</div>' +
      '</div></div>';
  }

  function bStop() {
    var s = P.stops[state.stop];
    var rows = s.routes.slice(0, 12);
    return '<div class="B"><div class="B-page">' +
      '<div class="B-mast"><span>Barbados bus routes</span><span>Departure board · 08:00</span></div>' +
      '<div class="B-nav">' + nav('B', 'stop') + '</div>' +
      '<div class="B-title"><div class="B-num">' + s.route_total + '</div><h1>' + esc(s.stop.name) + '</h1></div>' +
      '<div class="B-stats">' +
        '<div class="B-stat"><span>Parish</span><b style="font-size:13px">' + esc(s.stop.parish) + '</b></div>' +
        '<div class="B-stat"><span>Routes</span><b>' + s.route_total + '</b></div>' +
        '<div class="B-stat"><span>Walkable</span><b>' + s.nearby.length + '</b></div>' +
      '</div>' +
      '<div class="B-locator">' + mapSvg({ w: 1060, h: 420, fit: s.nearby.map(function (n) { return { lon: n.lon, lat: n.lat }; }).concat([{ lon: s.stop.lon, lat: s.stop.lat }]), sea: '#f3f1ea', land: '#e6e2d6', label: 'Stops near ' + s.stop.name,
        paths: [{ points: s.nearby.map(function (n) { return { lon: n.lon, lat: n.lat }; }).concat([{ lon: s.stop.lon, lat: s.stop.lat }]), color: '#a33f1f', width: 1.6, dash: '3 3' }],
        dots: s.nearby.map(function (n) { return { lon: n.lon, lat: n.lat, r: 2.4, stroke: '#b3aa9b', width: 1.2 }; }).concat([{ lon: s.stop.lon, lat: s.stop.lat, r: 4.4, fill: '#a33f1f', stroke: '#a33f1f' }]) }) + '</div>' +
      '<div style="margin-top:14px"><div class="B-picks">' + P.stops.map(function (x, i) {
        return '<button type="button" class="B-pick' + (i === state.stop ? ' on' : '') + '" data-act="stop" data-val="' + i + '">' + esc(x.stop.name) + '</button>';
      }).join('') + '</div></div>' +
      '<div class="B-now" style="margin-top:22px"><i></i><span>08:00 now</span><hr></div>' +
      '<ol class="B-board">' + rows.map(function (row) {
        var next = row.next[0] || '—';
        var wait = next === '—' ? '' : 'in ' + (tmin(next) - MOCK_NOW) + ' min';
        return '<li><span class="t">' + next + '</span><span class="n">' + esc(row.number) + '</span><span class="d">' + esc(row.to) + '</span>' +
          '<span class="w">' + wait + '</span></li>';
      }).join('') + '</ol>' +
      '<div class="B-source">Showing ' + rows.length + ' of ' + s.route_total + ' routes that call here, first departure after 08:00 each.' +
        (s.nearby.length ? '<br>Within walking distance: ' + s.nearby.map(function (n) { return esc(n.name) + ' (' + n.metres + ' m)'; }).join(', ') + '.' : '') +
      '</div>' +
      '</div></div>';
  }

  function bPlan() {
    var q = P.plans[state.plan];
    var content;
    if (!q.found) {
      content = '<div class="B-missing"><b>No stop for ' + esc(q.unresolved[0] || q.query[1]) + '</b>' +
        'Our data has no stop with that name, so no journey can be planned to it. The planner will not invent a stop or an alighting point.' +
        '<div class="B-places">' + P.unreachable.map(function (n) { return '<span>' + esc(n) + '</span>'; }).join('') + '</div></div>';
    } else {
      var o = q.options[0];
      content = '<div class="B-total"><span>' + o.depart + ' → ' + o.arrive + '</span><b>' + span(o.minutes) + '</b></div>' +
        '<ol class="B-receipt">' + o.legs.map(function (leg) {
          if (leg.type === 'walk') {
            return '<li><span class="leg-time">' + leg.minutes + ' min</span><span class="leg-main"><em style="font-style:normal;color:#8b8375">Walk</em> ' +
              esc(leg.from) + ' → ' + esc(leg.to) + '</span><span class="leg-dur">' + leg.metres + ' m</span></li>';
          }
          return '<li><span class="leg-time">' + leg.depart + ' – ' + leg.arrive + '</span><span class="leg-main"><b>' + esc(leg.route_number) + '</b> ' +
            esc(leg.from) + ' → ' + esc(leg.to) + '</span><span class="leg-dur">' + leg.minutes + ' min</span></li>';
        }).join('') + '</ol>' +
        '<div class="B-source">' + plural(o.rides, 'ride', 'rides') + ', arriving ' + o.arrive + '. Times after the first stop are estimated from the route offset.</div>';
    }
    return '<div class="B"><div class="B-page">' +
      '<div class="B-mast"><span>Barbados bus routes</span><span>Journey · Mon-Fri 08:00</span></div>' +
      '<div class="B-nav">' + nav('B', 'plan') + '</div>' +
      '<div class="B-title"><div class="B-num">→</div><h1>' + esc(q.query[0]) + ' to ' + esc(q.query[1]) + '</h1></div>' +
      '<div style="margin-top:14px"><div class="B-picks">' + planChips('B', state.plan) + '</div></div>' +
      (q.found ? '<div class="B-locator" style="margin-top:18px">' + mapSvg({ w: 1060, h: 420, fit: allPoints(q.options[0]), sea: '#f3f1ea', land: '#e6e2d6', label: 'Journey',
        paths: q.options[0].legs.map(function (leg, i) { return { points: leg.path || [], color: leg.type === 'ride' ? COLORS[i % COLORS.length] : '#b3aa9b', width: 2.5, dash: leg.type === 'ride' ? '' : '3 3' }; }) }) + '</div>' : '') +
      content +
      '</div></div>';
  }

  // =========================================================
  // C - line diagram
  // =========================================================

  function cHero(r, tab) {
    var color = COLORS[state.route % COLORS.length];
    var meta = r ? plural(r.stops.length, 'stop', 'stops') + ' · ' + span(r.duration || 0) + ' · route ' + r.number : 'Barbados bus routes';
    return '<div class="C-hero" style="background:' + color + '">' +
      '<div class="C-hero-top"><span>BBBR</span><span>·</span><span>Barbados</span></div>' +
      '<h1>' + (r ? esc(r.from) + ' → ' + esc(r.to) : 'Where the buses go') + '</h1>' +
      '<p>' + meta + '</p>' +
      '<div class="C-tabs">' + nav('C', tab) + '</div></div>';
  }

  function cRoute() {
    var r = P.routes[state.route];
    var day = dayOf(r, state.day);
    var times = resolved(day);
    return '<div class="C"><div class="C-wrap">' + cHero(r, 'route') +
      '<div class="C-body">' +
        '<div class="C-card"><div class="C-cardmap">' + mapSvg({ w: 640, h: 380, fit: routePath(r), sea: '#e6eef1', land: '#f7f8f5', label: 'Route ' + r.number, paths: [{ points: routePath(r), color: COLORS[state.route % COLORS.length], width: 4 }], dots: routeDots(r) }) + '</div>' +
          '<div class="C-stats"><div>Stops<b>' + r.stops.length + '</b></div><div>Run<b>' + (r.duration || 0) + ' min</b></div><div>Departures<b>' + times.times.length + '</b></div></div></div>' +
        '<div class="C-picks">' + routeChips('C', state.route) + '</div>' +
        '<div class="C-split"><div>' +
          '<div class="C-line" style="--line:' + COLORS[state.route % COLORS.length] + '">' +
            r.stops.map(function (s, i) {
              var major = i === 0 || i === r.stops.length - 1 || i % 6 === 0;
              return '<div class="C-stop' + (major ? ' major' : '') + '"><b>' + esc(s.name) + '</b><small>+ ' + s.offset + ' min from origin' +
                (s.routes > 1 ? ' · ' + plural(s.routes, 'route', 'routes') : '') + '</small></div>';
            }).join('') + '</div>' +
        '</div><div>' +
          '<div class="C-card"><div style="padding:14px">' +
            '<div class="C-hero-top" style="color:#6b7280;opacity:1">' + DAYS.filter(function (d) { return d[0] === state.day; })[0][1] + ' departures</div>' +
            '<div class="C-picks" style="margin:10px 0 12px">' + DAYS.map(function (d) {
              return '<button type="button" class="C-pick' + (d[0] === state.day ? ' on' : '') + '" data-act="day" data-val="' + d[0] + '">' + d[1] + '</button>';
            }).join('') + '</div>' +
            (times.times.length
              ? '<div style="display:flex;flex-wrap:wrap;gap:8px">' + times.times.map(function (t) {
                  return '<span style="border:2px solid #12141a;border-radius:10px;padding:4px 8px;font-weight:700;font-variant-numeric:tabular-nums">' + t + '</span>';
                }).join('') + '</div>'
              : '<p style="font-size:13px">No departures published.</p>') +
          '</div></div>' +
          '<div style="margin-top:14px;font-size:12px;line-height:1.6;color:#6b7280">' + verdictText(day) + ' Showing ' + (times.name ? SOURCE[times.name] : 'nothing') + '.</div>' +
          (r.covers && r.covers.to === false ? '<div class="C-gap" style="margin-top:14px"><b>Path ends early</b><p>' + esc(r.to) +
            ' is not a stop in our data, so the line ends at ' + esc(r.stops[r.stops.length - 1].name) + '.</p></div>' : '') +
        '</div></div>' +
      '</div></div></div>';
  }

  function cStop() {
    var s = P.stops[state.stop];
    var rows = s.routes.slice(0, 10);
    return '<div class="C"><div class="C-wrap">' + cHero(null, 'stop') +
      '<div class="C-body">' +
        '<h2 style="font-size:22px;font-weight:760;letter-spacing:-.02em">' + esc(s.stop.name) + '</h2>' +
        '<p style="margin-top:6px;font-size:12.5px;color:#6b7280">' + esc(s.stop.parish) + ' · ' + plural(s.route_total, 'route', 'routes') + ' · ' + plural(s.nearby.length, 'walkable stop', 'walkable stops') + '</p>' +
        '<div class="C-picks" style="margin:14px 0 18px">' + P.stops.map(function (x, i) {
          return '<button type="button" class="C-pick' + (i === state.stop ? ' on' : '') + '" data-act="stop" data-val="' + i + '">' + esc(x.stop.name) + '</button>';
        }).join('') + '</div>' +
        '<div class="C-junction">' + rows.map(function (row) {
          return '<div class="C-spoke"><span class="C-badge">' + esc(row.number) + '</span><div><b>' + esc(row.to) + '</b>' +
            '<small>' + plural(row.today_total, 'departure today', 'departures today') + '</small></div>' +
            '<span class="C-when">' + (row.next[0] || '—') + '<span>' + (row.next[1] || '') + '</span></span></div>';
        }).join('') + '</div>' +
        '<div style="margin-top:16px;font-size:12px;color:#6b7280">Showing ' + rows.length + ' of ' + s.route_total + '.</div>' +
        (s.nearby.length ? '<div class="C-card" style="margin-top:18px"><div style="padding:14px"><div style="font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#6b7280">Walk to</div>' +
          s.nearby.map(function (n) {
            return '<div style="display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid #f0f0f2;font-size:13.5px"><span>' + esc(n.name) + '</span><b style="font-variant-numeric:tabular-nums">' + n.minutes + ' min</b></div>';
          }).join('') + '</div></div>' : '') +
      '</div></div></div>';
  }

  function cPlan() {
    var q = P.plans[state.plan];
    var body;
    if (!q.found) {
      body = '<div class="C-gap"><b>No stop for ' + esc(q.unresolved[0] || q.query[1]) + '</b>' +
        '<p>A journey needs a stop at both ends. Our data has none with that name, and the planner will not invent one.</p>' +
        '<ul>' + P.unreachable.map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul></div>';
    } else {
      var o = q.options[0];
      body = '<div class="C-itinerary"><div class="C-total"><b>' + span(o.minutes) + '</b><span>' + plural(o.rides, 'ride', 'rides') + ' · arrives ' + o.arrive + '</span></div>' +
        o.legs.map(function (leg, i) {
          if (leg.type === 'walk') {
            return '<div class="C-walk"><i></i><span>Walk ' + leg.minutes + ' min to ' + esc(leg.to) + '</span></div>';
          }
          return '<div class="C-leg"><span class="C-bar" style="--leg:' + COLORS[i % COLORS.length] + '"></span><div>' +
            '<div class="C-legtime"><b style="color:#12141a">' + esc(leg.route_number) + '</b><span>' + leg.depart + ' → ' + leg.arrive + '</span><span>' + leg.minutes + ' min</span></div>' +
            '<div class="C-legmain">' + esc(leg.from) + ' → <b>' + esc(leg.to) + '</b></div></div></div>';
        }).join('') + '</div>';
    }
    return '<div class="C"><div class="C-wrap">' + cHero(null, 'plan') +
      '<div class="C-body">' +
        '<h2 style="font-size:22px;font-weight:760;letter-spacing:-.02em">' + esc(q.query[0]) + ' to ' + esc(q.query[1]) + '</h2>' +
        '<p style="margin-top:6px;font-size:12.5px;color:#6b7280">Leaving 08:00, Mon-Fri</p>' +
        '<div class="C-picks" style="margin:14px 0 18px">' + planChips('C', state.plan) + '</div>' +
        (q.found ? '<div class="C-card" style="margin-bottom:18px"><div class="C-cardmap">' + mapSvg({ w: 640, h: 380, fit: allPoints(o0(q)), sea: '#e6eef1', land: '#f7f8f5', label: 'Journey',
          paths: o0(q).legs.map(function (leg, i) { return { points: leg.path || [], color: leg.type === 'ride' ? COLORS[i % COLORS.length] : '#9aa1ab', width: 4, dash: leg.type === 'ride' ? '' : '4 4' }; }) }) + '</div></div>' : '') +
        body +
      '</div></div></div>';
  }

  function o0(q) { return q.options[0]; }

  function allPoints(o) {
    var out = [];
    o.legs.forEach(function (leg) { (leg.path || []).forEach(function (p) { out.push({ lon: p.lon, lat: p.lat }); }); });
    return out;
  }

  // ---------- shell ----------

  var VARIANTS = { a: 'map + sheet', b: 'printed ledger', c: 'line diagram' };

  function render() {
    var r = P.routes[state.route];
    document.documentElement.style.setProperty('--line', COLORS[state.route % COLORS.length]);
    var html;
    if (state.variant === 'b') html = state.screen === 'stop' ? bStop() : state.screen === 'plan' ? bPlan() : bRoute();
    else if (state.variant === 'c') html = state.screen === 'stop' ? cStop() : state.screen === 'plan' ? cPlan() : cRoute();
    else html = state.screen === 'stop' ? aStop() : state.screen === 'plan' ? aPlan() : aRoute();
    app.innerHTML = html;
    document.title = (state.screen === 'route' ? 'Route ' + r.number : state.screen === 'stop' ? P.stops[state.stop].stop.name : 'Plan a trip') + ' · prototype ' + state.variant.toUpperCase();
    var label = document.getElementById('label');
    if (label) label.textContent = state.variant.toUpperCase() + ' — ' + VARIANTS[state.variant];
    Array.prototype.forEach.call(bar.querySelectorAll('a'), function (a) {
      a.classList.toggle('on', a.getAttribute('data-screen') === state.screen);
    });
    save();
  }

  function cycle(step) {
    var keys = ['a', 'b', 'c'];
    state.variant = keys[(keys.indexOf(state.variant) + step + keys.length) % keys.length];
    render();
  }

  document.addEventListener('click', function (e) {
    var t = e.target.closest('[data-act]');
    if (!t) return;
    if (t.tagName === 'A') e.preventDefault();
    var act = t.getAttribute('data-act');
    var val = t.getAttribute('data-val');
    if (act === 'screen') state.screen = val;
    else if (act === 'route') { state.route = Number(val); state.screen = 'route'; }
    else if (act === 'stop') { state.stop = Number(val); state.screen = 'stop'; }
    else if (act === 'plan') { state.plan = Number(val); state.screen = 'plan'; state.opt = 0; }
    else if (act === 'day') state.day = val;
    else if (act === 'opt') state.opt = Number(val);
    else return;
    render();
  });

  document.addEventListener('keydown', function (e) {
    var t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    if (e.key === 'ArrowLeft') { e.preventDefault(); cycle(-1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); cycle(1); }
  });

  document.getElementById('prev').addEventListener('click', function () { cycle(-1); });
  document.getElementById('next').addEventListener('click', function () { cycle(1); });

  render();
})();
