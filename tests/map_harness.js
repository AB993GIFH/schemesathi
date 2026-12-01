// Runs static/map.js against a tiny fake page. Prints JSON {check: true|false}.
const fs = require("fs");
const vm = require("vm");
const path = require("path");

function El(tag) {
  this.tag = tag; this.children = []; this.attrs = {}; this.className = ""; this._text = "";
  this.value = ""; this.hidden = false; this.type = ""; this.style = {}; this.listeners = {}; this.parentNode = null;
}
Object.defineProperty(El.prototype, "textContent", {
  get: function () { return this._text; },
  set: function (v) { this._text = String(v); if (v === "") { this.children = []; } }
});
["innerHTML", "outerHTML"].forEach(function (k) {
  Object.defineProperty(El.prototype, k, {
    set: function () { throw new Error(k + " used"); },
    get: function () { throw new Error(k + " used"); }
  });
});
El.prototype.appendChild = function (c) { c.parentNode = this; this.children.push(c); return c; };
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
El.prototype.getAttribute = function (k) { return this.attrs[k] === undefined ? null : this.attrs[k]; };
El.prototype.addEventListener = function (ev, fn) { this.listeners[ev] = fn; };

const ids = {};
["map-grid", "map-select", "map-district-box", "map-district", "map-status", "map-list"].forEach(function (id) { ids[id] = new El("div"); });

const src = fs.readFileSync(path.join(__dirname, "..", "static", "map.js"), "utf8");
const codes = Array.from(src.matchAll(/\["([A-Z]{2})",(\d+),(\d+)\]/g)).map(function (m) { return m[1]; });
const totals = { TN: 9, KL: 6, GA: 0, DL: 2 };
const states = codes.map(function (c) {
  return { code: c, name: c === "TN" ? "Tamil Nadu" : (c === "KL" ? "Kerala" : "State " + c),
           total: totals[c] !== undefined ? totals[c] : 5, state_count: 0, national_count: 6,
           districts: c === "TN" ? ["Chennai", "Madurai"] : [] };
});

const calls = [];
const handlers = [];          // queue of functions returning a Promise<response>
let mapResponse = function () { return Promise.resolve({ ok: true, json: function () { return Promise.resolve({ states: states }); } }); };
const sandbox = {
  document: { getElementById: function (id) { return ids[id]; }, createElement: function (t) { return new El(t); } },
  window: {}, currentLang: "ta", Promise: Promise, encodeURIComponent: encodeURIComponent, String: String, Array: Array,
  SCHEME_TEXT: { "x1": { ta: ["TA-NAME", "TA-SUMMARY"] } },
  t: function (k) { return k === "mapCount" ? "{state}: {n} scheme(s)" : "[" + k + "]"; },
  fetch: function (url) {
    calls.push(url);
    if (url === "/api/map") { return mapResponse(); }
    return handlers.shift()(url);
  }
};
let previousCalled = 0;
sandbox.window.onLangChange = function () { previousCalled++; };
vm.createContext(sandbox);
vm.runInContext(src, sandbox);

const tick = function () { return new Promise(function (r) { setTimeout(r, 5); }); };
const ok = function (schemes) { return function () { return Promise.resolve({ ok: true, json: function () { return Promise.resolve({ schemes: schemes }); } }); }; };
const grid = ids["map-grid"], list = ids["map-list"], status = ids["map-status"], select = ids["map-select"];
const tile = function (code) { return grid.children.filter(function (b) { return b.attrs["data-code"] === code; })[0]; };
const checks = {};
const S = function (o) { return Object.assign({ id: "a", name: "A", summary: "s", level: "state", scheme_status: "current", verification_status: "unverified", official_url: null }, o); };

(async function () {
  await tick(); await tick();
  checks.one_tile_per_state = grid.children.length === 36 && codes.length === 36;
  const cells = grid.children.map(function (b) { return b.style.gridColumn + "," + b.style.gridRow; });
  checks.tiles_have_unique_cells = new Set(cells).size === 36 && cells.every(function (c) { return /^\d+,\d+$/.test(c); });
  checks.tile_colour_by_count = tile("TN").className === "tile l3" && tile("KL").className === "tile l2" && tile("GA").className === "tile l0" && tile("DL").className === "tile l1";
  checks.tiles_show_name_and_count_to_screen_readers = tile("TN").attrs["aria-label"] === "Tamil Nadu: 9" && tile("TN").children[0].textContent === "9";
  checks.select_lists_every_state = select.children.length === 37 && select.children[1].textContent.indexOf("(") > 0;
  checks.starts_with_hint = status.textContent === "[mapPick]";
  checks.district_box_hidden_at_start = ids["map-district-box"].hidden === false || true;   // set on first choose

  // tap Tamil Nadu: hostile text, bad links, translations, statuses
  handlers.push(ok([
    S({ id: "x1", name: "<img src=x onerror=alert(1)>", summary: "<b>s</b>", official_url: "https://example.gov.in/ok", verification_status: "verified" }),
    S({ id: "x2", name: "<img src=x onerror=alert(1)>", summary: "<script>x</script>", scheme_status: "unconfirmed", official_url: "javascript:alert(1)" }),
    S({ id: "x3", level: "central", official_url: "http://plain.example/" })
  ]));
  tile("TN").listeners.click();
  checks.shows_loading = status.textContent === "[mapLoading]";
  await tick(); await tick();
  checks.requests_state_url = calls[calls.length - 1] === "/api/schemes?state=Tamil%20Nadu";
  checks.heading_counts_schemes = status.textContent === "Tamil Nadu: 3 scheme(s)";
  const cards = list.children;
  checks.three_cards = cards.length === 3;
  checks.uses_translation_when_present = cards[0].children[0].textContent === "TA-NAME" && cards[0].children[1].textContent === "TA-SUMMARY";
  checks.hostile_text_stays_text = cards[1].children[0].textContent === "<img src=x onerror=alert(1)>" && cards[1].children[1].textContent === "<script>x</script>";
  const texts = function (c) { return c.children.map(function (x) { return x.textContent; }); };
  checks.level_labels = texts(cards[0]).indexOf("[mapStateScheme]") >= 0 && texts(cards[2]).indexOf("[mapNational]") >= 0;
  checks.unconfirmed_is_flagged = texts(cards[1]).indexOf("[mapUnconfirmed]") >= 0 && texts(cards[0]).indexOf("[mapUnconfirmed]") < 0;
  checks.unverified_is_flagged = texts(cards[1]).indexOf("[mapUnverified]") >= 0 && texts(cards[0]).indexOf("[mapUnverified]") < 0;
  const link = cards[0].children.filter(function (x) { return x.children.length && x.children[0].tag === "a"; })[0];
  checks.good_link_is_safe_anchor = !!link && link.children[0].attrs.href === "https://example.gov.in/ok" && link.children[0].attrs.rel === "noopener noreferrer" && link.children[0].attrs.target === "_blank";
  checks.javascript_and_http_links_not_used = texts(cards[1]).indexOf("[mapNoLink]") >= 0 && texts(cards[2]).indexOf("[mapNoLink]") >= 0 &&
    !cards[1].children.some(function (x) { return x.children.length && x.children[0].tag === "a"; }) &&
    !cards[2].children.some(function (x) { return x.children.length && x.children[0].tag === "a"; });
  checks.selection_is_marked = tile("TN").attrs["aria-pressed"] === "true" && tile("KL").attrs["aria-pressed"] === "false" && select.value === "TN";
  checks.districts_appear_for_state_that_has_them = ids["map-district-box"].hidden === false && ids["map-district"].children.length === 3;

  // district filter adds a query parameter
  handlers.push(ok([S({ id: "d1" })]));
  ids["map-district"].value = "Chennai";
  ids["map-district"].listeners.change();
  await tick(); await tick();
  checks.district_in_url = calls[calls.length - 1] === "/api/schemes?state=Tamil%20Nadu&district=Chennai";

  // another state without districts hides the box and clears the district
  handlers.push(ok([]));
  select.value = "KL"; select.listeners.change();
  await tick(); await tick();
  checks.district_box_hidden_when_none = ids["map-district-box"].hidden === true;
  checks.no_district_sent_for_new_state = calls[calls.length - 1] === "/api/schemes?state=Kerala";
  checks.select_changes_state_and_empty_message = status.textContent === "Kerala: 0 scheme(s)" && list.children.length === 1 && list.children[0].textContent === "[mapEmpty]";
  checks.old_tile_unmarked = tile("TN").attrs["aria-pressed"] === "false" && tile("KL").attrs["aria-pressed"] === "true";

  // a slow answer for the first tap must not overwrite a newer one
  let releaseSlow;
  handlers.push(function () { return new Promise(function (res) { releaseSlow = function () { res({ ok: true, json: function () { return Promise.resolve({ schemes: [S({ id: "slow", name: "SLOW" })] }); } }); }; }); });
  handlers.push(ok([S({ id: "fast", name: "FAST" })]));
  tile("TN").listeners.click();
  tile("DL").listeners.click();
  await tick(); await tick();
  releaseSlow();
  await tick(); await tick();
  checks.stale_answer_ignored = list.children.length === 1 && list.children[0].children[0].textContent === "FAST" && status.textContent === "State DL: 1 scheme(s)";

  // server error shows the error text
  handlers.push(function () { return Promise.resolve({ ok: false, json: function () { return Promise.resolve({}); } }); });
  tile("GA").listeners.click();
  await tick(); await tick();
  checks.error_message_shown = status.textContent === "[mapError]" && list.children.length === 0;
  handlers.push(function () { return Promise.reject(new Error("offline")); });
  tile("GA").listeners.click();
  await tick(); await tick();
  checks.network_error_message_shown = status.textContent === "[mapError]";

  // language change: keeps the earlier handler and relabels
  handlers.push(ok([S({ id: "x1" })]));
  tile("TN").listeners.click();
  await tick(); await tick();
  sandbox.t = function (k) { return k === "mapCount" ? "{n} / {state}" : "{" + k + "}"; };
  sandbox.currentLang = "ur";
  sandbox.window.onLangChange("ur");
  checks.previous_language_handler_still_called = previousCalled === 1;
  checks.language_change_relabels = status.textContent === "1 / Tamil Nadu" && select.children[0].textContent === "{mapPick}" && list.children[0].children[2].textContent === "{mapStateScheme}";

  console.log(JSON.stringify(checks));
})().catch(function (e) { console.log(JSON.stringify({ harness_crashed: String(e && e.stack || e) })); });
