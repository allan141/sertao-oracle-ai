import { chainPresentation, errorMessage, explorerUrl, transactionUrl } from "./api.mjs";
import { badge, body, button, card, element as el, empty, icon, listValues, selectField, strip, svg, table } from "./ui.mjs";

const tones = {
  Severe: "bad", High: "warn", Moderate: "info", Low: "good",
  Eligible: "good", Ineligible: "", Pending: "info", Processing: "info", Unknown: "warn",
  Confirmed: "good", Reconciled: "good", Blocked: "bad", Failed: "bad",
};
const jobKinds = { indicator: "indicator", benefit: "benefit" };
const stack = (...children) => el("div", { class: "stack" }, children);
const code = (value, attrs = {}) => el("code", { class: "monos", ...attrs }, value ?? "—");
const short = value => typeof value === "string" ? value.slice(0, 9) + "…" + value.slice(-5) : "—";

export function buildView(page, vm) {
  const { t, fmt } = vm;
  const summary = vm.summary.data;
  const regions = summary?.regions ?? [];
  const regionName = regionId => regions.find(({ region }) => region.id === regionId)?.region.name ?? fmt.number(regionId);
  const weekOf = item => fmt.week(item.week_start, item.end_exclusive);
  const state = (value, type = "state") => Object.hasOwn(tones, value)
    ? badge(t(type + value), tones[value], { title: value, "data-state": value })
    : badge(t("noData"));
  const kind = value => Object.hasOwn(jobKinds, value) ? t(jobKinds[value]) : t("operation");
  const timestamp = value => el("time", { class: "time", datetime: value }, fmt.time(value));
  const verified = resource => resource.at ? t("checked") + " " + fmt.time(resource.at) : "";

  function advisory(resource, surface = "local") {
    if (resource.error) {
      const message = t(errorMessage(resource.error, surface));
      return strip(message, "warn", resource.data ? t("remembered") : null);
    }
    if (resource.loading && !resource.data) return strip(t("loading"));
    return null;
  }

  function resourceBody(resource, render, emptyKey, surface) {
    return [advisory(resource, surface), resource.data ? render(resource.data)
      : !resource.loading && !resource.error && emptyKey ? empty(t(emptyKey)) : null];
  }

  function linkTo(view, key, attrs = {}) {
    return el("a", { class: "text-link", href: "#" + view, ...attrs }, t(key), icon("arrow"));
  }

  function receipt(hash, label = t("viewReceipt")) {
    const href = transactionUrl(hash);
    return href ? el("a", { class: "text-link", href, target: "_blank", rel: "noopener noreferrer", title: hash },
      label, icon("external")) : "—";
  }

  function explorer(hash) {
    const href = explorerUrl(hash);
    return href && el("a", { class: "text-link", href, target: "_blank", rel: "noopener noreferrer" },
      t("explorer"), icon("external"));
  }

  function pager(data, offset, target, size) {
    if (!data || (!offset && data.next_offset == null)) return null;
    return el("div", { class: "pager" },
      button(t("previous"), { "data-page-kind": target, "data-offset": Math.max(0, offset - size),
        "data-focus": target + "-previous", disabled: offset === 0 }),
      button(t("next"), { "data-page-kind": target, "data-offset": data.next_offset,
        "data-focus": target + "-next", disabled: data.next_offset == null || data.next_offset > 10000 }),
      data.items.length ? fmt.number(offset + 1) + "–" + fmt.number(offset + data.items.length) : t("noData"));
  }

  function metric(label, value, glyph, note, accent = false) {
    return el("section", { class: "metric" },
      el("h2", { class: "metric-head" }, label, icon(glyph)),
      el("p", { class: "metric-value" + (accent ? " accent" : "") }, value),
      note && el("p", { class: "metric-note" }, note));
  }

  function mm(centi) {
    return centi == null ? "—" : fmt.number(centi / 100) + " mm";
  }

  function days(value) {
    return value == null ? "—" : fmt.number(value) + " " + t(value === 1 ? "day" : "days");
  }

  function celsius(value) {
    return value == null ? "—" : fmt.number(value) + " °C";
  }

  function contractCard(full = false) {
    const data = vm.chain.data;
    const [label, tone] = chainPresentation(vm.chain);
    const activity = vm.jobs.data?.last_activity;
    return card(t(full ? "activeContract" : "operations"), body(
      advisory(vm.chain, "chain"),
      listValues([
        [t("network"), "Stellar Testnet"],
        [t("logicalVersion"), data ? "v" + data.version : "—"],
        [t("ledger"), fmt.number(data?.ledger)],
        ...(full ? [
          [t("protocol"), fmt.number(data?.protocol)],
          [t("contractId"), code(data?.deployment.contract_id)],
          [t("wasm"), code(data?.deployment.wasm_hash)],
          [t("revision"), code(data?.deployment.revision)],
        ] : [
          [t("lastActivity"), activity ? timestamp(activity.at) : "—"],
          [t("transaction"), activity?.tx_hash ? receipt(activity.tx_hash, short(activity.tx_hash)) : "—"],
        ]),
      ]),
      vm.chain.at && el("small", { class: "muted" }, verified(vm.chain)),
      !full && linkTo("operations", "openOperations"),
    ), null, badge([el("span", { class: "dot" }), t(label)], tone), { "data-testid": "chain-card" });
  }

  function climateChart(entries) {
    const measured = entries.filter(({ latest }) => latest?.metrics);
    if (!measured.length) return card(t("chartTitle"), body(empty(t("noGraph"))));
    const charts = [
      ["rainfall", item => item.latest.metrics.rain_centi_mm, mm, Math.max(1, ...measured.map(({ latest }) => latest.metrics.rain_centi_mm))],
      ["dryDays", item => item.latest.metrics.dry_days, days, 7],
    ];
    const figures = charts.map(([key, measure, format, max]) => {
      const rows = measured.map(item => {
        const value = measure(item);
        return el("div", { class: "chart-item" }, item.region.name,
          svg("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true" },
            svg("rect", { width: 100, height: 10, rx: 3, class: "chart-track" }),
            value === 0 ? svg("line", { x1: 0, x2: 0, y1: 2, y2: 8, class: "chart-zero" })
              : svg("rect", { width: value * 100 / max, height: 10, rx: 3, class: "chart-value" })),
          el("strong", {}, format(value)));
      });
      return el("figure", {}, el("figcaption", {}, t(key)), rows);
    });
    return card(t("chartTitle"), body(el("div", { class: "chart-set" }, figures)), t("graphContext"));
  }

  function overview() {
    const latest = regions.map(item => item.latest).filter(Boolean)
      .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];
    const counts = summary?.decision_counts;
    const chain = vm.chain.data;
    return stack(
      advisory(vm.summary),
      el("section", { class: "hero" }, el("div", { class: "hero-content" },
        el("p", { class: "hero-kicker" }, icon("pin"), t("historicalData")),
        el("h2", {}, t("heroTitle")),
        el("p", {}, latest ? t("latestWeek") + " · " + weekOf(latest) : t("heroEmpty")),
        latest && el("p", {}, t("latestAnalysis") + " · ", timestamp(latest.created_at)),
        linkTo("climate", "viewClimate"))),
      el("div", { class: "metric-grid" },
        metric(t("monitored"), fmt.number(summary ? regions.length : null), "pin", t("registeredRegions")),
        metric(t("eligibleDecisions"), fmt.number(counts ? counts.Eligible ?? 0 : null), "check",
          counts ? fmt.number(counts.Ineligible ?? 0) + " " + t("ineligibleDecisions") : null),
        metric(t("confirmedBenefits"), fmt.number(vm.jobs.data?.confirmed_benefits), "gift", t("demoUnits"), true),
        metric(t("activeContract"), chain ? "v" + chain.version : "—", "chain",
          vm.chain.error ? t("remembered") : "Soroban · Testnet", true)),
      advisory(vm.jobs),
      el("div", { class: "split" }, card(t("regionOverview"),
        regions.length ? table(t("regionOverview"), [t("municipality"), t("week"), t("rainfall"), t("risk"), t("eligibility")],
          regions.map(({ region, latest: item }) => [
            el("div", {}, el("a", { href: "#climate", class: "table-button", "data-region": region.id }, region.name),
              el("small", { class: "table-meta" }, region.state)),
            item ? el("span", { class: "nowrap" }, weekOf(item)) : "—",
            mm(item?.metrics?.rain_centi_mm), state(item?.metrics?.risk, "risk"), state(item?.status),
          ])) : body(vm.summary.data ? empty(t("noRegions")) : advisory(vm.summary)),
        t("regionContext")), contractCard()),
      climateChart(regions));
  }

  function climate() {
    const selected = vm.region;
    const pageData = vm.regionHistory?.data;
    const latest = pageData?.items[0] ?? selected?.latest;
    let evidencePanel;
    if (latest?.evidence) {
      evidencePanel = card(t("evidence"), body(listValues([
        [t("evidenceHash"), code(latest.evidence.sha256)],
        [t("rawHash"), code(latest.evidence.raw_sha256)],
        [t("provider"), latest.evidence.provider + " · " + latest.evidence.requested_model.toUpperCase()],
        [t("collected"), timestamp(latest.evidence.collected_at)],
        [t("policy"), "v" + latest.policy_version],
        [t("eligibility"), state(latest.status)],
      ])));
    }
    return stack(advisory(vm.summary), regions.length ? el("div", { class: "toolbar" },
      selectField("region-select", t("municipality"), regions.map(({ region }) => [region.id, region.name + " · " + region.state]),
        selected?.region.id)) : summary && empty(t("noRegions")),
    selected && stack(
      latest ? el("div", { class: "metric-grid" },
        metric(t("rainfall"), mm(latest.metrics?.rain_centi_mm), "climate", weekOf(latest)),
        metric(t("dryDays"), days(latest.metrics?.dry_days), "clock"),
        metric(t("maxTemp"), celsius(latest.metrics?.max_c), "activity"),
        metric(t("risk"), state(latest.metrics?.risk, "risk"), "alert", state(latest.status))) : null,
      card(t("assessments"), [
        advisory(vm.regionHistory) && body(advisory(vm.regionHistory)),
        pageData?.items.length ? table(t("assessments"),
          [t("week"), t("rainfall"), t("dryDays"), t("maxTemp"), t("risk"), t("eligibility"), t("policy")],
          pageData.items.map(item => [
            el("div", { class: "nowrap" }, weekOf(item), el("small", { class: "table-meta" },
              linkTo("insights", "assessment", { "data-decision": item.id }))),
            mm(item.metrics?.rain_centi_mm), days(item.metrics?.dry_days), celsius(item.metrics?.max_c),
            state(item.metrics?.risk, "risk"), state(item.status), "v" + item.policy_version,
          ]))
          : pageData && body(empty(t("noAssessment"))),
        pager(pageData, vm.offsets.region, "region", 12),
      ], selected.region.name + " · " + selected.region.state),
      evidencePanel, climateChart(regions)));
  }

  function decisionControl(id) {
    if (!vm.decisionOptions.length) return null;
    return selectField(id, t("selectedAssessment"), vm.decisionOptions.map(item =>
      [item.id, "#" + item.id + " · " + regionName(item.region_id) + " · " + weekOf(item)]), vm.decision?.id);
  }

  function explanationCard(item) {
    const warning = item.error_code === "gemini_quota_exceeded" ? "geminiQuota"
      : item.error_code === "gemini_key_missing" ? "geminiMissing"
      : item.error_code?.startsWith("gemini_") ? "geminiUnavailable" : null;
    const ai = item.generation_source === "gemini";
    return card(item.headline, body(
      warning && strip(t(warning), "warn"),
      el("div", { class: "operation-row" }, state(item.risk, "risk"), state(item.eligibility_status)),
      el("div", { class: "prose" }, el("p", {}, item.summary),
        el("h3", {}, t("climateFactors")), el("ul", {}, item.risk_factors.map(value => el("li", {}, value))),
        el("h3", {}, t("policy")), el("p", {}, item.policy_explanation),
        el("h3", {}, t("limitations")), el("ul", {}, item.limitations.map(value => el("li", {}, value))),
        el("h3", {}, t("nextSteps")), el("ul", {}, item.recommended_next_steps.map(value => el("li", {}, value)))),
      listValues([
        [t("policy"), "v" + item.policy_version],
        [t("evidenceHash"), code(item.evidence_reference?.sha256)],
        [t("model"), item.model], [t("latency"), fmt.number(item.latency_ms) + " ms"],
      ]),
    ), [timestamp(item.generated_at)], badge(t(ai ? "geminiSource" : "fallbackSource"), ai ? "good" : "info",
      { title: item.generation_source, "data-source": item.generation_source }), { lang: item.language });
  }

  function insights() {
    const explanations = vm.explanations?.data;
    const available = summary?.system?.explanation_actions;
    return stack(advisory(vm.decisions),
      vm.decision && el("div", { class: "toolbar" }, decisionControl("decision-select"),
        selectField("explanation-language", t("explanationLanguage"), [["pt-BR", t("portuguese")], ["en", t("english")]],
          vm.explanationLanguage),
        button(t("requestExplanation"), { "data-explain": true, "data-focus": "request-explanation",
          disabled: !available || vm.actionRunning }, "spark")),
      vm.decision && !available && summary && strip(t("explanationsDisabled")),
      pager(vm.decisions.data, vm.offsets.decisions, "decisions", 20),
      !vm.decision && vm.decisions.data && empty(t("noDecision")),
      vm.actionNotice && strip(t(vm.actionNotice), vm.actionNotice === "explanationSaved" ? "" : "warn"),
      vm.decision && stack(
        !summary?.system.gemini_configured && summary && !explanations?.items.length && strip(t("geminiMissing")),
        advisory(vm.explanations),
        explanations && !explanations.items.length && card(t("explanation"), body(empty(t("noExplanation")))),
        explanations?.items.map(explanationCard),
        pager(explanations, vm.offsets.explanations, "explanations", 12)));
  }

  // The operation and audit views share the stored job and its immutable events.
  function operationLine(operation) {
    return el("div", { class: "operation-row" }, el("h3", {}, kind(operation.kind)), state(operation.state),
      operation.tx_hash && receipt(operation.tx_hash, short(operation.tx_hash)), explorer(operation.tx_hash));
  }

  function recordCard(type, resource) {
    const title = t(type);
    return card(title, body(resourceBody(resource, data => {
      const record = data[type];
      if (!record) return empty(t("absentRecord"));
      return [
        badge(t("verifiedRecord"), resource.error ? "info" : "good"),
        listValues(type === "benefit"
          ? [[t("municipality"), regionName(record.region_id)], [t("benefit"), fmt.number(record.amount) + " " + t("fictionalUnits")],
            [t("policy"), "v" + record.policy_version]]
          : [[t("rainfall"), mm(record.rain_centi_mm)], [t("dryDays"), days(record.dry_days)],
            [t("risk"), state(record.risk, "risk")], [t("policy"), "v" + record.policy_version],
            [t("evidenceHash"), code(record.evidence_ref)]]),
      ];
    }, null, "chain")), verified(resource));
  }

  function eventTable(events, offset) {
    return card(t("jobHistory"), [
      (advisory(events) || events.data && !events.data.items.length)
        && body(advisory(events), events.data && !events.data.items.length && empty(t("noHistory"))),
      events.data?.items.length ? table(t("jobHistory"),
        [t("eventTime"), t("operation"), t("status"), t("attempt"), t("ledger"), t("transaction")],
        events.data.items.map(event => [timestamp(event.at), kind(event.kind),
          el("div", {}, state(event.state), el("small", { class: "table-meta" }, event.code)), fmt.number(event.attempt),
          fmt.number(event.ledger), event.tx_hash ? receipt(event.tx_hash, short(event.tx_hash)) : "—"])) : null,
      pager(events.data, offset, "events", 20),
    ]);
  }

  function operations() {
    const jobs = vm.jobs.data;
    const job = vm.job;
    return stack(el("div", { class: "split" },
      card(t("jobs"), [(advisory(vm.jobs) || jobs && !jobs.items.length)
        && body(advisory(vm.jobs), jobs && !jobs.items.length && empty(t("noJobs"))),
        jobs?.items.length ? table(t("jobs"),
          [t("municipality"), t("week"), t("indicator"), t("benefit")], jobs.items.map(item => [
            el("div", {}, button(regionName(item.region_id), { class: "table-button", "data-job": item.id,
              "data-focus": item.id, "aria-pressed": String(job?.id === item.id) }),
            el("small", { class: "table-meta" }, "#" + item.decision_id)),
            fmt.dates(item.week_start),
            state(item.operations.find(operation => operation.kind === "indicator")?.state),
            state(item.operations.find(operation => operation.kind === "benefit")?.state),
          ])) : null,
        pager(jobs, vm.offsets.jobs, "jobs", 12),
      ]), contractCard(true)),
    job && stack(
      card(t("selectedJob"), body(job.operations.map(operationLine),
        job.operations.some(item => item.state === "Unknown") && strip(t("unknownNote"), "warn"),
        linkTo("audit", "audit", { "data-decision": job.decision_id })), code(job.id)),
      el("div", { class: "record-grid" }, recordCard("indicator", vm.indicator), recordCard("benefit", vm.benefit)),
      eventTable(vm.events, vm.offsets.events)));
  }

  function timeline(items) {
    return el("ol", { class: "timeline" }, items.map(item => el("li", {},
      el("div", { class: "timeline-head" }, el("strong", {}, item.title), item.badge && badge(item.badge, item.tone)),
      item.details, item.at && timestamp(item.at))));
  }

  function audit() {
    const item = vm.decision;
    const historic = vm.historical.data;
    const upgradeTx = historic?.transactions.in_place_upgrade;
    const items = [];
    if (item?.evidence) {
      items.push({ title: t("auditClimate"), at: item.evidence.collected_at, badge: t("localEvent"),
        details: code(item.evidence.sha256) });
    }
    if (item) {
      items.push({ title: t("auditDecision"), at: item.created_at, badge: t("localEvent"),
        details: el("div", { class: "operation-row" }, state(item.status), state(item.metrics?.risk, "risk"),
          t("policy") + " v" + item.policy_version) });
    }
    for (const text of vm.explanations?.data?.items ?? []) {
      items.push({ title: t("auditExplanation"), at: text.generated_at, badge: t("localEvent"),
        details: text.headline + " · " + t(text.generation_source === "gemini" ? "geminiSource" : "fallbackSource") });
    }
    for (const event of vm.auditEvents?.data?.items ?? []) {
      const settled = ["Confirmed", "Reconciled"].includes(event.state);
      items.push({ title: kind(event.kind), at: event.at, badge: t(settled ? "onChain" : "localEvent"),
        tone: settled ? "good" : "", details: el("div", { class: "operation-row" }, state(event.state),
          event.state === "Reconciled" ? t("reconciliation") : event.code,
          event.tx_hash && receipt(event.tx_hash, short(event.tx_hash))) });
    }
    if (upgradeTx) items.push({ title: t("auditUpgrade"), at: upgradeTx.closed_at, badge: t("historicalEvidence"),
      tone: "info", details: receipt(upgradeTx.hash) });
    items.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
    return stack(advisory(vm.decisions), el("div", { class: "toolbar" }, decisionControl("audit-decision")),
      pager(vm.decisions.data, vm.offsets.decisions, "decisions", 20),
      !item && vm.decisions.data && empty(t("noDecision")),
      advisory(vm.auditJobs), advisory(vm.auditEvents), advisory(vm.explanations), advisory(vm.historical),
      card(t("timeline"), body(items.length ? timeline(items) : empty(t("noHistory")))),
      pager(vm.auditEvents?.data, vm.offsets.auditEvents, "auditEvents", 20));
  }

  function upgrade() {
    return stack(resourceBody(vm.historical, evidence => {
      const tx = evidence.transactions.in_place_upgrade;
      return [
        card(t("versions"), body(
          listValues([[t("contractId"), code(evidence.contract_id)], [t("transaction"),
            el("span", { class: "operation-row" }, receipt(tx.hash, short(tx.hash)), explorer(tx.hash))],
            [t("ledger"), fmt.number(tx.ledger)], [t("status"), t("inPlace")]]),
          el("div", { class: "versions" }, ["before", "after"].map(when =>
            el("section", { class: "version-block" }, el("h3", {}, "v" + evidence.versions[when].logical),
              el("div", { class: "kv" }, el("small", {}, t("wasm")), code(evidence.versions[when].wasm_sha256),
                el("small", {}, t("revision")), code(evidence.versions[when].artifact_revision)))))),
        t("historicalNote"), badge(t("historicalEvidence"), "info")),
        el("div", { class: "two-up" },
          card(t("timeline"), body(timeline([
            { title: t("beforeUpgrade"), at: evidence.timeline.before.observed_at },
            { title: t("duringUpgrade"), at: evidence.timeline.during.observed_at, details: t("staleNote") },
            { title: t("afterUpgrade"), at: evidence.timeline.after.observed_at, details: t("recovered") },
          ]))),
          card(t("upgradeHistory"), body(
            evidence.caatinga.history.map(entry => listValues([
              [t("contractId"), code(entry.contractId)], [t("wasm"), code(entry.wasmHash)],
              [t("status"), entry.upgradeType], [t("eventTime"), timestamp(entry.supersededAt)],
            ])),
            el("p", {}, t("preservedIndicator"), " · ", receipt(evidence.preserved.indicator.hash)),
            el("p", {}, t("preservedBenefit"), " · ",
              fmt.number(evidence.preserved.benefit.record.amount) + " " + t("fictionalUnits"),
              " · ", receipt(evidence.preserved.benefit.hash)),
          ))),
      ];
    }, "noHistory"));
  }

  function system() {
    const config = summary?.system;
    return stack(el("div", { class: "two-up" },
      card(t("system"), body(advisory(vm.health), advisory(vm.ready), listValues([
        [t("health"), vm.health.data?.status === "ok" ? badge(t("healthy"), "good") : "—"],
        [t("readiness"), vm.ready.error ? badge(t(errorMessage(vm.ready.error)), "warn")
          : vm.ready.data?.status === "ready" ? badge(t("ready"), "good") : "—"],
        [t("artifact"), vm.ready.data?.artifact_revision ? code(vm.ready.data.artifact_revision) : "—"],
        [t("checked"), fmt.time(vm.health.at)],
      ]))), contractCard(true)),
    card(t("settings"), body(advisory(vm.summary), config ? listValues([
      [t("provider"), config.weather_provider],
      [t("dataset"), config.weather_dataset.toUpperCase()],
      [t("policy"), "v" + config.policy_version],
      [t("model"), config.gemini_model ?? t("noData")],
      [t("geminiSource"), t(config.gemini_configured ? "configured" : "notConfigured")],
      [t("actions"), t(config.explanation_actions ? "enabled" : "disabled")],
    ]) : null)));
  }

  return { overview, climate, insights, operations, audit, upgrade, system }[page]();
}
