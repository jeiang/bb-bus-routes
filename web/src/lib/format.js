export function span(minutes) {
  const hours = Math.floor(minutes / 60);
  const rest = Math.round(minutes % 60);
  if (!hours) return rest + ' min';
  return hours + ' h' + (rest ? ' ' + rest + ' min' : '');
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

export const DAYS = ['weekday', 'saturday', 'sunday'];

// A journey that runs every day needs no chip; one that does not says when it runs.
export function dayChip(days) {
  if (!days || days.length === 0 || days.length === DAYS.length) return null;
  if (days.length === 1) {
    return days[0] === 'weekday' ? 'weekdays only' : days[0] === 'saturday' ? 'Saturdays only' : 'Sundays only';
  }
  const missing = DAYS.filter((day) => !days.includes(day));
  if (missing.length === 1) {
    return missing[0] === 'weekday' ? 'not weekdays' : missing[0] === 'saturday' ? 'not Saturdays' : 'not Sundays';
  }
  return days.includes('weekday') ? 'most days' : 'weekends only';
}
