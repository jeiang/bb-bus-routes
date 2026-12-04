let initialised = false;

// Mid-tone so a line reads on both the light and the dark basemap.
export const LINES = ['#0e8a94', '#e0457b', '#3b82f6', '#d97706'];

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

export function createMap(element, handlers = {}) {
  let map = null;
  let pending = null;
  let inset = {};
  // Set by a gesture on the map, so a resize of the sheet does not undo the user's pan or zoom.
  let moved = false;

  function fit() {
    if (!pending || !pending.center) return;
    const view = pending;
    map.padding = new window.mapkit.Padding(inset.top || 0, inset.right || 0, inset.bottom || 0, inset.left || 0);
    map.setRegionAnimated(
      new window.mapkit.CoordinateRegion(
        new window.mapkit.Coordinate(view.center.lat, view.center.lon),
        new window.mapkit.CoordinateSpan(view.center.latSpan, view.center.lonSpan)
      ),
      false
    );
  }

  function apply(view) {
    if (!view) return;
    map.removeOverlays(map.overlays.slice());
    map.removeAnnotations(map.annotations.slice());
    for (const line of view.paths || []) {
      if (!line.points || line.points.length < 2) continue;
      map.addOverlay(
        new window.mapkit.PolylineOverlay(
          line.points.map((point) => new window.mapkit.Coordinate(point.lat, point.lon)),
          { style: new window.mapkit.Style({ strokeColor: line.color, lineWidth: line.width, lineCap: 'round', lineJoin: 'round' }) }
        )
      );
    }
    for (const pin of view.pins || []) {
      map.addAnnotation(
        new window.mapkit.Annotation(
          new window.mapkit.Coordinate(pin.lat, pin.lon),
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
          { animates: false }
        )
      );
    }
    moved = false;
    fit();
  }

  if (once()) {
    map = new window.mapkit.Map(element, {
      center: new window.mapkit.Coordinate(13.1, -59.58),
      zoom: 11,
      colorScheme: window.mapkit.Map.ColorSchemes.Adaptive,
      showsCompass: false,
      showsScale: false
    });
    element.addEventListener('pointerdown', () => (moved = true));
    element.addEventListener('wheel', () => (moved = true), { passive: true });
    map.addEventListener('single-tap', (event) => {
      if (!handlers.onTap || !event.pointOnPage) return;
      const coordinate = map.convertPointOnPageToCoordinate(event.pointOnPage);
      handlers.onTap(coordinate.latitude, coordinate.longitude);
    });
    if (pending) apply(pending);
  } else if (handlers.onError) {
    handlers.onError();
  }

  return {
    show(view) {
      pending = view;
      if (map) apply(view);
    },
    pad(padding) {
      inset = padding || {};
      if (map && !moved) fit();
    },
    destroy() {
      if (map) map.destroy();
      map = null;
    }
  };
}
