// Counting trips per pickup zone. The same structure is used for the demo data and for an uploaded file.

export function createAccumulator(segmentCount, meta) {
  return {
    segmentCount,
    aliases: Object.fromEntries(Object.entries(meta.aliases).map(([from, to]) => [Number(from), to])),
    airports: new Set(meta.airport_ids),
    zones: new Map(),
    segments: new Array(segmentCount).fill(0),
    rows: 0,
    used: 0,
    skipped: {},
    hasFare: false,
  };
}

export function skip(acc, reason) {
  acc.skipped[reason] = (acc.skipped[reason] || 0) + 1;
}

function getZone(acc, id) {
  let zone = acc.zones.get(id);
  if (!zone) {
    zone = { n: 0, seg: new Array(acc.segmentCount).fill(0), hour: new Array(24).fill(0), air: 0, fareSum: 0, fareN: 0, dur: 0, dist: 0, en: 0, ehour: new Array(24).fill(0) };
    acc.zones.set(id, zone);
  }
  return zone;
}

/** Adds one valid trip: pickup zone, dropoff zone (or null), segment, pickup hour, dropoff hour (or null), fare (or null), duration, distance. */
export function addTrip(acc, trip) {
  acc.used += 1;
  acc.segments[trip.segment] += 1;

  const zoneId = acc.aliases[trip.pickupZone] ?? trip.pickupZone;
  const zone = getZone(acc, zoneId);
  if (trip.dropoffZone !== null) {
    const end = getZone(acc, acc.aliases[trip.dropoffZone] ?? trip.dropoffZone);
    end.en += 1;
    if (trip.endHour !== null) end.ehour[trip.endHour] += 1;
  }
  zone.n += 1;
  zone.seg[trip.segment] += 1;
  zone.hour[trip.hour] += 1;
  zone.dur += trip.duration;
  zone.dist += trip.distance;
  if (acc.airports.has(zoneId) || (trip.dropoffZone !== null && acc.airports.has(acc.aliases[trip.dropoffZone] ?? trip.dropoffZone))) {
    zone.air += 1;
  }
  if (trip.fare !== null) {
    zone.fareSum += trip.fare;
    zone.fareN += 1;
    acc.hasFare = true;
  }
}

/** The same shape as data/zone_stats.json. Only zones 1-263 are on the map. */
export function finalize(acc, period, meta) {
  const zones = {};
  let onMap = 0;
  for (const [id, zone] of acc.zones) {
    if (id < 1 || id > 263) continue;
    onMap += zone.n;
    zones[id] = {
      n: zone.n,
      seg: zone.seg,
      hour: zone.hour,
      air: zone.air,
      fare: zone.fareN ? zone.fareSum / zone.fareN : null,
      dur: zone.n ? zone.dur / zone.n : null,
      dist: zone.n ? zone.dist / zone.n : null,
      en: zone.en,
      ehour: zone.ehour,
    };
  }
  return {
    meta: {
      period,
      trips_read: acc.rows,
      trips_used: acc.used,
      trips_on_map: onMap,
      segment_totals: acc.segments,
      airport_ids: meta.airport_ids,
      aliases: meta.aliases,
    },
    zones,
  };
}
