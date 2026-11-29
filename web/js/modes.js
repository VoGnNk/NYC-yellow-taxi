// What can be shown on the map and how it is colored.

export const SEGMENT_COLORS = ["#F2A900", "#3B6EA8", "#7A3FA0"];
export const NO_DATA_COLOR = "#E4DEC9";

const nf = new Intl.NumberFormat("en-US");
export const formatCount = (v) => nf.format(Math.round(v));
const formatPercent = (v) => `${(v * 100).toFixed(v < 0.1 ? 1 : 0)}%`;
const formatMoney = (v) => `$${v.toFixed(2)}`;
const formatMinutes = (v) => `${v.toFixed(1)} min`;

const hexToRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const rgbToHex = (rgb) => "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const mix = (a, b, t) => {
  const A = hexToRgb(a);
  const B = hexToRgb(b);
  return rgbToHex(A.map((v, i) => v + (B[i] - v) * t));
};

export const mixColors = mix;

const YELLOW_RAMP = ["#FFF6CF", "#FFE066", "#FFC400", "#E08E00", "#9A5B00"];
const rampTo = (color) => ["#FFFBEA", mix("#FFFBEA", color, 0.5), color];

export const MODES = [
  { id: "segment", label: "Trip type", category: true },
  { id: "trips", label: "Trips starting here", ramp: YELLOW_RAMP, format: formatCount, hourly: true },
  { id: "ends", label: "Trips ending here", ramp: ["#FFFBEA", "#BFE3F5", "#5AA9D6", "#2B6FA8", "#123F6B"], format: formatCount, hourly: true },
  { id: "short", label: "Short trips", ramp: rampTo(SEGMENT_COLORS[0]), format: formatPercent },
  { id: "slow", label: "Slow trips", ramp: rampTo(SEGMENT_COLORS[1]), format: formatPercent },
  { id: "long", label: "Long trips", ramp: rampTo(SEGMENT_COLORS[2]), format: formatPercent },
  { id: "airport", label: "Airport trips", ramp: rampTo("#D9480F"), format: formatPercent },
  { id: "fare", label: "Average fare", ramp: YELLOW_RAMP, format: formatMoney },
  { id: "duration", label: "Average duration", ramp: YELLOW_RAMP, format: formatMinutes },
];

export const argmax = (values) => values.reduce((best, v, i, all) => (v > all[best] ? i : best), 0);

/** The number of trips a mode is based on: a zone with too few of them is shown in grey. */
export const modeBase = (mode, zone) => (mode.id === "ends" ? zone.en : zone.n);

/** The number shown for a zone in a mode (null when it is not available). */
export function modeValue(mode, zone, hour) {
  switch (mode.id) {
    case "trips": return hour === null ? zone.n : zone.hour[hour];
    case "ends": return hour === null ? zone.en : zone.ehour[hour];
    case "short": return zone.seg[0] / zone.n;
    case "slow": return zone.seg[1] / zone.n;
    case "long": return zone.seg[2] / zone.n;
    case "airport": return zone.air / zone.n;
    case "fare": return zone.fare;
    case "duration": return zone.dur;
    default: return null;
  }
}

export function sampleRamp(ramp, t) {
  const scaled = Math.min(Math.max(t, 0), 1) * (ramp.length - 1);
  const i = Math.min(Math.floor(scaled), ramp.length - 2);
  return mix(ramp[i], ramp[i + 1], scaled - i);
}

function percentile(sorted, value) {
  let low = 0;
  let high = sorted.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (sorted[middle] < value) low = middle + 1;
    else high = middle;
  }
  return sorted.length > 1 ? low / (sorted.length - 1) : 0.5;
}

/**
 * Colors of all zones for a mode. Zones with fewer than minTrips trips are grey.
 * Scales use percentiles, so a few very busy zones do not turn the rest of the map into one color.
 */
export function buildColoring(mode, zones, hour, minTrips, segmentNames) {
  const colors = new Map();

  if (mode.category) {
    for (const [id, zone] of Object.entries(zones)) {
      colors.set(Number(id), zone.n >= minTrips ? SEGMENT_COLORS[argmax(zone.seg)] : NO_DATA_COLOR);
    }
    return { colors, legend: { kind: "category", items: segmentNames.map((name, i) => ({ name, color: SEGMENT_COLORS[i] })) } };
  }

  const entries = [];
  const pool = [];
  for (const [id, zone] of Object.entries(zones)) {
    const value = modeBase(mode, zone) >= minTrips ? modeValue(mode, zone, hour) : null;
    if (value !== null && Number.isFinite(value)) {
      entries.push([Number(id), value]);
      // One hour of the day is colored on the scale of all 24 hours, so the map changes in color while the hour moves
      if (mode.hourly && hour !== null) for (let h = 0; h < 24; h++) pool.push(modeValue(mode, zone, h));
    } else colors.set(Number(id), NO_DATA_COLOR);
  }

  const sorted = (pool.length ? pool : entries.map(([, v]) => v)).sort((a, b) => a - b);
  for (const [id, value] of entries) colors.set(id, sampleRamp(mode.ramp, percentile(sorted, value)));

  const legend = sorted.length
    ? { kind: "scale", ramp: mode.ramp, min: sorted[0], median: sorted[sorted.length >> 1], max: sorted[sorted.length - 1], format: mode.format }
    : { kind: "empty" };
  return { colors, legend };
}
