import { ZoneMap } from "./map.js";
import { cleaningProblem, predictSegment } from "./model.js";
import { MODES, buildColoring, formatCount, modeBase, modeValue } from "./modes.js";
import { processCsv } from "./upload.js";
import { renderCalcResult, renderCards, renderLegend, renderUploadSummary, tooltipHtml, zonePanelHtml } from "./ui.js";

const $ = (id) => document.getElementById(id);

// A zone with fewer trips is shown in grey, because its shares would be noise
const MIN_TRIPS_DEMO = 100;
const MIN_TRIPS_FILE = 5;

async function loadJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

function showLoadError(error) {
  $("loadError").hidden = false;
  $("loadError").innerHTML = `<b>The data could not be loaded.</b> Open this page through a local server, for example
    <code>python -m http.server 8000</code> in the <code>web</code> folder, and then <code>http://localhost:8000</code>.<br><small>${error.message}</small>`;
}

async function main() {
  let model, segmentsData, demoStats, zonesGeoJson;
  try {
    [model, segmentsData, demoStats, zonesGeoJson] = await Promise.all([
      loadJson("data/model.json"),
      loadJson("data/segments.json"),
      loadJson("data/zone_stats.json"),
      loadJson("data/zones.geojson"),
    ]);
  } catch (error) {
    showLoadError(error);
    return;
  }

  const names = model.segment_names;
  const segments = segmentsData.segments;
  const zoneInfo = new Map(zonesGeoJson.features.map((feature) => [feature.properties.id, feature.properties]));
  const state = { stats: demoStats, source: "demo", fileLabel: "", mode: MODES[0], hour: null, selected: null };

  const minTrips = () => (state.source === "demo" ? MIN_TRIPS_DEMO : MIN_TRIPS_FILE);

  // ---------- the map ----------
  const zoneMap = new ZoneMap("mapCanvas", zonesGeoJson, {
    onHover: (id, point) => showTooltip(id, point),
    onSelect: (id) => {
      state.selected = id;
      zoneMap.select(id);
      renderPanel();
    },
  });

  function showTooltip(id, point) {
    const tooltip = $("tooltip");
    if (id === null) {
      tooltip.hidden = true;
      return;
    }
    const zone = state.stats.zones[id];
    let modeText = "";
    if (!state.mode.category && zone && modeBase(state.mode, zone) >= minTrips()) {
      const value = modeValue(state.mode, zone, state.hour);
      if (value !== null && Number.isFinite(value)) modeText = state.mode.format(value);
    }
    tooltip.innerHTML = tooltipHtml(zoneInfo.get(id), zone, names, state.mode.label, modeText);
    tooltip.hidden = false;

    const wrap = $("mapWrap");
    const left = point.x + 16 + tooltip.offsetWidth > wrap.clientWidth ? point.x - tooltip.offsetWidth - 16 : point.x + 16;
    const top = Math.min(point.y + 16, wrap.clientHeight - tooltip.offsetHeight - 8);
    tooltip.style.left = `${Math.max(left, 8)}px`;
    tooltip.style.top = `${Math.max(top, 8)}px`;
  }

  function renderPanel() {
    const id = state.selected;
    $("zonePanel").innerHTML = zonePanelHtml(id === null ? null : zoneInfo.get(id), id === null ? null : state.stats.zones[id], names);
  }

  function renderBadge() {
    const meta = state.stats.meta;
    if (state.source === "demo") {
      $("dataBadge").innerHTML = `<span class="dot"></span>Demo data: all yellow taxi trips, ${meta.period} (${(meta.trips_used / 1e6).toFixed(1)} million trips)`;
    } else {
      $("dataBadge").innerHTML = `<span class="dot file"></span>${state.fileLabel}: ${formatCount(meta.trips_used)} trips <button type="button" id="backToDemo" class="link">Back to demo data</button>`;
      $("backToDemo").addEventListener("click", () => setSource(demoStats, "demo", ""));
    }
  }

  function refresh(animate = false) {
    if (!state.mode.hourly && playTimer !== null) stopPlaying();
    const coloring = buildColoring(state.mode, state.stats.zones, state.hour, minTrips(), names);
    zoneMap.setColors(coloring.colors, animate);
    renderLegend($("legend"), coloring.legend);
    renderCards($("cards"), segments, state.stats.meta.segment_totals);
    renderBadge();
    renderPanel();
    $("hourControl").hidden = !state.mode.hourly;
    syncHourControls();
    for (const button of document.querySelectorAll("#modeButtons button")) {
      button.setAttribute("aria-pressed", String(button.dataset.mode === state.mode.id));
    }
  }

  function setSource(stats, source, fileLabel) {
    state.stats = stats;
    state.source = source;
    state.fileLabel = fileLabel;
    state.selected = null;
    zoneMap.select(null);
    refresh();
  }

  // ---------- controls of the map ----------
  $("modeButtons").innerHTML = MODES.map((mode) => `<button type="button" class="pill" data-mode="${mode.id}">${mode.label}</button>`).join("");
  $("modeButtons").addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    state.mode = MODES.find((mode) => mode.id === button.dataset.mode);
    refresh(true);
  });

  // The hour slider above the map: drag it, or press play to watch the day go by
  const PLAY_STEP_MS = 1100;
  let playTimer = null;
  const hourText = (hour) => `${String(hour).padStart(2, "0")}:00 - ${String(hour).padStart(2, "0")}:59`;

  function syncHourControls() {
    $("hourLabel").textContent = state.hour === null ? "All day" : hourText(state.hour);
    if (state.hour !== null) $("hourRange").value = state.hour;
    $("allDayButton").setAttribute("aria-pressed", String(state.hour === null));
    $("playButton").innerHTML = playTimer === null ? "&#9654;" : "&#10074;&#10074;";
    $("playButton").setAttribute("aria-label", playTimer === null ? "Play the day hour by hour" : "Pause");
  }
  function setHour(hour) {
    state.hour = hour;
    refresh(true);
  }
  function stopPlaying() {
    clearInterval(playTimer);
    playTimer = null;
    syncHourControls();
  }
  function startPlaying() {
    if (state.hour === null) setHour(0);
    playTimer = setInterval(() => setHour(((state.hour ?? -1) + 1) % 24), PLAY_STEP_MS);
    syncHourControls();
  }
  $("hourRange").addEventListener("input", (event) => {
    const hour = Number(event.target.value); // read before stopPlaying() redraws the slider
    stopPlaying();
    setHour(hour);
  });
  $("allDayButton").addEventListener("click", () => {
    stopPlaying();
    setHour(null);
  });
  $("playButton").addEventListener("click", () => (playTimer === null ? startPlaying() : stopPlaying()));

  // ---------- check one trip ----------
  function checkTrip() {
    const distance = parseFloat($("calcDistance").value);
    const duration = parseFloat($("calcDuration").value);
    const problem = cleaningProblem(model, duration, distance);
    if (problem) {
      renderCalcResult($("calcResult"), { problem });
      return;
    }
    const speed = (distance / duration) * 60;
    const index = predictSegment(model, duration, speed);
    renderCalcResult($("calcResult"), { segment: segments[index], index, speed });
  }
  $("calcForm").addEventListener("submit", (event) => {
    event.preventDefault();
    checkTrip();
  });
  for (const preset of document.querySelectorAll("[data-preset]")) {
    preset.addEventListener("click", () => {
      $("calcDistance").value = preset.dataset.distance;
      $("calcDuration").value = preset.dataset.duration;
      checkTrip();
    });
  }

  // ---------- upload ----------
  const setStatus = (text, isError = false) => {
    $("uploadStatus").textContent = text;
    $("uploadStatus").classList.toggle("error", isError);
  };

  async function useCsv(text, label) {
    setStatus("Reading the file...");
    try {
      const { stats, summary } = await processCsv(text, model, demoStats.meta, (progress) => setStatus(`Reading the file... ${Math.round(progress * 100)}%`));
      renderUploadSummary($("uploadSummary"), summary, names);
      setStatus("Done. The map above now shows your data.");
      setSource(stats, "file", label);
      $("map").scrollIntoView({ behavior: "smooth" });
    } catch (error) {
      setStatus(error.message, true);
    }
  }

  async function useFile(file) {
    if (!file) return;
    if (file.size > 150 * 1024 * 1024) {
      setStatus("The file is larger than 150 MB. Use a smaller part of it.", true);
      return;
    }
    await useCsv(await file.text(), file.name);
  }

  $("fileInput").addEventListener("change", (event) => useFile(event.target.files[0]));
  const dropzone = $("dropzone");
  for (const type of ["dragenter", "dragover"]) {
    dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      dropzone.classList.add("over");
    });
  }
  for (const type of ["dragleave", "drop"]) {
    dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      dropzone.classList.remove("over");
    });
  }
  dropzone.addEventListener("drop", (event) => useFile(event.dataTransfer.files[0]));

  $("exampleButton").addEventListener("click", async () => {
    try {
      const response = await fetch("data/sample_trips.csv");
      await useCsv(await response.text(), "Example file");
    } catch (error) {
      setStatus(error.message, true);
    }
  });

  // ---------- numbers in the text ----------
  $("heroTrips").textContent = `${(demoStats.meta.trips_used / 1e6).toFixed(1)} million`;
  $("modelTrainedOn").textContent = model.trained_on;
  $("year").textContent = new Date().getFullYear();

  refresh();
}

main();
