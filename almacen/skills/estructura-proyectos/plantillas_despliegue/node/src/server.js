// App de ejemplo (solo /health). Sustituir por la app real.
import http from "node:http";
import { fileURLToPath } from "node:url";

export const server = http.createServer((req, res) => {
  if (req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    return res.end(JSON.stringify({ status: "ok" }));
  }
  res.writeHead(404).end();
});

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  server.listen(Number(process.env.PORT || 3000), "0.0.0.0");
}
