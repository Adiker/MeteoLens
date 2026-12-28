import { gzipSync } from "node:zlib";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "@playwright/test";
import { build, preview } from "vite";

const dir = await mkdtemp(join(tmpdir(), "meteolens-"));
const config = { build: { outDir: dir, rollupOptions: { input: "scripts/performance.html" } } };
async function measureStartup(browser) {
  const outDir = join(dir, "app");
  await build({ build: { outDir } });
  const app = await preview({ build: { outDir }, preview: { host: "127.0.0.1" } });
  try {
    const url = app.resolvedUrls.local[0];
    const page = await browser.newPage({ serviceWorkers: "block" });
    let requests = 0, layers = 0;
    const scripts = new Set();
    await page.route("**/*", (route) => {
      const target = route.request().url();
      if (!target.startsWith(url)) return route.abort();
      if (target.endsWith(".js")) scripts.add(target.slice(url.length));
      if (!target.startsWith(url + "api/")) return route.continue();
      requests++;
      if (target.startsWith(url + "api/v1/map/layers")) layers++;
      return route.fulfill({ json: {
        layers: [], sources: [], datasets: [], cache: [], warnings: [], stations: [],
      } });
    });
    await page.goto(url, { waitUntil: "networkidle" });
    await page.getByLabel("Mapa MeteoLens").waitFor();
    let gzipBytes = 0;
    for (const script of scripts) gzipBytes += gzipSync(await readFile(join(outDir, script))).length;
    console.log({ initialApiRequests: requests, layerRequests: layers, initialJsGzip: gzipBytes });
    if (process.argv.includes("--check") && (layers !== 1 || requests > 7 || gzipBytes > 350000))
      process.exitCode = 1;
    await page.close();
  } finally {
    await app.close();
  }
}

let server, browser;
try {
  browser = await chromium.launch({ args: ["--enable-unsafe-swiftshader"] });
  await measureStartup(browser);
  await build(config);
  server = await preview({ ...config, preview: { host: "127.0.0.1" } });
  const url = server.resolvedUrls.local[0];
  const page = await browser.newPage();
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Performance.enable");
  const stats = async () => Object.fromEntries(
    (await cdp.send("Performance.getMetrics")).metrics.map(({ name, value }) => [name, value]),
  );
  let requests = 0;
  await page.route("**/*", (route) => {
    const target = route.request().url();
    if (!target.startsWith(url)) return route.abort();
    if (!target.startsWith(url + "api/")) return route.continue();
    requests++;
    return route.fulfill({ json: { layers: [], sources: [], datasets: [], cache: [] } });
  });
  page.on("pageerror", (e) => { throw e; });
  await page.goto(url + "scripts/performance.html");
  await page.waitForFunction(() => !!globalThis.mapSample);
  await page.waitForLoadState("networkidle");
  for (const sample of ["mapSample", "chartSample"]) {
    const run = () => page.evaluate(async (key) => {
      const start = globalThis.performance.now();
      const bytes = await Promise.race([
        globalThis[key](),
        new Promise((_, reject) => globalThis.setTimeout(() => reject(Error(key + " timed out")), 5000)),
      ]);
      return { bytes, elapsed: globalThis.performance.now() - start };
    }, sample);
    const { bytes } = await run();
    const before = await stats();
    const initialRequests = requests;
    const times = [];
    let heap = 0;
    for (let i = 0; i < 20; i++) {
      times.push((await run()).elapsed);
      heap = Math.max(heap, (await stats()).JSHeapUsedSize / 1048576);
    }
    const cpu = ((await stats()).TaskDuration - before.TaskDuration) * 1000 / times.length;
    times.sort((a, b) => a - b);
    console.log({ sample, bytes, p50: times[9], p95: times[18], cpu, heap,
      apiRequests: requests - initialRequests });
    if (process.argv.includes("--check") &&
        (times[18] > 125 || heap > 128 || cpu > 60 || bytes > 400000 || requests !== initialRequests))
      process.exitCode = 1;
  }
} finally {
  await browser?.close();
  await server?.close();
  await rm(dir, { recursive: true, force: true });
}
