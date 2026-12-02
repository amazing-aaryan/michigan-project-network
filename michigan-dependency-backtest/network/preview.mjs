import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createHash } from "node:crypto";
import { execFile } from "node:child_process";
import { join } from "node:path";

const assets = new Map([
  ["/", ["counties.html", "text/html"]],
  ["/logic/", ["graph.html", "text/html"]],
  ["/counties.css", ["counties.css", "text/css"]],
  ["/counties.js", ["counties.js", "text/javascript"]],
  ["/michigan-counties.json", ["michigan-counties.json", "application/json"]],
  ["/county-projects.json", ["county-projects.json", "application/json"]],
  ["/history/", ["index.html", "text/html"]],
  ["/history/style.css", ["style.css", "text/css"]],
  ["/history/snapshots.js", ["snapshots.js", "text/javascript"]],
  ["/history/view.js", ["view.js", "text/javascript"]],
  ["/graph.css", ["graph.css", "text/css"]],
  ["/graph.js", ["graph.js", "text/javascript"]],
  ["/graph-data.mjs", ["graph-data.mjs", "text/javascript"]],
  ["/prediction-network.mjs", ["prediction-network.mjs", "text/javascript"]],
  ["/bid-random-walk.mjs", ["bid-random-walk.mjs", "text/javascript"]],
  ["/reviewed-relationships.json", ["reviewed-relationships.json", "application/json"]],
  ["/historical-lead.json", ["historical-lead.json", "application/json"]],
  ["/forecast/", ["forecast.html", "text/html"]],
  ["/public-projects/", ["public-projects.html", "text/html"]],
  ["/forecast.css", ["forecast.css", "text/css"]],
  ["/forecast.js", ["forecast.js", "text/javascript"]],
  ["/forecast-data.mjs", ["forecast-data.mjs", "text/javascript"]],
  ["/outlook/", ["outlook.html", "text/html"]],
  ["/outlook/app.js", ["outlook.js", "text/javascript"]],
  ["/outlook/data.json", ["outlook-data.json", "application/json"]],
  ["/style.css", ["style.css", "text/css"]],
  ["/snapshots.js", ["snapshots.js", "text/javascript"]],
  ["/view.js", ["view.js", "text/javascript"]],
]);
for (const [path, [file, type]] of assets) {
  assets.set(path, [await readFile(new URL(file, import.meta.url)), type]);
}
assets.set("/healthz", [Buffer.from("ok\n"), "text/plain"]);

async function forecastAsset(path) {
  const schedule = path === "/forecast/schedule.json";
  const file = path === "/forecast/original.json" ? new URL("forecast-original.json", import.meta.url)
    : schedule
    ? process.env.SCHEDULE_FORECAST_FILE ?? new URL("forecast-schedule.json", import.meta.url)
    : process.env.FORECAST_STATUS_FILE ?? new URL("forecast-status.json", import.meta.url);
  let data;
  try {
    data = JSON.parse(await readFile(file, "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    data = { latest_attempt: null, issue: null, pointer: null };
  }
  let issueBytes;
  if (data.issue) {
    // Issue bytes are the Python export's canonical object plus its final newline.
    issueBytes = Buffer.from(JSON.stringify(data.issue) + "\n");
    const digest = createHash("sha256").update(issueBytes).digest("hex");
    if (digest !== data.pointer?.sha256 || data.issue.id !== data.pointer?.id) {
      throw new Error("Published issue digest mismatch");
    }
  }
  if (path === "/forecast/status.json") return [Buffer.from(JSON.stringify(data)), "application/json"];
  return issueBytes ? [issueBytes, "application/json"] : null;
}

const volume = process.env.RAILWAY_VOLUME_MOUNT_PATH;
const trackingFolder = process.env.SCHEDULE_TRACKER_DIR ?? (volume && join(volume, "forecast-tracking"));

function startWeeklyProcess(module, args) {
  if (!volume || !trackingFolder) return;
  let running = false;
  function check() {
    if (running) return;
    running = true;
    execFile("python3", ["-m", module, trackingFolder, ...args],
      { timeout: 540_000, windowsHide: true }, (error, stdout, stderr) => {
        running = false;
        if (stdout.trim()) console.log(stdout.trim());
        if (error) console.error(module + " failed", stderr.trim() || error.message);
      });
  }
  check();
  setInterval(check, 5 * 60_000).unref();
}

const server = createServer(async (request, response) => {
  if (request.method !== "GET" && request.method !== "HEAD") {
    response.writeHead(405, { Allow: "GET, HEAD" }).end();
    return;
  }
  const requestPath = new URL(request.url, "http://localhost");
  const path = requestPath.pathname;
  if (path === "/" && (requestPath.searchParams.has("year") || requestPath.searchParams.has("node"))) {
    response.writeHead(308, { Location: "/history/" + requestPath.search }).end();
    return;
  }
  if (path === "/" && !requestPath.searchParams.has("county") &&
      (requestPath.searchParams.has("edge") || requestPath.searchParams.has("project"))) {
    response.writeHead(308, { Location: "/logic/" + requestPath.search }).end();
    return;
  }
  if (path === "/logic") {
    response.writeHead(308, { Location: "/logic/" + requestPath.search }).end();
    return;
  }
  if (path === "/history") {
    response.writeHead(308, { Location: "/history/" + requestPath.search }).end();
    return;
  }
  if (path === "/forecast") {
    response.writeHead(308, { Location: "/forecast/" }).end();
    return;
  }
  let asset = assets.get(path);
  if (["/forecast/status.json", "/forecast/issue.json", "/forecast/schedule.json", "/forecast/original.json"].includes(path)) {
    try {
      asset = await forecastAsset(path);
    } catch (error) {
      console.error("Forecast read failed", error.message);
      response.writeHead(503, { "Cache-Control": "no-store" }).end();
      return;
    }
  }
  const version = /^\/forecast\/versions\/([a-f0-9]{64})\.json$/.exec(path);
  if (trackingFolder && (["/forecast/tracking.json", "/forecast/discovery.json", "/forecast/industry.json",
      "/forecast/predictions.json"].includes(path) || version)) {
    const file = version ? join("forecast-versions", version[1] + ".json")
      : path.slice("/forecast/".length);
    try {
      const raw = await readFile(join(trackingFolder, file));
      if (version && createHash("sha256").update(raw).digest("hex") !== version[1]) throw new Error("Forecast version digest mismatch");
      asset = [raw, "application/json"];
    } catch (error) {
      if (error.code !== "ENOENT") {
        response.writeHead(503, { "Cache-Control": "no-store" }).end();
        return;
      }
    }
  }
  if (!asset) {
    response.writeHead(404).end("Not found");
    return;
  }
  const [body, type] = asset;
  response.writeHead(200, {
    "Content-Type": `${type}; charset=utf-8`,
    "Content-Length": body.length,
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-cache",
  }).end(request.method === "HEAD" ? undefined : body);
});

const port = Number(process.env.PORT ?? 4174);
const host = process.env.BIND_HOST ?? (process.env.PORT ? "0.0.0.0" : "127.0.0.1");
server.listen(port, host, () => {
  console.log(`Michigan Project Network listening on ${host}:${server.address().port}`);
  startWeeklyProcess("road_forecast.schedule_tracker", ["forecast-original.json"]);
  startWeeklyProcess("road_forecast.industry_forecast", []);
  startWeeklyProcess("road_forecast.reviewed_predictions",
    ["--seed", "forecast-predictions.json", "--baseline", "forecast-original.json"]);
});
