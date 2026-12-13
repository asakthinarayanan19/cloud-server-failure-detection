"use strict";

const POLL_INTERVAL = 5000;
const MAX_POINTS = 24;
let monitoringTimer = null;
let resourceChart;
let probabilityChart;
let healthChart;
let serviceChart;
let serviceTimer = null;

const $ = (id) => document.getElementById(id);
function showError(message) {
  const notice = $("notice");
  notice.textContent = message;
  notice.classList.add("show");
  window.setTimeout(() => notice.classList.remove("show"), 7000);
}
async function api(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}
function setMetric(name, value) {
  const amount = Number(value) || 0;
  $(`${name.toLowerCase()}-value`).innerHTML = `${amount.toFixed(1)}<small>%</small>`;
  $(`${name.toLowerCase()}-meter`).style.width = `${Math.min(100, Math.max(0, amount))}%`;
  const state = $( `${name.toLowerCase()}-state` );
  if (name === "Network") { state.textContent = "Activity"; return; }
  state.textContent = amount > 85 ? "Critical" : amount >= 70 ? "Warning" : "Normal";
  state.style.color = amount > 85 ? "#ff6879" : amount >= 70 ? "#f2c45d" : "";
}
function updateMetrics(metrics) {
  setMetric("CPU", metrics.CPU_Usage);
  setMetric("RAM", metrics.RAM_Usage);
  setMetric("Disk", metrics.Disk_Usage);
  setMetric("Network", metrics.Network_Usage);
}
function addChartPoint(chart, label, values) {
  chart.data.labels.push(label);
  if (Array.isArray(values)) values.forEach((value, index) => chart.data.datasets[index].data.push(value));
  else chart.data.datasets[0].data.push(values);
  while (chart.data.labels.length > MAX_POINTS) {
    chart.data.labels.shift(); chart.data.datasets.forEach((dataset) => dataset.data.shift());
  }
  chart.update("none");
}
function showPrediction(result, timestamp = new Date().toLocaleString()) {
  const risk = Number(result.prediction) === 1;
  $("server-status").textContent = risk ? "FAILURE RISK" : "HEALTHY";
  $("server-status").classList.toggle("risk", risk);
  $("status-orb").textContent = risk ? "!" : "✓";
  $("status-orb").classList.toggle("risk", risk);
  $("status-detail").textContent = risk ? "The model detected a failure risk in the supplied metrics." : "The model classifies the supplied metrics as healthy.";
  const probability = Number(result.failure_probability) || 0;
  $("failure-probability").textContent = `${probability.toFixed(2)}%`;
  $("probability-meter").style.width = `${Math.min(100, probability)}%`;
  $("last-checked").textContent = timestamp;
  if (probabilityChart) addChartPoint(probabilityChart, new Date().toLocaleTimeString(), probability);
  if (result.health_score !== undefined) {
    const score = Number(result.health_score);
    $("health-score").textContent = score.toFixed(1);
    $("health-meter").style.width = `${score}%`;
    $("health-status").textContent = result.health_status;
    const thresholds = result.thresholds || {};
    const overall = result.threshold_status || thresholds.overall_threshold_status || "Unknown";
    $("threshold-status").textContent = overall;
    $("threshold-status").className = `threshold-status ${overall.toLowerCase()}`;
    const items = Object.entries(thresholds).filter(([key]) => key !== "overall_threshold_status");
    $("threshold-list").innerHTML = items.map(([, item]) => `<li class="${item.level.toLowerCase()}"><b>${escapeHtml(item.level)}</b> ${escapeHtml(item.message)} (${Number(item.value).toFixed(1)}%)</li>`).join("");
    $("recommendations").innerHTML = (result.recommendations || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  }
}
async function loadSystemMetrics() {
  try { const metrics = await api("/api/system-metrics"); updateMetrics(metrics); return metrics; }
  catch (error) { showError(error.message); return null; }
}
async function checkServer() {
  $("check-button").disabled = true;
  try {
    const result = await api("/api/check-server", { method: "POST" });
    updateMetrics(result); showPrediction(result, new Date(result.timestamp).toLocaleString());
    await Promise.all([loadHistory(), loadSummary()]);
  } catch (error) { showError(error.message); }
  finally { $("check-button").disabled = false; }
}
async function predictDemo() {
  const input = { CPU_Usage: $("demo-cpu").value, RAM_Usage: $("demo-ram").value,
    Disk_Usage: $("demo-disk").value, Network_Usage: $("demo-network").value };
  try {
    const result = await api("/api/predict", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input) });
    showPrediction(result); await Promise.all([loadHistory(), loadSummary()]);
  } catch (error) { showError(error.message); }
}
function startMonitoring() {
  if (monitoringTimer !== null) return;
  $("start-button").disabled = true; $("stop-button").disabled = false;
  checkServer();
  monitoringTimer = window.setInterval(checkServer, POLL_INTERVAL);
}
function stopMonitoring() {
  if (monitoringTimer !== null) window.clearInterval(monitoringTimer);
  monitoringTimer = null; $("start-button").disabled = false; $("stop-button").disabled = true;
}
async function loadHistory() {
  try {
    const rows = await api("/api/history");
    const body = $("history-body");
    renderHistoryCharts(rows);
    if (!rows.length) { body.innerHTML = '<tr><td colspan="8" class="empty-row">No predictions recorded yet.</td></tr>'; return; }
    body.innerHTML = rows.slice().reverse().slice(0, 100).map((row) => {
      const risk = Number(row.prediction) === 1;
      const date = new Date(row.timestamp).toLocaleString();
      return `<tr><td>${escapeHtml(date)}</td><td>${escapeHtml(row.mode)}</td><td>${Number(row.CPU_Usage).toFixed(1)}%</td><td>${Number(row.RAM_Usage).toFixed(1)}%</td><td>${Number(row.Disk_Usage).toFixed(1)}%</td><td>${Number(row.Network_Usage).toFixed(1)}%</td><td>${Number(row.failure_probability).toFixed(2)}%</td><td><span class="badge ${risk ? "risk" : "healthy"}">${risk ? "Failure Risk" : "Healthy"}</span></td></tr>`;
    }).join("");
  } catch (error) { showError(error.message); }
}
function renderHistoryCharts(rows) {
  const recent = rows.slice(-MAX_POINTS);
  const labels = recent.map((row) => new Date(row.timestamp).toLocaleTimeString());
  if (resourceChart) {
    resourceChart.data.labels = labels;
    resourceChart.data.datasets.forEach((dataset, index) => dataset.data = recent.map((row) => Number(row[["CPU_Usage", "RAM_Usage", "Disk_Usage", "Network_Usage"][index]]) || 0));
    resourceChart.update("none");
  }
  if (probabilityChart) {
    probabilityChart.data.labels = labels;
    probabilityChart.data.datasets[0].data = recent.map((row) => Number(row.failure_probability) || 0);
    probabilityChart.update("none");
  }
  if (healthChart) {
    healthChart.data.labels = labels;
    healthChart.data.datasets[0].data = recent.map((row) => Math.max(0, 100 - ["CPU_Usage", "RAM_Usage", "Disk_Usage", "Network_Usage"].reduce((sum, key) => sum + Number(row[key] || 0), 0) / 4));
    healthChart.update("none");
  }
  const values = recent.slice(-5).map((row) => Number(row.failure_probability) || 0);
  if (values.length >= 2) {
    const delta = values[values.length - 1] - values[0];
    $("trend-interpretation").textContent = Math.abs(delta) < 2 ? "Failure probability is currently stable." : delta > 0 ? "Failure probability is increasing across recent records." : "Failure probability is decreasing across recent records.";
  } else if (!values.length) $("trend-interpretation").textContent = "No prediction history is available yet.";
}
function escapeHtml(value) { return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]); }
async function loadSummary() {
  try {
    const data = await api("/api/summary");
    $("summary-total").textContent = data.total_predictions;
    $("summary-healthy").textContent = data.healthy_predictions;
    $("summary-risk").textContent = data.failure_risk_predictions;
    $("summary-latest").textContent = `${Number(data.latest_failure_probability).toFixed(2)}%`;
  } catch (error) { showError(error.message); }
}
async function loadModelInfo() {
  try {
    const data = await api("/api/model-info");
    $("model-algorithm").textContent = data.algorithm;
    $("model-probability").textContent = data.probability_available ? "Available" : "Unavailable";
    if (!data.available) showError(data.error || "The model file could not be loaded.");
  } catch (error) { showError(error.message); }
}
function exportHistory() { window.location.assign("/api/export-history"); }
async function clearHistory() {
  if (!window.confirm("Clear all prediction history? This cannot be undone.")) return;
  try { await api("/api/clear-history", { method: "POST" }); await Promise.all([loadHistory(), loadSummary()]); }
  catch (error) { showError(error.message); }
}
function initializeCharts() {
  if (typeof Chart === "undefined") { showError("Chart.js could not be loaded. Check your internet connection."); return; }
  Chart.defaults.color = "#8090a7"; Chart.defaults.font.family = "DM Sans, sans-serif"; Chart.defaults.font.size = 9;
  const options = { responsive: true, maintainAspectRatio: false, animation: false,
    plugins: { legend: { labels: { usePointStyle: true, pointStyle: "circle", boxWidth: 6, padding: 15 } } },
    scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 6, maxRotation: 0 } }, y: { min: 0, max: 100, grid: { color: "#202b3b" }, ticks: { stepSize: 25, callback: (value) => `${value}%` } } } };
  resourceChart = new Chart($("resource-chart"), { type: "line", data: { labels: [], datasets: [
    { label: "CPU", data: [], borderColor: "#5b9dff", backgroundColor: "#5b9dff18", fill: true, tension: .35, pointRadius: 1, borderWidth: 2 },
    { label: "RAM", data: [], borderColor: "#a88bff", backgroundColor: "transparent", tension: .35, pointRadius: 1, borderWidth: 2 },
    { label: "Disk", data: [], borderColor: "#41c7dc", backgroundColor: "transparent", tension: .35, pointRadius: 1, borderWidth: 2 },
    { label: "Network", data: [], borderColor: "#35d6a0", backgroundColor: "transparent", tension: .35, pointRadius: 1, borderWidth: 2 }
  ] }, options });
  probabilityChart = new Chart($("probability-chart"), { type: "line", data: { labels: [], datasets: [
    { label: "Failure Probability", data: [], borderColor: "#35d6a0", backgroundColor: "#35d6a018", fill: true, tension: .35, pointRadius: 2, borderWidth: 2 }
  ] }, options: { ...options, plugins: { ...options.plugins, legend: { display: false } } } });
  healthChart = new Chart($("health-chart"), { type: "line", data: { labels: [], datasets: [
    { label: "Health Score", data: [], borderColor: "#a88bff", backgroundColor: "#a88bff18", fill: true, tension: .35, pointRadius: 2, borderWidth: 2 }
  ] }, options: { ...options, plugins: { ...options.plugins, legend: { display: false } } } });
  serviceChart = new Chart($("service-chart"), { type: "line", data: { labels: [], datasets: [
    { label: "Response Time (ms)", data: [], borderColor: "#41c7dc", backgroundColor: "#41c7dc18", fill: true, tension: .35, pointRadius: 2, borderWidth: 2 }
  ] }, options: { ...options, scales: { ...options.scales, y: { beginAtZero: true, grid: { color: "#202b3b" }, ticks: { callback: (value) => `${value} ms` } } }, plugins: { ...options.plugins, legend: { display: false } } } });
}
async function sampleResources() {
  await loadSystemMetrics();
}
async function checkService() {
  const button = $("service-check"); if (button.disabled) return; button.disabled = true; button.textContent = "CHECKING WEBSITE…";
  try {
    const result = await api("/api/check-service", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: $("service-url").value }) });
    $("service-result").textContent = `${result.reachability.toUpperCase()} · HTTP ${result.http_status || "—"} · ${Number(result.response_time_ms).toFixed(1)} ms · checked ${new Date(result.checked_at).toLocaleString()}${result.error ? ` · ${result.error}` : ""}`;
    $("service-result").className = `service-result ${result.status === "Online" ? "healthy" : "risk"}`;
    showWebsiteHealth({ ...result, url: result.url });
    await loadServiceHistory();
  } catch (error) { showError(error.message); }
  finally { button.disabled = false; button.textContent = "CHECK WEBSITE"; }
}
async function loadServiceHistory() {
  try {
    const rows = await api("/api/service-history");
    const table = $("service-history-body").closest("table");
    table.querySelector("thead").innerHTML = "<tr><th>TIME</th><th>WEBSITE</th><th>STATUS</th><th>HTTP</th><th>RESPONSE</th><th>AVAILABILITY</th><th>HEALTH</th><th>RISK</th><th>TREND</th><th>ERROR</th></tr>";
    $("service-history-body").innerHTML = rows.length ? rows.slice().reverse().slice(0, 50).map((row) => `<tr><td>${escapeHtml(new Date(row.timestamp).toLocaleString())}</td><td>${escapeHtml(row.url)}</td><td><span class="badge ${row.reachability === "Online" ? "healthy" : "risk"}">${escapeHtml(row.reachability || row.status)}</span></td><td>${escapeHtml(row.http_status || "—")}</td><td>${row.response_time_ms === "" ? "—" : `${Number(row.response_time_ms).toFixed(1)} ms`}</td><td>${Number(row.availability_percentage).toFixed(1)}%</td><td>${Number(row.health_score).toFixed(1)}/100 · ${escapeHtml(row.health_status)}</td><td>${escapeHtml(row.website_risk)}</td><td>${escapeHtml(row.response_time_trend)}</td><td>${escapeHtml(row.error || "—")}</td></tr>`).join("") : '<tr><td colspan="10" class="empty-row">No service checks recorded yet.</td></tr>';
    const currentUrl = $("service-url").value.trim();
    const selected = rows.filter((row) => row.url === currentUrl).slice(-MAX_POINTS);
    const chartRows = selected.length ? selected : rows.slice(-MAX_POINTS);
    if (chartRows.length) showWebsiteHealth(chartRows[chartRows.length - 1]);
    if (serviceChart) {
      const recent = chartRows;
      serviceChart.data.labels = recent.map((row) => new Date(row.timestamp).toLocaleTimeString());
      serviceChart.data.datasets[0].data = recent.map((row) => row.response_time_ms === "" ? null : Number(row.response_time_ms));
      serviceChart.update("none");
    }
    $("service-trend-label").textContent = chartRows.length ? `Response time history for ${chartRows[chartRows.length - 1].url}` : "Response-time trend from actual checks for this URL";
  } catch (error) { showError(error.message); }
}
function showWebsiteHealth(result) {
  $("website-url-value").textContent = result.url;
  $("website-status").textContent = result.reachability || (result.status === "Online" ? "Online" : "Offline");
  $("website-status").className = `website-value ${result.reachability === "Online" ? "healthy-text" : "risk-text"}`;
  $("website-http-status").textContent = result.http_status || "No response";
  $("website-response-time").textContent = `${Number(result.response_time_ms || 0).toFixed(1)} ms`;
  $("website-availability").textContent = `${Number(result.availability_percentage || 0).toFixed(1)}%`;
  $("website-health-score").textContent = Number(result.health_score || 0).toFixed(1);
  $("website-health-meter").style.width = `${Math.max(0, Math.min(100, Number(result.health_score || 0)))}%`;
  $("website-health-status").textContent = result.health_status || "Unknown";
  $("website-risk").textContent = result.website_risk || "Unknown";
  $("website-trend").textContent = result.response_time_trend || "Insufficient data";
  $("website-error").textContent = result.error || "None";
  $("website-recommendation").textContent = result.recommended_action || result.error || "No recommendation available.";
  $("website-health-card").classList.add("has-result");
}
document.addEventListener("DOMContentLoaded", async () => {
  initializeCharts();
  document.querySelector('a[href="#external-service"] span').textContent = "Website Health";
  document.querySelector("#external-service .section-heading h2").textContent = "Website Health & External Service Monitoring";
  const websiteHealth = document.createElement("article");
  websiteHealth.id = "website-health-card";
  websiteHealth.className = "panel website-health-panel";
  websiteHealth.innerHTML = '<div class="website-health-heading"><div><div class="eyebrow">MEASURED SERVICE CONDITION</div><h3>Website Health Analysis</h3><div id="website-url-value" class="website-url-value">Check a public website to begin.</div></div><div class="website-score"><strong id="website-health-score">--</strong><span>/100</span></div></div><div class="meter website-meter"><i id="website-health-meter"></i></div><div class="website-facts"><div><span>Status</span><b id="website-status" class="website-value">Awaiting check</b></div><div><span>HTTP Status</span><b id="website-http-status">--</b></div><div><span>Response Time</span><b id="website-response-time">--</b></div><div><span>Availability</span><b id="website-availability">--</b></div><div><span>Health Status</span><b id="website-health-status">--</b></div><div><span>Website Risk</span><b id="website-risk">--</b></div><div><span>Response Trend</span><b id="website-trend">--</b></div><div><span>Timeout / Error</span><b id="website-error">None</b></div></div><div class="website-recommendation"><b>Recommended Action</b><p id="website-recommendation">Run a real website check to get an action.</p></div><p class="website-score-note">Score uses recent URL-specific availability (50%), HTTP result (25%), and response-time score (25%).</p>';
  $("service-result").after(websiteHealth);
  document.querySelector(".service-chart .chart-title p").id = "service-trend-label";
  const serviceControls = document.querySelector(".service-controls");
  const serviceStart = document.createElement("button"); serviceStart.className = "button secondary"; serviceStart.textContent = "START MONITORING";
  const serviceStop = document.createElement("button"); serviceStop.className = "button quiet"; serviceStop.textContent = "STOP"; serviceStop.disabled = true;
  serviceControls.append(serviceStart, serviceStop);
  const systemInfo = $("system-info").querySelector(".info-list");
  [["Hostname", "system-hostname"], ["Operating System", "system-os"], ["Python Version", "system-python"], ["Uptime", "system-uptime"]].forEach(([label, id]) => {
    const row = document.createElement("div"); row.innerHTML = `<span>${label}</span><b id="${id}">Loading</b>`; systemInfo.prepend(row);
  });
  $("check-button").addEventListener("click", checkServer);
  $("start-button").addEventListener("click", startMonitoring);
  $("stop-button").addEventListener("click", stopMonitoring);
  $("predict-button").addEventListener("click", predictDemo);
  $("healthy-test").addEventListener("click", () => { $("demo-cpu").value = 45; $("demo-ram").value = 50; $("demo-disk").value = 55; $("demo-network").value = 40; predictDemo(); });
  $("risk-test").addEventListener("click", () => { $("demo-cpu").value = 95; $("demo-ram").value = 86; $("demo-disk").value = 90; $("demo-network").value = 86; predictDemo(); });
  $("export-button").addEventListener("click", exportHistory);
  $("service-check").addEventListener("click", checkService);
  serviceStart.addEventListener("click", () => { if (serviceTimer !== null) return; serviceStart.disabled = true; serviceStop.disabled = false; checkService(); serviceTimer = window.setInterval(checkService, 10000); });
  serviceStop.addEventListener("click", () => { if (serviceTimer !== null) window.clearInterval(serviceTimer); serviceTimer = null; serviceStart.disabled = false; serviceStop.disabled = true; });
  $("export-service-button").addEventListener("click", () => window.location.assign("/api/export-service-history"));
  $("clear-button").addEventListener("click", clearHistory);
  document.querySelectorAll(".nav-link").forEach((link) => link.addEventListener("click", () => {
    document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active")); link.classList.add("active");
  }));
  await Promise.all([loadSystemMetrics(), loadHistory(), loadSummary(), loadModelInfo(), loadServiceHistory(), loadSystemDetails()]);
  await sampleResources();
  window.setInterval(sampleResources, POLL_INTERVAL);
});
async function loadSystemDetails() {
  try {
    const data = await api("/api/server-metrics");
    $("system-hostname").textContent = data.hostname;
    $("system-os").textContent = data.os;
    $("system-python").textContent = data.python_version;
    $("system-uptime").textContent = data.uptime;
  } catch (error) { showError(error.message); }
}
