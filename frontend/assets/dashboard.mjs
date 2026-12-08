import { Resources, chainPresentation, errorMessage, explainDecision, isDecisionId, isHash, paths, singleAction } from "./api.mjs";
import { formatters, translate } from "./i18n.mjs";
import { badge, button, element as el, icon } from "./ui.mjs";
import { buildView } from "./views.mjs";

const pages = [
  ["overview", "grid"], ["climate", "climate"], ["insights", "spark"], ["operations", "chain"], ["audit", "audit"],
  ["upgrade", "upgrade"], ["system", "system"],
];
const pageNames = new Set(pages.map(([name]) => name));
const get = id => document.getElementById(id);
const blank = { data: null, loading: false, error: null, at: null };
const utcDate = /^\d{4}-\d{2}-\d{2}$/;
const state = {
  language: "pt-BR", explanationLanguage: "pt-BR", page: "overview",
  regionId: null, decisionId: null, jobId: null, openFor: null, actionRunning: false, actionNotice: null,
  offsets: { region: 0, decisions: 0, explanations: 0, jobs: 0, events: 0, auditEvents: 0 },
};
const submitExplanation = singleAction(explainDecision);
const pool = new Resources(schedule);
const t = key => translate(state.language, key);
const read = path => path ? pool.get(path) : blank;
let syncScheduled = false;
let connectionLabel;
let dashboardModel;

function plan() {
  const needed = new Set([paths.summary, paths.chain]);
  const load = path => {
    if (path) needed.add(path);
    return read(path);
  };
  const summary = read(paths.summary);
  const vm = {
    t, fmt: formatters(state.language), summary, chain: read(paths.chain), language: state.language,
    explanationLanguage: state.explanationLanguage, offsets: state.offsets, actionRunning: state.actionRunning,
    actionNotice: state.actionNotice, jobs: blank, decisions: blank, auditJobs: blank, auditEvents: blank,
    explanations: blank, historical: blank, regionHistory: blank, decisionOptions: [],
  };
  if (state.page === "overview") vm.jobs = load(paths.jobs());
  if (state.page === "climate") {
    const regions = summary.data?.regions ?? [];
    vm.region = regions.find(item => item.region.id === state.regionId) ?? regions[0];
    if (vm.region) vm.regionHistory = load(paths.region(vm.region.region.id, state.offsets.region));
  }
  if (state.page === "insights" || state.page === "audit") {
    vm.decisions = load(paths.decisions(state.offsets.decisions));
    vm.decisionOptions = vm.decisions.data?.items ?? [];
    vm.decision = vm.decisionOptions.find(item => item.id === state.decisionId);
    if (!vm.decision && isDecisionId(state.decisionId)) {
      const explicit = load(paths.decision(state.decisionId));
      if (explicit.data) {
        vm.decision = explicit.data;
        vm.decisionOptions = [explicit.data, ...vm.decisionOptions];
      } else if (explicit.error) {
        vm.decision = vm.decisionOptions[0];
      }
    } else {
      vm.decision ??= vm.decisionOptions[0];
    }
    if (vm.decision) {
      vm.explanationPath = paths.explanations(vm.decision.id, state.explanationLanguage,
        state.page === "insights" ? state.offsets.explanations : 0);
      vm.explanations = load(vm.explanationPath);
    }
  }
  if (state.page === "operations") {
    vm.jobs = load(paths.jobs(state.offsets.jobs));
    const items = vm.jobs.data?.items ?? [];
    vm.job = items.find(item => item.id === state.jobId) ?? items[0];
    if (vm.job) {
      vm.events = load(paths.jobHistory(vm.job.id, state.offsets.events));
      if (utcDate.test(vm.job.week_start)) {
        vm.indicator = load(paths.indicator(vm.job.region_id, vm.job.week_start));
        vm.benefit = load(paths.benefit(vm.job.beneficiary_id, vm.job.week_start));
      }
      vm.indicator ??= blank;
      vm.benefit ??= blank;
    }
  }
  if (state.page === "audit" || state.page === "upgrade") vm.historical = load(paths.historical);
  if (state.page === "audit" && vm.decision) {
    vm.auditJobs = load(paths.auditJobs(vm.decision.id));
    const jobs = vm.auditJobs.data?.items ?? [];
    const job = jobs.find(item => item.id === state.jobId) ?? jobs[0];
    if (job) vm.auditEvents = load(paths.jobHistory(job.id, state.offsets.auditEvents));
  }
  if (state.page === "system") {
    vm.health = load(paths.health);
    vm.ready = load(paths.ready);
  }
  return { needed, vm };
}

function translateShell() {
  document.documentElement.lang = state.language;
  for (const node of document.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
  for (const node of document.querySelectorAll("[data-aria]")) node.setAttribute("aria-label", t(node.dataset.aria));
  get("lang-pt").setAttribute("aria-pressed", String(state.language === "pt-BR"));
  get("lang-en").setAttribute("aria-pressed", String(state.language === "en"));
  const nav = group => el("div", { class: "nav-group" },
    el("p", { class: "nav-caption" }, t(group === 0 ? "monitoring" : "systemGroup")),
    pages.slice(group === 0 ? 0 : 5, group === 0 ? 5 : undefined).map(([name, glyph]) =>
      el("a", { class: "nav-link", href: "#" + name, "data-focus": "nav-" + name,
        "aria-current": state.page === name ? "page" : null }, icon(glyph), t(name === "climate" ? "climateNav" : name))));
  get("navigation").replaceChildren(nav(0), nav(1));
}

function draw(vm) {
  const previousFocus = document.activeElement?.dataset.focus;
  const [label, tone] = chainPresentation(vm.chain);
  const currentLabel = t(label);
  if (connectionLabel !== currentLabel) {
    get("connection").replaceChildren(badge([el("span", { class: "dot" }), currentLabel], tone));
    connectionLabel = currentLabel;
  }
  for (const nav of get("navigation").querySelectorAll("a")) {
    if (nav.hash === "#" + state.page) nav.setAttribute("aria-current", "page");
    else nav.removeAttribute("aria-current");
  }
  document.title = t(state.page) + " · Sertão Oracle AI";
  get("page-header").replaceChildren(el("div", { class: "page-header" },
    el("div", { class: "page-heading" }, el("h1", {}, t(state.page)), el("p", {}, t(state.page + "Intro"))),
    el("div", { class: "page-actions" },
      vm.summary.at && el("span", { class: "updated" }, t("checked") + " " + vm.fmt.time(vm.summary.at)),
      button(t("refresh"), { id: "refresh", "data-focus": "refresh" }, "refresh"))));
  get("view").replaceChildren(buildView(state.page, vm));
  if (previousFocus && document.activeElement === document.body) {
    document.querySelector('[data-focus="' + CSS.escape(previousFocus) + '"]')?.focus({ preventScroll: true });
  }
}

function schedule() {
  if (syncScheduled) return;
  syncScheduled = true;
  queueMicrotask(() => {
    syncScheduled = false;
    const { needed, vm } = plan();
    dashboardModel = vm;
    pool.activate(needed);
    draw(vm);
  });
}

async function refresh(announce = false) {
  if (refresh.running) return;
  refresh.running = true;
  if (announce) get("announcement").textContent = t("refreshing");
  try {
    await pool.refresh();
  } finally {
    refresh.running = false;
    if (announce) get("announcement").textContent = t("refreshed");
  }
}

function closeMenu() {
  get("menu-toggle").setAttribute("aria-expanded", "false");
  get("navigation").classList.remove("open");
}

function navigate(focus = false) {
  const fragment = location.hash.slice(1);
  state.page = pageNames.has(fragment) ? fragment : "overview";
  closeMenu();
  schedule();
  if (focus) {
    window.scrollTo(0, 0);
    get("content").focus({ preventScroll: true });
  }
}

function changeLanguage(language) {
  state.language = language;
  state.explanationLanguage = language;
  state.offsets.explanations = 0;
  state.offsets.auditEvents = 0;
  translateShell();
  schedule();
}

function setDecision(value) {
  state.decisionId = isDecisionId(value) ? value : null;
  state.actionNotice = null;
  state.offsets.explanations = 0;
  state.offsets.auditEvents = 0;
}

function openExplanation() {
  if (!dashboardModel?.summary.data?.system.explanation_actions || !dashboardModel.decision || state.actionRunning) return;
  const decision = dashboardModel.decision;
  state.openFor = { id: decision.id, language: state.explanationLanguage };
  get("explanation-context").textContent =
    t("decision") + " #" + decision.id + " · " + t(state.explanationLanguage === "en" ? "english" : "portuguese");
  get("local-token").value = "";
  get("explanation-message").textContent = "";
  get("explanation-dialog").showModal();
  get("local-token").focus();
}

get("explanation-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (state.actionRunning || !state.openFor) return;
  const { id, language } = state.openFor;
  const token = get("local-token").value;
  get("local-token").value = "";
  state.actionRunning = true;
  state.actionNotice = null;
  get("confirm-explanation").disabled = true;
  get("cancel-explanation").disabled = true;
  get("explanation-message").textContent = t("sending");
  try {
    await submitExplanation(id, language, token);
    state.offsets.explanations = 0;
    state.actionNotice = "explanationSaved";
    const path = paths.explanations(id, language);
    pool.load(path, true);
    get("explanation-dialog").close();
    get("announcement").textContent = t("explanationSaved");
  } catch (error) {
    get("explanation-message").textContent = t(errorMessage(error));
    get("local-token").focus();
  } finally {
    state.actionRunning = false;
    get("confirm-explanation").disabled = false;
    get("cancel-explanation").disabled = false;
    schedule();
  }
});

get("cancel-explanation").addEventListener("click", () => get("explanation-dialog").close());
get("explanation-dialog").addEventListener("cancel", event => {
  if (state.actionRunning) event.preventDefault();
});
get("explanation-dialog").addEventListener("close", () => {
  state.openFor = null;
  get("local-token").value = "";
});

document.addEventListener("click", event => {
  const target = event.target.closest("button, a");
  if (!target) return;
  if (target.matches(".skip")) {
    event.preventDefault();
    get("content").focus();
    return;
  }
  if (target.id === "menu-toggle") {
    const next = target.getAttribute("aria-expanded") !== "true";
    target.setAttribute("aria-expanded", String(next));
    get("navigation").classList.toggle("open", next);
  } else if (target.closest("#navigation")) {
    closeMenu();
  } else if (target.id === "refresh") {
    refresh(true);
  } else if (target.id === "lang-pt" || target.id === "lang-en") {
    changeLanguage(target.id === "lang-en" ? "en" : "pt-BR");
  } else if (Object.hasOwn(target.dataset, "explain")) {
    openExplanation();
  } else if (target.dataset.region) {
    state.regionId = Number(target.dataset.region);
    state.offsets.region = 0;
    schedule();
  } else if (target.dataset.decision) {
    setDecision(Number(target.dataset.decision));
    schedule();
  } else if (isHash(target.dataset.job)) {
    state.jobId = target.dataset.job;
    state.offsets.events = 0;
    schedule();
  } else if (Object.hasOwn(state.offsets, target.dataset.pageKind) && target.dataset.offset != null) {
    const offset = Number(target.dataset.offset);
    if (!Number.isSafeInteger(offset) || offset < 0 || offset > 10000) return;
    state.offsets[target.dataset.pageKind] = offset;
    if (target.dataset.pageKind === "decisions") setDecision(null);
    if (target.dataset.pageKind === "jobs") {
      state.jobId = null;
      state.offsets.events = 0;
    }
    schedule();
  }
});

get("view").addEventListener("change", event => {
  const target = event.target;
  if (target.id === "region-select") {
    state.regionId = Number(target.value);
    state.offsets.region = 0;
  } else if (target.id === "decision-select" || target.id === "audit-decision") {
    setDecision(Number(target.value));
  } else if (target.id === "explanation-language" && ["pt-BR", "en"].includes(target.value)) {
    state.explanationLanguage = target.value;
    state.offsets.explanations = 0;
    state.actionNotice = null;
  } else {
    return;
  }
  schedule();
});

window.addEventListener("hashchange", () => navigate(true));
window.addEventListener("online", () => refresh());
window.setInterval(() => {
  if (document.visibilityState === "visible") refresh();
}, 60_000);

translateShell();
navigate();
