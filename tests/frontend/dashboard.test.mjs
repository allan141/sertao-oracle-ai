import assert from "node:assert/strict";
import test from "node:test";

import {
  ApiError, Resources, api, chainPresentation, errorMessage, explainDecision, explorerUrl, paths, singleAction,
  transactionUrl,
} from "../../frontend/assets/api.mjs";
import { formatters, languages, messageKeys, translate } from "../../frontend/assets/i18n.mjs";

const result = value => Response.json(value);
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
};

test("the entire message dictionary is bilingual and formatting respects locale and UTC", () => {
  for (const language of languages) {
    for (const key of messageKeys) assert.ok(translate(language, key).trim(), key);
  }
  assert.equal(translate("pt-BR", "riskSevere"), "Severo");
  assert.equal(translate("en", "stateEligible"), "Eligible");
  assert.equal(formatters("pt-BR").number(12.25), "12,25");
  assert.equal(formatters("en").number(12.25), "12.25");
  assert.equal(formatters("en").number(0), "0");
  assert.equal(formatters("pt-BR").number(null), "—");
  const week = formatters("en").week("2026-11-23", "2026-11-30");
  assert.match(week, /23.*29.*2026/);
  assert.doesNotMatch(week, /30/);
  assert.match(formatters("pt-BR").time("2026-12-08T00:51:19Z"), /00:51 UTC$/);
});

test("automatic data requests are credential-free GET and receipt URLs are restricted to Testnet", async () => {
  const requested = [paths.summary, paths.chain, paths.region(2611101), paths.jobs(), paths.historical, paths.ready];
  const calls = [];
  const fetcher = async (url, options) => {
    assert.equal(options.method, "GET");
    assert.equal(options.credentials, "omit");
    assert.equal(options.redirect, "error");
    assert.equal(options.headers["X-Local-Token"], undefined);
    assert.equal(options.body, undefined);
    calls.push(url);
    return result({});
  };
  await Promise.all(requested.map(path => api(path, { fetcher })));
  assert.deepEqual(calls, requested);
  assert.equal(transactionUrl("a".repeat(64)), "https://horizon-testnet.stellar.org/transactions/" + "a".repeat(64));
  assert.equal(explorerUrl("a".repeat(64)), "https://stellar.expert/explorer/testnet/tx/" + "a".repeat(64));
  for (const value of ["https://other.invalid/", "a".repeat(63), "x".repeat(64), null]) {
    assert.equal(transactionUrl(value), null);
    assert.equal(explorerUrl(value), null);
  }
});

test("explicit explanation requests submit only the language and overlapping clicks share one request", async () => {
  const gate = deferred();
  let calls = 0;
  const fetcher = async (url, options) => {
    calls += 1;
    assert.equal(url, "/api/v1/decisions/4/explain");
    assert.equal(options.method, "POST");
    assert.equal(options.headers["X-Local-Token"], "fixture-token");
    assert.deepEqual(JSON.parse(options.body), { language: "en" });
    await gate.promise;
    return result({ generation_source: "deterministic_fallback" });
  };
  const submit = singleAction(explainDecision);
  const first = submit(4, "en", "fixture-token", fetcher);
  const repeat = submit(4, "en", "fixture-token", fetcher);
  assert.equal(first, repeat);
  gate.resolve();
  assert.equal((await first).generation_source, "deterministic_fallback");
  assert.equal(calls, 1);
  await assert.rejects(explainDecision(4, "arbitrary prompt", "fixture-token", fetcher), /invalid_request/);
  assert.equal(calls, 1);
});

test("HTTP, connection and artifact errors use sanitized labels", async () => {
  await assert.rejects(api(paths.chain, { fetcher: async () => Response.json({
    detail: { code: "artifact_stale" },
  }, { status: 503 }) }), error => errorMessage(error, "chain") === "artifactStale");
  await assert.rejects(api(paths.chain, { fetcher: async () => { throw new Error("internal credentials"); } }),
    error => error.code === "offline" && errorMessage(error) === "apiUnavailable");
  await assert.rejects(api(paths.chain, { fetcher: async () => Response.json({
    detail: { code: "not a message to display" },
  }, { status: 500 }) }), error => error.code === "http_error");
  assert.equal(errorMessage(new ApiError("artifact_invalid", 503)), "artifactInvalid");
  assert.equal(errorMessage(new ApiError("rpc_timeout", 503), "chain"), "rpcUnavailable");
  assert.equal(errorMessage(new ApiError("explanation_unauthorized", 401)), "unauthorized");
});

test("an obsolete response cannot override a later language or region request", async () => {
  const attempts = [];
  const resources = new Resources(() => {}, (path, { signal }) => {
    const task = deferred();
    attempts.push({ path, signal, task });
    return task.promise;
  });
  resources.activate(["/pt"]);
  resources.activate(["/en"]);
  resources.activate(["/pt"]);
  assert.equal(attempts.length, 3);
  assert.equal(attempts[0].signal.aborted, true);
  assert.equal(attempts[1].signal.aborted, true);
  attempts[2].task.resolve({ text: "atual" });
  attempts[0].task.resolve({ text: "obsoleto" });
  await attempts[0].task.promise;
  assert.deepEqual(resources.get("/pt").data, { text: "atual" });
});

test("artifact failure preserves previously verified data and refresh recovers without reloading", async () => {
  let broken = false;
  let version = 1;
  const resources = new Resources(() => {}, async path => {
    if (path === "/climate") return { risk: "Severe", rainfall: 0 };
    if (broken) throw new ApiError("artifact_stale", 503);
    return { version };
  });
  resources.activate(["/climate", "/chain"]);
  assert.deepEqual(chainPresentation(resources.get("/chain")), ["chainChecking", "info"]);
  await resources.refresh();
  assert.equal(resources.get("/chain").data.version, 1);
  broken = true;
  await resources.refresh();
  assert.deepEqual(chainPresentation(resources.get("/chain")), ["chainReview", "warn"]);
  assert.equal(resources.get("/chain").data.version, 1);
  assert.deepEqual(resources.get("/climate").data, { risk: "Severe", rainfall: 0 });
  broken = false;
  version = 2;
  await resources.refresh();
  assert.deepEqual(chainPresentation(resources.get("/chain")), ["chainOnline", "good"]);
  assert.equal(resources.get("/chain").data.version, 2);
});
