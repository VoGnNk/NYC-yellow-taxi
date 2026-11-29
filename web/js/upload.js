// Reading a CSV file of trips in the browser: nothing is sent anywhere.

import { predictSegment } from "./model.js";
import { addTrip, createAccumulator, finalize, skip } from "./stats.js";

const COLUMN_NAMES = {
  pickup: ["tpep_pickup_datetime", "pickup_datetime"],
  dropoff: ["tpep_dropoff_datetime", "dropoff_datetime"],
  distance: ["trip_distance"],
  pickupZone: ["pulocationid"],
  dropoffZone: ["dolocationid"],
  fare: ["fare_amount"],
};
const REQUIRED = ["pickup", "dropoff", "distance", "pickupZone"];
const CHUNK = 40000;

/** Splits one CSV line, quotes are supported. */
function splitLine(line) {
  if (!line.includes('"')) return line.split(",");
  const cells = [];
  let current = "";
  let quoted = false;
  for (const char of line) {
    if (char === '"') quoted = !quoted;
    else if (char === "," && !quoted) {
      cells.push(current);
      current = "";
    } else current += char;
  }
  cells.push(current);
  return cells;
}

/** Time in milliseconds. A time without a zone is read as it is written (the zone cancels out in a duration). */
function parseTime(text) {
  const value = text.trim().replace(" ", "T");
  return Date.parse(/(Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}Z`);
}

/**
 * Segments every trip of a CSV text and counts them per pickup zone.
 * Required columns: tpep_pickup_datetime, tpep_dropoff_datetime, trip_distance, PULocationID.
 * Optional: DOLocationID (for airport trips) and fare_amount.
 */
export async function processCsv(text, model, meta, onProgress = () => {}) {
  const lines = text.split(/\r?\n/);
  const header = splitLine(lines[0]).map((name) => name.trim().toLowerCase());

  const column = {};
  for (const [key, names] of Object.entries(COLUMN_NAMES)) {
    const index = header.findIndex((name) => names.includes(name));
    column[key] = index >= 0 ? index : null;
  }
  const shownNames = { pickup: "tpep_pickup_datetime", dropoff: "tpep_dropoff_datetime", distance: "trip_distance", pickupZone: "PULocationID" };
  const missing = REQUIRED.filter((key) => column[key] === null).map((key) => shownNames[key]);
  if (missing.length) throw new Error(`The file has no column ${missing.join(", ")}.`);

  const { duration_min: durationRule, distance_mi: distanceRule, max_speed_mph: maxSpeed } = model.cleaning;
  const acc = createAccumulator(model.segment_names.length, meta);

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i];
    if (!line) continue;
    acc.rows += 1;

    const cells = splitLine(line);
    const pickupText = cells[column.pickup] ?? "";
    const duration = (parseTime(cells[column.dropoff] ?? "") - parseTime(pickupText)) / 60000;
    const distance = parseFloat(cells[column.distance]);
    const pickupZone = parseInt(cells[column.pickupZone], 10);

    if (!Number.isFinite(duration) || !Number.isFinite(distance) || !Number.isFinite(pickupZone)) {
      skip(acc, "missing or unreadable values");
    } else {
      const fare = column.fare === null ? null : parseFloat(cells[column.fare]);
      const speed = (distance / duration) * 60;
      if (duration < durationRule[0] || duration > durationRule[1] || distance < distanceRule[0] || distance > distanceRule[1] || speed > maxSpeed) {
        skip(acc, "outside the cleaning rules (duration, distance, speed)");
      } else if (fare !== null && Number.isFinite(fare) && fare <= 0) {
        skip(acc, "fare is not positive");
      } else {
        const hour = parseInt(pickupText.slice(11, 13), 10);
        const endHour = parseInt((cells[column.dropoff] ?? "").slice(11, 13), 10);
        addTrip(acc, {
          pickupZone,
          dropoffZone: column.dropoffZone === null ? null : parseInt(cells[column.dropoffZone], 10) || null,
          segment: predictSegment(model, duration, speed),
          hour: Number.isFinite(hour) && hour >= 0 && hour < 24 ? hour : new Date(parseTime(pickupText)).getUTCHours(),
          endHour: Number.isFinite(endHour) && endHour >= 0 && endHour < 24 ? endHour : null,
          fare: fare !== null && Number.isFinite(fare) ? fare : null,
          duration,
          distance,
        });
      }
    }

    if (i % CHUNK === 0) {
      onProgress(i / lines.length);
      await new Promise((resolve) => setTimeout(resolve));
    }
  }

  if (acc.used === 0) throw new Error("No trip passed the checks. Check the column names and the date format (YYYY-MM-DD HH:MM:SS).");
  return { stats: finalize(acc, "Your file", meta), summary: { rows: acc.rows, used: acc.used, skipped: acc.skipped, segments: acc.segments } };
}
