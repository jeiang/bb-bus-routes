export function span(minutes) {
  const hours = Math.floor(minutes / 60);
  const rest = Math.round(minutes % 60);
  if (!hours) return rest + ' min';
  return hours + ' h' + (rest ? ' ' + rest : '');
}

export function every(headway) {
  if (!headway) return 'no timetable';
  if (headway > 120) return 'a few times a day';
  return 'every ' + headway + ' min';
}

export function plural(n, one, many) {
  return n + ' ' + (n === 1 ? one : many);
}

export function haversine(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const p1 = (lat1 * Math.PI) / 180;
  const p2 = (lat2 * Math.PI) / 180;
  const dp = p2 - p1;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

export function walkMinutes(metres) {
  return Math.max(1, Math.round((metres / 1000 / 4.8) * 60));
}

export function nearestStop(stops, lat, lon) {
  let best = null;
  let bestMetres = Infinity;
  for (const stop of stops) {
    const metres = haversine(lat, lon, stop.lat, stop.lon);
    if (metres < bestMetres) {
      bestMetres = metres;
      best = stop;
    }
  }
  return best ? { ...best, metres: Math.round(bestMetres), minutes: walkMinutes(bestMetres) } : null;
}
