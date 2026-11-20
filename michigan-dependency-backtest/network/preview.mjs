import { readFile } from "node:fs/promises";
import { createServer } from "node:http";

const assets = new Map([
  ["/", ["index.html", "text/html"]],
  ["/style.css", ["style.css", "text/css"]],
  ["/snapshots.js", ["snapshots.js", "text/javascript"]],
  ["/view.js", ["view.js", "text/javascript"]],
]);
for (const [path, [file, type]] of assets) {
  assets.set(path, [await readFile(new URL(file, import.meta.url)), type]);
}
assets.set("/healthz", [Buffer.from("ok\n"), "text/plain"]);

const server = createServer((request, response) => {
  if (request.method !== "GET" && request.method !== "HEAD") {
    response.writeHead(405, { Allow: "GET, HEAD" }).end();
    return;
  }
  const asset = assets.get(request.url.split("?", 1)[0]);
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
server.listen(port, host, () => console.log(`Michigan Project Network listening on ${host}:${server.address().port}`));
