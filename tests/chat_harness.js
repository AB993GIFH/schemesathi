// Runs static/chat.js against a tiny fake page. Prints JSON {check: true|false}.
const fs = require("fs");
const vm = require("vm");
const path = require("path");

function El(tag) {
  this.tag = tag; this.children = []; this.attrs = {}; this.className = "";
  this.textContent = ""; this.value = ""; this.disabled = false;
  this.listeners = {}; this.parentNode = null;
}
// Any use of innerHTML is a failure: it would allow HTML injection.
["innerHTML", "outerHTML"].forEach(function (k) {
  Object.defineProperty(El.prototype, k, {
    set: function () { throw new Error(k + " used"); },
    get: function () { throw new Error(k + " used"); }
  });
});
El.prototype.appendChild = function (c) { c.parentNode = this; this.children.push(c); return c; };
El.prototype.removeChild = function (c) {
  const i = this.children.indexOf(c);
  if (i < 0) { throw new Error("NotFoundError"); }
  this.children.splice(i, 1); c.parentNode = null; return c;
};
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
El.prototype.getAttribute = function (k) { return this.attrs[k] === undefined ? null : this.attrs[k]; };
El.prototype.addEventListener = function (ev, fn) { this.listeners[ev] = fn; };
El.prototype.scrollIntoView = function () {};
El.prototype.querySelectorAll = function (sel) {   // supports ".tag[data-mode]"
  const out = [];
  (function walk(n) {
    n.children.forEach(function (c) {
      if (c.className.split(" ").indexOf("tag") >= 0 && c.attrs["data-mode"] !== undefined) { out.push(c); }
      walk(c);
    });
  })(this);
  return out;
};

const ids = {};
["chat-log", "chat-input", "chat-send", "chat-mode"].forEach(function (id) { ids[id] = new El("div"); });
const calls = [];
let nextResponses = [];
let neverResolve = false;

const sandbox = {
  document: { getElementById: function (id) { return ids[id]; }, createElement: function (t) { return new El(t); } },
  window: {},
  currentLang: "ta",
  t: function (k) { return "[" + k + "]"; },
  JSON: JSON, Promise: Promise,
  fetch: function (url, opts) {
    calls.push({ url: url, opts: opts });
    if (url === "/api/chat/status") {
      return Promise.resolve({ status: 200, json: function () { return Promise.resolve({ mode: "demo" }); } });
    }
    if (neverResolve) { return new Promise(function () {}); }
    const next = nextResponses.shift();
    if (next === "network") { return Promise.reject(new Error("offline")); }
    return Promise.resolve({
      status: next.status,
      json: function () { return next.badJson ? Promise.reject(new Error("bad json")) : Promise.resolve(next.body || {}); }
    });
  }
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "static", "chat.js"), "utf8"), sandbox);

const tick = function () { return new Promise(function (r) { setTimeout(r, 5); }); };
async function ask(text, response) {
  if (response !== undefined) { nextResponses.push(response); }
  ids["chat-input"].value = text;
  ids["chat-send"].listeners.click();
  await tick(); await tick(); await tick();
}
const log = ids["chat-log"];
const last = function () { return log.children[log.children.length - 1]; };
const kinds = function () { return log.children.map(function (c) { return c.className; }); };
const checks = {};

(async function () {
  await tick();
  checks.status_shows_demo = ids["chat-mode"].textContent === "[chatDemo]";

  const evil = "<img src=x onerror=alert(1)>";
  await ask("hello <b>", { status: 200, body: { reply: evil, mode: "live", notice: "Heads up <script>x</script>" } });
  let post = calls.filter(function (c) { return c.url === "/api/chat"; })[0];
  let payload = JSON.parse(post.opts.body);
  checks.posts_json_with_lang = post.opts.method === "POST" && payload.message === "hello <b>" && payload.lang === "ta" && payload.history.length === 0;
  let bot = last();
  checks.reply_is_plain_text = bot.children[1].textContent === evil;
  checks.tag_says_live = bot.children[0].textContent === "[chatLive]" && bot.children[0].attrs["data-mode"] === "live";
  checks.notice_is_plain_text = bot.children[2].textContent === "Heads up <script>x</script>";
  checks.pending_removed = kinds().every(function (k) { return k.indexOf("pending") < 0; });
  checks.send_enabled_and_input_cleared = ids["chat-send"].disabled === false && ids["chat-input"].value === "";

  await ask("second", { status: 200, body: { reply: "ok", mode: "fallback", notice: null } });
  payload = JSON.parse(calls[calls.length - 1].opts.body);
  checks.history_sent = payload.history.length === 2 && payload.history[0].role === "user" && payload.history[1].role === "assistant" && payload.history[1].text === evil;
  checks.fallback_tag = last().children[0].textContent === "[chatFallback]" && last().children[0].className === "tag fallback";

  await ask("q429", { status: 429, body: { error: "slow" } });
  checks.rate_limit_message = last().className === "msg error" && last().children[0].textContent === "[chatTooMany]" && ids["chat-input"].value === "q429";
  await ask("q400", { status: 400, body: { error: "bad" } });
  checks.bad_input_message = last().children[0].textContent === "[chatBadInput]" && ids["chat-input"].value === "q400";
  await ask("q500", { status: 500, body: {} });
  checks.server_error_message = last().children[0].textContent === "[chatError]";
  await ask("qnet", "network");
  checks.network_error_message = last().children[0].textContent === "[chatError]" && ids["chat-send"].disabled === false;
  await ask("qjson", { status: 200, badJson: true });
  checks.unreadable_reply_message = last().children[0].textContent === "[chatError]";
  checks.no_pending_left = kinds().every(function (k) { return k.indexOf("pending") < 0; });

  const before = calls.length;
  await ask("   ");
  checks.blank_question_ignored = calls.length === before;

  for (let i = 0; i < 6; i++) { await ask("more " + i, { status: 200, body: { reply: "r" + i, mode: "demo" } }); }
  payload = JSON.parse(calls[calls.length - 1].opts.body);
  checks.history_capped_at_6 = payload.history.length === 6;

  sandbox.t = function (k) { return "{" + k + "}"; };
  sandbox.window.onLangChange();
  const tags = log.querySelectorAll(".tag[data-mode]");
  checks.language_change_relabels = tags.length > 0 && tags.every(function (x) { return /^\{chat/.test(x.textContent); }) && ids["chat-mode"].textContent === "{chatDemo}";

  neverResolve = true;
  const n = calls.length;
  ids["chat-input"].value = "one"; ids["chat-send"].listeners.click();
  ids["chat-input"].value = "two"; ids["chat-send"].listeners.click();
  await tick();
  checks.double_click_sends_once = calls.length === n + 1 && ids["chat-send"].disabled === true;

  console.log(JSON.stringify(checks));
})().catch(function (e) { console.log(JSON.stringify({ harness_crashed: String(e) })); });
