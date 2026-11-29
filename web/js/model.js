// The segmentation model in the browser: clip, log1p, robust scaling, nearest cluster center.
// The numbers come from data/model.json, which is exported from the Python model.

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);

/** Segment number (0 = short, 1 = slow, 2 = long trips) for a trip with this duration and average speed. */
export function predictSegment(model, durationMin, speedMph) {
  const { clip, robust, centers, cluster_to_segment: toSegment } = model;
  const x0 = (Math.log1p(clamp(durationMin, clip.lower[0], clip.upper[0])) - robust.center[0]) / robust.scale[0];
  const x1 = (Math.log1p(clamp(speedMph, clip.lower[1], clip.upper[1])) - robust.center[1]) / robust.scale[1];

  let best = 0;
  let bestDistance = Infinity;
  for (let cluster = 0; cluster < centers.length; cluster++) {
    const distance = (x0 - centers[cluster][0]) ** 2 + (x1 - centers[cluster][1]) ** 2;
    if (distance < bestDistance) {
      bestDistance = distance;
      best = cluster;
    }
  }
  return toSegment[best];
}

/** Why a trip is outside the rules the model was trained with, or null if it is inside. */
export function cleaningProblem(model, durationMin, distanceMi) {
  const { duration_min: duration, distance_mi: distance, max_speed_mph: maxSpeed } = model.cleaning;
  if (!Number.isFinite(durationMin) || !Number.isFinite(distanceMi)) return "Enter both numbers.";
  if (durationMin < duration[0] || durationMin > duration[1]) {
    return `The model was trained on trips of ${duration[0]}-${duration[1]} minutes.`;
  }
  if (distanceMi < distance[0] || distanceMi > distance[1]) {
    return `The model was trained on trips of ${distance[0]}-${distance[1]} miles.`;
  }
  if ((distanceMi / durationMin) * 60 > maxSpeed) {
    return `An average speed above ${maxSpeed} mph is not realistic for a taxi.`;
  }
  return null;
}
