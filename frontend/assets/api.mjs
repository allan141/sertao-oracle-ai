export const paths = {
  summary: "/api/v1/dashboard/summary",
  chain: "/api/v1/blockchain/status",
  historical: "/api/v1/dashboard/upgrade-evidence",
  health: "/health",
  ready: "/ready",
  decisions: (offset = 0) => "/api/v1/decisions?limit=20&offset=" + offset,
  decision: id => "/api/v1/decisions/" + id,
  region: (id, offset = 0) => "/api/v1/climate/regions/" + id + "/history?limit=12&offset=" + offset,
  explanations: (id, language, offset = 0) => "/api/v1/decisions/" + id + "/explanations?limit=12&language=" + language + "&offset=" + offset,
  jobs: (offset = 0) => "/api/v1/blockchain/automation?limit=12&offset=" + offset,
  auditJobs: id => "/api/v1/blockchain/automation?limit=12&offset=0&decision_id=" + id,
  jobHistory: (id, offset = 0) => "/api/v1/blockchain/automation/" + id + "/history?limit=20&offset=" + offset,
  benefit: (id, week) => "/api/v1/blockchain/benefits/" + id + "?week_start=" + week,
  indicator: (region, week) => "/api/v1/blockchain/indicators/" + region + "?week_start=" + week,
};

const safeCode = /^[a-z][a-z0-9_]{0,79}$/;
export const isDecisionId = value => Number.isSafeInteger(value) && value > 0;
export const isHash = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);

export class ApiError extends Error {
  constructor(code, status = null) {
    super(code);
    this.code = code;
    this.status = status;
  }
}

export async function api(path, options = {}) {
  const { signal, method = "GET", language, token, fetcher = globalThis.fetch } = options;
  const timeout = AbortSignal.timeout(method === "POST" ? 20_000 : 15_000);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  const headers = { Accept: "application/json" };
  if (method === "POST") {
    headers["Content-Type"] = "application/json";
    headers["X-Local-Token"] = token;
  }
  let response;
  try {
    response = await fetcher(path, {
      method, headers, signal: combined, cache: "no-store", redirect: "error", credentials: "omit",
      body: method === "POST" ? JSON.stringify({ language }) : undefined,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(timeout.aborted ? "timeout" : "offline");
  }
  let value;
  try {
    value = await response.json();
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(timeout.aborted ? "timeout" : "invalid_response", response.status);
  }
  if (!response.ok) {
    const code = value?.detail?.code;
    throw new ApiError(typeof code === "string" && safeCode.test(code) ? code : "http_error", response.status);
  }
  return value;
}

export function explainDecision(id, language, token, fetcher) {
  if (!isDecisionId(id) || !["pt-BR", "en"].includes(language) || !token) {
    return Promise.reject(new ApiError("invalid_request"));
  }
  return api("/api/v1/decisions/" + id + "/explain", { method: "POST", language, token, fetcher });
}

export function singleAction(work) {
  let pending;
  return (...args) => {
    pending ??= Promise.resolve().then(() => work(...args)).finally(() => { pending = undefined; });
    return pending;
  };
}

export function transactionUrl(hash) {
  return isHash(hash) ? "https://horizon-testnet.stellar.org/transactions/" + hash : null;
}

export function explorerUrl(hash) {
  return isHash(hash) ? "https://stellar.expert/explorer/testnet/tx/" + hash : null;
}

const artifactTransition = new Set(["artifact_stale", "artifact_ahead_of_contract", "artifact_changed_during_read"]);

export function errorMessage(error, surface = "local") {
  const code = error?.code;
  if (artifactTransition.has(code)) return "artifactStale";
  if (code?.startsWith("artifact_")) return "artifactInvalid";
  if (error?.status === 401) return "unauthorized";
  if (code === "explanation_disabled") return "explanationsDisabled";
  if (code === "timeout") return "timeout";
  if (code === "offline") return "apiUnavailable";
  return surface === "chain" && (code?.startsWith("rpc_") || code?.startsWith("contract_") ||
    code === "testnet_reset_suspected") ? "rpcUnavailable" : "requestFailed";
}

export function chainPresentation(resource) {
  if (resource.error) {
    return artifactTransition.has(resource.error.code)
      ? ["chainReview", "warn"] : ["chainOffline", "bad"];
  }
  return resource.data ? ["chainOnline", "good"] : ["chainChecking", "info"];
}

export class Resources {
  #entries = new Map();
  #active = new Set();

  constructor(onChange, request = api, maxCache = 60) {
    this.onChange = onChange;
    this.request = request;
    this.maxCache = maxCache;
  }

  get(path) {
    return this.#entries.get(path) ?? { data: null, error: null, loading: true, at: null };
  }

  activate(pathsToRead) {
    this.#active = new Set(pathsToRead);
    for (const [path, entry] of this.#entries) {
      if (this.#active.has(path) || !entry.controller) continue;
      entry.controller.abort();
      if (entry.data == null && entry.error == null) this.#entries.delete(path);
      else this.#entries.set(path, { data: entry.data, error: entry.error, at: entry.at, loading: false });
    }
    for (const path of this.#active) {
      if (!this.#entries.has(path)) this.load(path);
    }
    this.#prune();
  }

  load(path, replace = false) {
    const previous = this.#entries.get(path);
    if (previous?.controller && !replace) return previous.pending;
    previous?.controller?.abort();
    const controller = new AbortController();
    const entry = {
      controller, data: previous?.data ?? null, error: previous?.error ?? null, at: previous?.at ?? null,
      loading: true,
    };
    this.#entries.delete(path);
    this.#entries.set(path, entry);
    entry.pending = this.request(path, { signal: controller.signal }).then(
      data => this.#settle(path, entry, { data, error: null, at: new Date() }),
      error => this.#settle(path, entry, { data: entry.data, error, at: entry.at }),
    );
    this.onChange();
    return entry.pending;
  }

  refresh() {
    return Promise.all([...this.#active].map(path => this.load(path)));
  }

  #settle(path, entry, result) {
    if (this.#entries.get(path) !== entry || entry.controller.signal.aborted) return;
    this.#entries.set(path, { ...result, loading: false });
    this.onChange();
  }

  #prune() {
    for (const path of this.#entries.keys()) {
      if (this.#entries.size <= this.maxCache) break;
      if (!this.#active.has(path)) this.#entries.delete(path);
    }
  }
}
