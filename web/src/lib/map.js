let initialised = false;

// Mid-tone so a line reads on both the light and the dark basemap.
export const LINES = ['#0e8a94', '#e0457b', '#3b82f6', '#d97706', '#7c3aed', '#16a34a', '#c93f22', '#64748b'];

export function fit(points) {
  const lats = points.map((point) => point.lat);
  const lons = points.map((point) => point.lon);
  return {
    lat: (Math.max(...lats) + Math.min(...lats)) / 2,
    lon: (Math.max(...lons) + Math.min(...lons)) / 2,
    latSpan: Math.max(Math.max(...lats) - Math.min(...lats), 0.014) * 1.6,
    lonSpan: Math.max(Math.max(...lons) - Math.min(...lons), 0.014) * 1.6
  };
}

// Below this latitude span the map is at street level: stop names fit beside their dots.
const STREET_SPAN = 0.012;
// Above this one a stop is a speck, so focusing on it zooms in to NEAR_SPAN.
const FAR_SPAN = 0.08;
const NEAR_SPAN = 0.035;

function once() {
  if (initialised) return true;
  if (typeof window === 'undefined' || typeof window.mapkit === 'undefined') return false;
  window.mapkit.init({
    authorizationCallback: (done) => {
      fetch('/api/token')
        .then((response) => response.json())
        .then((body) => done(body.token))
        .catch(() => done(''));
    }
  });
  initialised = true;
  return true;
}

// A view is { key, lines, pins, fit, focus, mark }:
//   lines  [{ id?, points, color, width, opacity? }]; a line with an id can be tapped
//   pins   [{ lat, lon, cls, label? }]
//   fit    a region from fit() to show, or focus { lat, lon } to centre without losing the zoom
//   mark   the id of the stop dot to highlight
// The region moves only when the key changes, so redrawing the same subject keeps the user's pan and zoom.
export function createMap(element, handlers = {}) {
  if (!once()) return null;
  const mk = window.mapkit;
  const map = new mk.Map(element, {
    region: new mk.CoordinateRegion(new mk.Coordinate(13.19, -59.54), new mk.CoordinateSpan(0.42, 0.36)),
    colorScheme: mk.Map.ColorSchemes.Adaptive,
    showsCompass: mk.FeatureVisibility.Hidden,
    showsScale: mk.FeatureVisibility.Hidden,
    showsMapTypeControl: false
  });

  const dots = new Map();
  let overlays = [];
  let annotations = [];
  let current = null;
  let key = null;
  let marked = null;
  let inset = {};
  // Set by a gesture on the map, so a resize of the panel does not undo the user's pan or zoom.
  let moved = false;
  // A tap on a dot or a line also reaches the map as a tap; this is when one was last handled.
  let handled = 0;

  function frame() {
    map.padding = new mk.Padding(inset.top || 0, inset.right || 0, inset.bottom || 0, inset.left || 0);
    if (!current) return;
    if (current.fit) {
      map.setRegionAnimated(
        new mk.CoordinateRegion(
          new mk.Coordinate(current.fit.lat, current.fit.lon),
          new mk.CoordinateSpan(current.fit.latSpan, current.fit.lonSpan)
        ),
        true
      );
    } else if (current.focus) {
      const centre = new mk.Coordinate(current.focus.lat, current.focus.lon);
      if (map.region.span.latitudeDelta > FAR_SPAN) {
        map.setRegionAnimated(new mk.CoordinateRegion(centre, new mk.CoordinateSpan(NEAR_SPAN, NEAR_SPAN)), true);
      } else {
        map.setCenterAnimated(centre, true);
      }
    }
  }

  element.addEventListener('pointerdown', () => (moved = true));
  element.addEventListener('wheel', () => (moved = true), { passive: true });

  map.addEventListener('single-tap', (event) => {
    if (!handlers.onTap || !event.pointOnPage) return;
    const coordinate = map.convertPointOnPageToCoordinate(event.pointOnPage);
    setTimeout(() => {
      if (Date.now() - handled > 400) handlers.onTap(coordinate.latitude, coordinate.longitude);
    }, 80);
  });

  map.addEventListener('region-change-end', () => {
    element.classList.toggle('street', map.region.span.latitudeDelta < STREET_SPAN);
    element.classList.toggle('far', map.region.span.latitudeDelta > FAR_SPAN);
  });

  return {
    stops(list) {
      map.addAnnotations(
        list
          .filter((stop) => !dots.has(stop.id))
          .map(
            (stop) =>
              new mk.Annotation(
                new mk.Coordinate(stop.lat, stop.lon),
                () => {
                  const node = document.createElement('button');
                  node.className = 'stop-dot';
                  node.dataset.name = stop.name;
                  node.setAttribute('aria-label', stop.name);
                  node.addEventListener('click', () => {
                    handled = Date.now();
                    if (handlers.onStop) handlers.onStop(stop);
                  });
                  dots.set(stop.id, node);
                  return node;
                },
                { animates: false, calloutEnabled: false }
              )
          )
      );
    },
    hover(id) {
      for (const overlay of overlays) {
        const base = overlay.data;
        overlay.style.lineWidth = id && base.id === id ? base.width + 3 : base.width;
        overlay.style.strokeOpacity = id && base.id !== id ? 0.2 : base.opacity;
      }
    },
    show(view) {
      current = view;
      map.removeOverlays(overlays);
      map.removeAnnotations(annotations);
      overlays = (view.lines || [])
        .filter((line) => line.points && line.points.length > 1)
        .map((line) => {
          const opacity = line.opacity === undefined ? 1 : line.opacity;
          const overlay = new mk.PolylineOverlay(
            line.points.map((point) => new mk.Coordinate(point.lat, point.lon)),
            { style: new mk.Style({ strokeColor: line.color, lineWidth: line.width, strokeOpacity: opacity, lineCap: 'round', lineJoin: 'round' }) }
          );
          overlay.data = { id: line.id, width: line.width, opacity };
          if (line.id && handlers.onLine) {
            overlay.addEventListener('select', () => {
              handled = Date.now();
              overlay.selected = false;
              handlers.onLine(line.id);
            });
          } else {
            overlay.enabled = false;
          }
          return overlay;
        });
      map.addOverlays(overlays);
      annotations = (view.pins || []).map(
        (pin) =>
          new mk.Annotation(
            new mk.Coordinate(pin.lat, pin.lon),
            () => {
              const node = document.createElement('div');
              node.className = 'pin ' + (pin.cls || '');
              if (pin.label) {
                const label = document.createElement('div');
                label.className = 'pin-label';
                label.textContent = pin.label;
                node.appendChild(label);
              }
              return node;
            },
            { animates: false, calloutEnabled: false, enabled: false }
          )
      );
      map.addAnnotations(annotations);
      if (marked) marked.classList.remove('on');
      marked = view.mark ? dots.get(view.mark) : null;
      if (marked) marked.classList.add('on');
      // A drawn trip is what the map is about; every other stop steps back.
      const keep = view.stops ? new Set(view.stops) : null;
      element.classList.toggle('has-trip', Boolean(keep));
      for (const [id, node] of dots) node.classList.toggle('trip', Boolean(keep && keep.has(id)));
      if (view.key !== key) {
        key = view.key;
        moved = false;
        frame();
      }
    },
    pad(padding) {
      inset = padding || {};
      if (!moved) frame();
      else map.padding = new mk.Padding(inset.top || 0, inset.right || 0, inset.bottom || 0, inset.left || 0);
    },
    destroy() {
      map.destroy();
    }
  };
}
