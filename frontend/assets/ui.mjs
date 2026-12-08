const svgNamespace = "http://www.w3.org/2000/svg";

export function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value !== false && value != null) node.setAttribute(name, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child !== false && child != null) node.append(child instanceof Node ? child : String(child));
  }
  return node;
}

export function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS(svgNamespace, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

export function icon(name) {
  return svg("svg", { class: "icon", "aria-hidden": "true" },
    svg("use", { href: "/dashboard/assets/icons.svg#" + name }));
}

export function button(label, options = {}, glyph) {
  return element("button", { type: "button", class: "button", ...options }, glyph && icon(glyph), label);
}

export function badge(label, tone = "", options = {}) {
  return element("span", { class: "badge " + tone, ...options }, label);
}

export function card(title, content, subtitle, action, options = {}) {
  return element("section", { class: "card", ...options },
    element("div", { class: "card-head" },
      element("div", {}, element("h2", {}, title), subtitle && element("p", { class: "card-subtitle" }, subtitle)),
      action), content);
}

export function body(...children) {
  return element("div", { class: "card-body spaced" }, children);
}

export function listValues(entries) {
  return element("dl", { class: "status-grid" }, entries.map(([label, value]) =>
    element("div", {}, element("dt", {}, label), element("dd", {}, value ?? "—"))));
}

export function table(label, headers, rows) {
  return element("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": label },
    element("table", {}, element("caption", { class: "sr-only" }, label),
      element("thead", {}, element("tr", {}, headers.map(heading => element("th", { scope: "col" }, heading)))),
      element("tbody", {}, rows.map(row => element("tr", {}, row.map((cell, index) =>
        index ? element("td", {}, cell) : element("th", { scope: "row" }, cell)))))));
}

export function strip(text, tone = "", remembered) {
  return element("div", { class: "strip " + tone }, icon(tone ? "alert" : "activity"),
    element("span", {}, text, remembered && element("small", { class: "table-meta" }, remembered)));
}

export function empty(text) {
  return element("p", { class: "empty" }, text);
}

export function selectField(id, label, options, current) {
  const select = element("select", { id, "data-focus": id }, options.map(([value, name]) =>
    element("option", { value }, name)));
  select.value = current == null ? "" : String(current);
  return element("label", { class: "field", for: id }, element("span", {}, label), select);
}
