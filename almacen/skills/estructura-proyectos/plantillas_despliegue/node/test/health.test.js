import test from "node:test";
import assert from "node:assert";
import { server } from "../src/server.js";

test("health responde ok", async () => {
  await new Promise((r) => server.listen(0, r));
  const { port } = server.address();
  const res = await fetch(`http://127.0.0.1:${port}/health`);
  assert.equal(res.status, 200);
  assert.deepEqual(await res.json(), { status: "ok" });
  server.close();
});
