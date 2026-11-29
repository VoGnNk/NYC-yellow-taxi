// Building the pieces of the page from data. Everything that comes from data is escaped.

import { SEGMENT_COLORS, argmax, formatCount } from "./modes.js";

const escapeHtml = (value) =>
  String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);

const percent = (value, digits = 0) => `${(value * 100).toFixed(value < 0.1 ? Math.max(digits, 1) : digits)}%`;
const hourLabel = (hour) => `${String(hour).padStart(2, "0")}:00`;

/** One bar split into the segments, with a legend below it. */
export function splitBar(parts, names) {
  const total = parts.reduce((sum, value) => sum + value, 0) || 1;
  const bar = parts
    .map((value, i) => `<span style="width:${(value / total) * 100}%;background:${SEGMENT_COLORS[i]}" title="${escapeHtml(names[i])}: ${percent(value / total)}"></span>`)
    .join("");
  const legend = parts
    .map((value, i) => `<li><i style="background:${SEGMENT_COLORS[i]}"></i>${escapeHtml(names[i])} <b>${percent(value / total)}</b></li>`)
    .join("");
  return `<div class="split">${bar}</div><ul class="split-legend">${legend}</ul>`;
}

export function renderCards(container, segments, totals) {
  const total = totals.reduce((sum, value) => sum + value, 0) || 1;
  container.innerHTML = segments
    .map((segment, i) => {
      const share = totals[i] / total;
      return `
        <article class="card" style="--accent:${SEGMENT_COLORS[i]}">
          <header>
            <span class="card-share">${percent(share)}</span>
            <h3>${escapeHtml(segment.name)}</h3>
          </header>
          <p class="tagline">${escapeHtml(segment.tagline)}</p>
          <div class="meter"><span style="width:${share * 100}%"></span></div>
          <dl class="facts">
            <div><dt>Typical trip</dt><dd>${segment.duration_min.toFixed(0)} min, ${segment.distance_mi.toFixed(1)} miles</dd></div>
            <div><dt>Average speed</dt><dd>${segment.speed_mph.toFixed(1)} mph</dd></div>
            <div><dt>Typical fare</dt><dd>$${segment.fare.toFixed(0)}</dd></div>
            <div><dt>Busiest hour</dt><dd>${hourLabel(segment.peak_hour)}</dd></div>
            <div><dt>Start in Manhattan</dt><dd>${percent(segment.manhattan_pickup_share)}</dd></div>
            <div><dt>Airport / tolls</dt><dd>${percent(segment.airport_share)} / ${percent(segment.toll_share)}</dd></div>
          </dl>
        </article>`;
    })
    .join("");
}

export function renderLegend(container, legend) {
  if (legend.kind === "category") {
    container.innerHTML = `<ul class="legend-list">${legend.items
      .map((item) => `<li><i style="background:${item.color}"></i>${escapeHtml(item.name)}</li>`)
      .join("")}<li><i class="no-data"></i>Too few trips</li></ul>`;
  } else if (legend.kind === "scale") {
    const gradient = legend.ramp.join(",");
    container.innerHTML = `
      <div class="legend-scale" style="background:linear-gradient(90deg,${gradient})"></div>
      <div class="legend-labels"><span>${legend.format(legend.min)}</span><span>${legend.format(legend.median)}</span><span>${legend.format(legend.max)}</span></div>
      <div class="legend-note"><i class="no-data"></i>Too few trips</div>`;
  } else {
    container.innerHTML = `<div class="legend-note">Nothing to show for this setting.</div>`;
  }
}

export function tooltipHtml(info, zone, names, modeLabel, modeText) {
  if (!zone) return `<strong>${escapeHtml(info.zone)}</strong><span class="muted">${escapeHtml(info.borough)}</span><p class="muted">No trips in this data.</p>`;
  return `
    <strong>${escapeHtml(info.zone)}</strong><span class="muted">${escapeHtml(info.borough)}</span>
    <p>${formatCount(zone.n)} trips start here<br>${formatCount(zone.en)} trips end here</p>
    ${modeText ? `<p class="mode-line">${escapeHtml(modeLabel)}: <b>${escapeHtml(modeText)}</b></p>` : ""}
    ${zone.n ? splitBar(zone.seg, names) : ""}`;
}

function hourChart(hours, peakColor, color, label) {
  const max = Math.max(...hours, 1);
  const peak = hours.indexOf(Math.max(...hours));
  const bars = hours
    .map((count, hour) => {
      const height = Math.max((count / max) * 52, 1);
      return `<rect x="${hour * 10 + 1}" y="${56 - height}" width="8" height="${height}" rx="2" fill="${hour === peak ? peakColor : color}"><title>${hourLabel(hour)}: ${formatCount(count)}</title></rect>`;
    })
    .join("");
  return `<svg class="hours" viewBox="0 0 240 70" role="img" aria-label="${label}">${bars}
    <text x="1" y="68" font-size="8" fill="#6B6350">0h</text><text x="116" y="68" font-size="8" fill="#6B6350">12h</text><text x="219" y="68" font-size="8" fill="#6B6350">23h</text></svg>`;
}

export function zonePanelHtml(info, zone, names) {
  if (!info) {
    return `<h3>Pick a zone</h3><p class="muted">Click a zone on the map to see its trips: how many, which types, and when they start.</p>`;
  }
  if (!zone) return `<h3>${escapeHtml(info.zone)}</h3><p class="muted">${escapeHtml(info.borough)}</p><p class="muted">No trips start or end here in this data.</p>`;

  const peak = zone.hour.indexOf(Math.max(...zone.hour));
  const endPeak = zone.ehour.indexOf(Math.max(...zone.ehour));
  const starts = zone.n
    ? `<h4>Trip types (trips starting here)</h4>
    ${splitBar(zone.seg, names)}
    <h4>Starts by hour</h4>
    ${hourChart(zone.hour, "#E08E00", "#FFD84D", "Trips starting here by hour of the day")}`
    : "";
  const facts = zone.n
    ? `<dl class="facts">
      <div><dt>Busiest start hour</dt><dd>${hourLabel(peak)}</dd></div>
      <div><dt>Busiest end hour</dt><dd>${zone.en ? hourLabel(endPeak) : "-"}</dd></div>
      <div><dt>Average duration</dt><dd>${zone.dur.toFixed(1)} min</dd></div>
      <div><dt>Average distance</dt><dd>${zone.dist.toFixed(1)} miles</dd></div>
      <div><dt>Average fare</dt><dd>${zone.fare === null ? "not in the file" : `$${zone.fare.toFixed(2)}`}</dd></div>
      <div><dt>Airport trips</dt><dd>${percent(zone.air / zone.n)}</dd></div>
    </dl>`
    : "";
  return `
    <h3>${escapeHtml(info.zone)}</h3>
    <p class="muted">${escapeHtml(info.borough)}</p>
    <div class="big-numbers">
      <div class="big-number">${formatCount(zone.n)}<span>trips start here</span></div>
      <div class="big-number end">${formatCount(zone.en)}<span>trips end here</span></div>
    </div>
    ${starts}
    ${zone.en ? `<h4>Ends by hour</h4>${hourChart(zone.ehour, "#2B6FA8", "#8FC2E6", "Trips ending here by hour of the day")}` : ""}
    ${facts}`;
}

export function renderCalcResult(container, result) {
  if (result.problem) {
    container.innerHTML = `<p class="note warn">${escapeHtml(result.problem)}</p>`;
    return;
  }
  const { segment, index, speed } = result;
  container.innerHTML = `
    <div class="result" style="--accent:${SEGMENT_COLORS[index]}">
      <span class="chip">${escapeHtml(segment.name)}</span>
      <p>${escapeHtml(segment.tagline)}</p>
      <p class="muted">This trip: ${speed.toFixed(1)} mph on average. A typical trip of this type takes ${segment.duration_min.toFixed(0)} minutes and covers ${segment.distance_mi.toFixed(1)} miles.</p>
    </div>`;
}

export function renderUploadSummary(container, summary, names) {
  const skipped = Object.entries(summary.skipped);
  container.innerHTML = `
    <h4>Your file</h4>
    <p><b>${formatCount(summary.used)}</b> of ${formatCount(summary.rows)} rows were used.</p>
    ${skipped.length ? `<ul class="skipped">${skipped.map(([reason, count]) => `<li>${formatCount(count)} skipped: ${escapeHtml(reason)}</li>`).join("")}</ul>` : ""}
    ${splitBar(summary.segments, names)}`;
}

export { argmax };
