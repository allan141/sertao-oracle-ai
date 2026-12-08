import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdir, mkdtemp, readFile, rename, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const base = process.env.DASHBOARD_TEST_URL ?? "http://127.0.0.1:8787";
const browser = process.env.DASHBOARD_TEST_BROWSER;
const token = process.env.DASHBOARD_TEST_TOKEN;
const mirror = process.env.DASHBOARD_TEST_ARTIFACT;
const v1 = process.env.DASHBOARD_TEST_V1_ARTIFACT;
const capture = process.env.DASHBOARD_CAPTURE_DIR;
assert.match(base, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.ok(browser && token && mirror && v1, "Browser, isolated artifact paths and test token are required.");
const scratch = resolve("target/phase07");
assert.ok(resolve(mirror).startsWith(scratch + "\\") || resolve(mirror).startsWith(scratch + "/"),
  "Use an artifact copy inside the ignored phase07 directory.");
await mkdir(scratch, { recursive: true });
const profile = await mkdtemp(join(scratch, "chromium-"));
const original = await readFile(mirror);

async function replaceMirror(content) {
  const staging = mirror + ".next";
  await writeFile(staging, content);
  await rename(staging, mirror);
}

async function eventually(check, description) {
  for (let i = 0; i < 240; i += 1) {
    if (await check()) return;
    await sleep(125);
  }
  throw new Error("Browser check timed out: " + description);
}

const processHandle = spawn(browser, [
  "--headless=new", "--disable-gpu", "--disable-background-networking", "--no-first-run",
  "--no-default-browser-check", "--remote-debugging-port=0", "--user-data-dir=" + profile,
  "--window-size=1440,1000", "about:blank",
], { windowsHide: true, stdio: "ignore" });
let socket;

try {
  let port;
  await eventually(async () => {
    const data = await readFile(join(profile, "DevToolsActivePort"), "utf8").catch(() => "");
    port = data.split(/\r?\n/)[0];
    return /^\d+$/.test(port);
  }, "Chromium DevTools startup");
  const targets = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
  socket = new WebSocket(targets.find(item => item.type === "page").webSocketDebuggerUrl);
  await new Promise((resolveOpen, reject) => {
    socket.addEventListener("open", resolveOpen, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let sequence = 0;
  const pending = new Map();
  const requests = [];
  const errors = [];
  const intercepted = new Map();
  socket.addEventListener("message", ({ data: packet }) => {
    const message = JSON.parse(packet);
    if (pending.has(message.id)) {
      const { complete, fail } = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) fail(new Error("DevTools request failed: " + message.error.message));
      else complete(message.result);
    }
    if (message.method === "Network.requestWillBeSent") {
      const { method, url } = message.params.request;
      requests.push([method, url]);
    }
    if (message.method === "Runtime.exceptionThrown") {
      errors.push(message.params.exceptionDetails.text);
    }
    if (message.method === "Fetch.requestPaused") {
      const { requestId, request } = message.params;
      const response = intercepted.get(new URL(request.url).pathname);
      const command = response ? send("Fetch.fulfillRequest", {
        requestId, responseCode: response.status,
        responseHeaders: [{ name: "Content-Type", value: "application/json" }],
        body: Buffer.from(JSON.stringify(response.body)).toString("base64"),
      }) : send("Fetch.continueRequest", { requestId });
      command.catch(error => errors.push(error.message));
    }
  });

  function send(method, params = {}) {
    return new Promise((complete, fail) => {
      const id = ++sequence;
      pending.set(id, { complete, fail });
      socket.send(JSON.stringify({ id, method, params }));
    });
  }

  async function evaluate(expression) {
    const outcome = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true, userGesture: true });
    assert.ok(!outcome.exceptionDetails, "DOM evaluation failed.");
    return outcome.result.value;
  }

  const click = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").click()");
  const hasText = expected => evaluate("document.body.innerText.includes(" + JSON.stringify(expected) + ")");
  const text = expected => eventually(() => hasText(expected), expected);
  async function refreshUntil(expected) {
    let nextRefresh = 0;
    await eventually(async () => {
      if (await hasText(expected)) return true;
      if (Date.now() >= nextRefresh) {
        await click("#refresh");
        nextRefresh = Date.now() + 1_500;
      }
      return false;
    }, expected);
  }
  const exists = selector => eventually(() => evaluate("Boolean(document.querySelector(" + JSON.stringify(selector) + "))"), selector);
  const visit = name => evaluate("location.hash = " + JSON.stringify("#" + name));
  const inside = () => evaluate("document.documentElement.scrollWidth <= innerWidth + 1");
  const screenshot = async name => {
    if (!capture) return;
    await mkdir(capture, { recursive: true });
    const { data } = await send("Page.captureScreenshot", { format: "jpeg", quality: 88, fromSurface: true });
    await writeFile(join(capture, name + ".jpg"), Buffer.from(data, "base64"));
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: base + "/dashboard" });
  await text("Regiões monitoradas");
  await text("Petrolina");
  await text("0 mm");
  await text("Testnet verificada");
  await exists('[data-state="Severe"]');
  await exists('[data-state="Eligible"]');
  assert.equal(await inside(), true);
  assert.ok(requests.every(([method]) => method === "GET"));
  await evaluate("window.dashboardTestSession = true");
  await screenshot("desktop");
  await evaluate("document.querySelector('.skip').focus()");
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  assert.equal(await evaluate("document.activeElement.id"), "content");

  await visit("operations");
  await text("200 unidades fictícias");
  await exists('[data-state="Reconciled"], [data-state="Confirmed"]');
  await text("Histórico de tentativas");
  assert.equal(await evaluate("Boolean(document.querySelector('a[href^=\"https://horizon-testnet.stellar.org/transactions/\"]'))"), true);
  assert.equal(await evaluate("Boolean(document.querySelector('a[href^=\"https://stellar.expert/explorer/testnet/tx/\"]'))"), true);
  await visit("audit");
  await text("Evidência coletada");
  await text("Upgrade confirmado na Testnet");
  await text("Evento local");
  await visit("upgrade");
  await text("Benefício de Petrolina preservado");
  await text("artifact_stale");

  await visit("insights");
  await exists("#decision-select");
  await evaluate("const selector = document.getElementById('decision-select'); " +
    "selector.value = Array.from(selector.options).find(option => option.textContent.includes('Petrolina')).value; " +
    "selector.dispatchEvent(new Event('change', { bubbles: true }))");
  await text("Solicitar explicação");
  await click("[data-explain]");
  await exists("#explanation-dialog[open]");
  await evaluate("document.getElementById('local-token').value = 'wrong-local-token'; document.getElementById('explanation-form').requestSubmit()");
  await text("O token local não foi aceito.");
  const countBefore = requests.filter(([method]) => method === "POST").length;
  await evaluate("document.getElementById('local-token').value = " + JSON.stringify(token) +
    "; const f = document.getElementById('explanation-form'); f.requestSubmit(); f.requestSubmit()");
  await eventually(() => evaluate("!document.getElementById('explanation-dialog').open"), "Portuguese request finished");
  await exists('[data-source="deterministic_fallback"]');
  await text("A chave Gemini não está configurada.");
  assert.equal(requests.filter(([method]) => method === "POST").length, countBefore + 1);
  assert.equal(await evaluate("document.getElementById('local-token').value"), "");
  await click("#lang-en");
  await text("Request explanation");
  assert.equal(await evaluate("document.documentElement.lang"), "en");
  await click("[data-explain]");
  await evaluate("document.getElementById('local-token').value = " + JSON.stringify(token) +
    "; document.getElementById('explanation-form').requestSubmit()");
  await eventually(() => evaluate("!document.getElementById('explanation-dialog').open"), "English request finished");
  await exists('section[lang="en"] [data-source="deterministic_fallback"]');
  await text("The Gemini key is not configured.");
  const explainedId = await evaluate("document.getElementById('decision-select').value");
  const explanationPath = "/api/v1/decisions/" + explainedId + "/explanations";
  const saved = await (await fetch(base + explanationPath + "?language=en")).json();
  saved.items[0].error_code = "gemini_quota_exceeded";
  intercepted.set(explanationPath, { status: 200, body: saved });
  await send("Fetch.enable", { patterns: [{ urlPattern: base + explanationPath + "*" }] });
  await refreshUntil("Gemini quota is unavailable.");
  intercepted.clear();
  await send("Fetch.disable");
  await click("#lang-pt");
  await text("Fallback determinístico");

  await visit("overview");
  await text("Petrolina");
  await replaceMirror(await readFile(v1));
  await refreshUntil("Revisão em transição");
  await text("O artefato Caatinga e o WASM ativo estão em revisões diferentes.");
  await exists('[data-state="Eligible"]');
  await replaceMirror("{invalid dashboard test artifact");
  await refreshUntil("O artefato Caatinga não pôde ser validado.");
  await replaceMirror(original);
  await refreshUntil("Testnet verificada");
  assert.equal(await evaluate("window.dashboardTestSession"), true);

  await send("Fetch.enable", { patterns: [{ urlPattern: base + "/api/v1/blockchain/status" }] });
  intercepted.set("/api/v1/blockchain/status", { status: 503, body: { detail: { code: "rpc_http_error" } } });
  await refreshUntil("A verificação na Testnet está indisponível.");
  await exists('[data-state="Eligible"]');
  intercepted.clear();
  await send("Fetch.disable");

  await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
  await refreshUntil("A API local está indisponível.");
  await exists('[data-state="Eligible"]');
  await send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await refreshUntil("Testnet verificada");

  const sampleJobs = await (await fetch(base + "/api/v1/blockchain/automation?limit=12&offset=0")).json();
  assert.ok(sampleJobs.items.length);
  const sampleJob = sampleJobs.items[0];
  sampleJob.operations.find(operation => operation.kind === "benefit").state = "Unknown";
  intercepted.set("/api/v1/blockchain/automation", { status: 200, body: sampleJobs });
  intercepted.set("/api/v1/blockchain/automation/" + sampleJob.id + "/history", {
    status: 200, body: { items: [], next_offset: null },
  });
  await send("Fetch.enable", { patterns: [{ urlPattern: base + "/api/v1/blockchain/automation*" }] });
  await visit("operations");
  await text("Operações blockchain");
  await refreshUntil("Inconclusivo");
  await exists('[data-state="Unknown"]');
  await refreshUntil("Nenhum evento registrado neste histórico.");
  intercepted.clear();
  await send("Fetch.disable");
  await refreshUntil("Reconciliado");
  await text("200 unidades fictícias");

  await send("Emulation.setDeviceMetricsOverride", { width: 820, height: 1024, deviceScaleFactor: 1, mobile: true });
  await visit("overview");
  await text("Panorama por município");
  assert.equal(await inside(), true);

  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await exists("#menu-toggle");
  await click("#menu-toggle");
  await exists("#navigation.open");
  await click('#navigation a[href="#climate"]');
  await text("Histórico de avaliações");
  await text("Petrolina");
  assert.equal(await inside(), true);
  assert.equal(await evaluate("document.getElementById('menu-toggle').getAttribute('aria-expanded')"), "false");
  await evaluate("document.activeElement.blur()");
  await screenshot("mobile");
  await visit("system");
  await text("Configuração pública");
  await text("Open-Meteo");
  assert.equal(await inside(), true);
  assert.ok(requests.filter(([method]) => method === "POST").every(([, url]) => /\/decisions\/\d+\/explain$/.test(url)));
  assert.ok(requests.every(([, url]) => url.startsWith(base + "/") || url === "about:blank"));
  assert.deepEqual(errors, []);
  assert.equal(await evaluate("localStorage.length + sessionStorage.length + document.cookie.length"), 0);
  console.log("Chromium verified desktop, tablet and mobile layout, live reads, fallback auth, Testnet recovery and zero blockchain writes.");
} finally {
  await replaceMirror(original);
  socket?.close();
  processHandle.kill();
}
