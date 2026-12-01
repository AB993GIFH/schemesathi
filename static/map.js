/* SchemeSathi map: a tile map of Indian states and union territories.
   Every piece of server text is shown with textContent, never as HTML. */
(function () {
  "use strict";
  // [code, column, row]. A tile map is a simple picture of India, not a to-scale map.
  var LAYOUT = [
    ["LA",3,0],["JK",2,1],["HP",3,1],["PB",2,2],["CH",3,2],["UK",4,2],["SK",7,2],["AR",9,2],
    ["RJ",1,3],["HR",2,3],["DL",3,3],["UP",4,3],["BR",6,3],["AS",8,3],["NL",9,3],
    ["GJ",1,4],["MP",3,4],["CG",4,4],["JH",5,4],["WB",6,4],["ML",8,4],["MN",9,4],
    ["DH",1,5],["MH",3,5],["TS",4,5],["OD",5,5],["TR",8,5],["MZ",9,5],
    ["GA",2,6],["KA",3,6],["AP",4,6],["AN",7,6],
    ["KL",3,7],["TN",4,7],["PY",5,7],["LD",1,7]
  ];
  var grid = document.getElementById("map-grid");
  var select = document.getElementById("map-select");
  var districtBox = document.getElementById("map-district-box");
  var districtSelect = document.getElementById("map-district");
  var statusEl = document.getElementById("map-status");
  var listEl = document.getElementById("map-list");
  var byCode = {}, states = [], current = null, lastSchemes = null, token = 0;

  function level(total) { return total === 0 ? 0 : (total <= 3 ? 1 : (total <= 6 ? 2 : 3)); }
  function make(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) { el.className = cls; }
    if (text !== undefined) { el.textContent = text; }
    return el;
  }

  function buildTiles() {
    grid.textContent = "";
    LAYOUT.forEach(function (cell) {
      var st = byCode[cell[0]];
      if (!st) { return; }
      var b = make("button", "tile l" + level(st.total), st.code);
      b.type = "button";
      b.style.gridColumn = String(cell[1] + 1);
      b.style.gridRow = String(cell[2] + 1);
      b.setAttribute("aria-label", st.name + ": " + st.total);
      b.setAttribute("aria-pressed", "false");
      b.setAttribute("data-code", st.code);
      b.appendChild(make("small", "", String(st.total)));
      b.addEventListener("click", function () { choose(st.code); });
      grid.appendChild(b);
    });
  }

  function buildSelect() {
    select.textContent = "";
    var first = make("option", "", t("mapPick"));
    first.value = "";
    select.appendChild(first);
    states.forEach(function (st) {
      var o = make("option", "", st.name + " (" + st.total + ")");
      o.value = st.code;
      select.appendChild(o);
    });
    select.value = current ? current.code : "";
  }

  function buildDistricts() {
    districtSelect.textContent = "";
    districtSelect.value = "";                 // never carry a district over to another state
    var list = current ? current.districts : [];
    districtBox.hidden = list.length === 0;
    if (!list.length) { return; }
    var all = make("option", "", t("mapAllDistricts"));
    all.value = "";
    districtSelect.appendChild(all);
    list.forEach(function (d) { var o = make("option", "", d); o.value = d; districtSelect.appendChild(o); });
  }

  function markSelected() {
    grid.children.forEach(function (b) {
      b.setAttribute("aria-pressed", current && b.getAttribute("data-code") === current.code ? "true" : "false");
    });
  }

  function line(box, text, cls) { box.appendChild(make("p", "note " + (cls || ""), text)); }

  function card(s) {
    var texts = (typeof SCHEME_TEXT !== "undefined" && SCHEME_TEXT[s.id] && SCHEME_TEXT[s.id][currentLang]) || [s.name, s.summary];
    var box = make("div", "card");
    box.appendChild(make("h3", "", texts[0]));
    box.appendChild(make("p", "", texts[1]));
    line(box, s.level === "central" ? t("mapNational") : t("mapStateScheme"));
    if (s.scheme_status !== "current") { line(box, t("mapUnconfirmed"), "warn"); }
    if (s.verification_status !== "verified") { line(box, t("mapUnverified")); }
    if (typeof s.official_url === "string" && /^https:\/\//.test(s.official_url)) {
      var p = make("p", "note");
      var a = make("a", "", t("mapOfficial"));
      a.setAttribute("href", s.official_url);
      a.setAttribute("target", "_blank");
      a.setAttribute("rel", "noopener noreferrer");
      p.appendChild(a);
      box.appendChild(p);
    } else {
      line(box, t("mapNoLink"));
    }
    return box;
  }

  function renderList() {
    listEl.textContent = "";
    statusEl.textContent = t("mapCount").replace("{state}", current.name).replace("{n}", String(lastSchemes.length));
    if (!lastSchemes.length) { listEl.appendChild(make("div", "card", t("mapEmpty"))); }
    lastSchemes.forEach(function (s) { listEl.appendChild(card(s)); });
  }

  function load() {
    var mine = ++token;
    statusEl.textContent = t("mapLoading");
    var url = "/api/schemes?state=" + encodeURIComponent(current.name);
    if (districtSelect.value) { url += "&district=" + encodeURIComponent(districtSelect.value); }
    fetch(url)
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("bad status")); })
      .then(function (data) {
        if (mine !== token) { return; }          // a newer tap replaced this one
        lastSchemes = Array.isArray(data.schemes) ? data.schemes : [];
        renderList();
      })
      .catch(function () {
        if (mine !== token) { return; }
        lastSchemes = null;
        listEl.textContent = "";
        statusEl.textContent = t("mapError");
      });
  }

  function choose(code) {
    current = byCode[code] || null;
    markSelected();
    select.value = current ? current.code : "";
    buildDistricts();
    if (current) { load(); } else { token++; lastSchemes = null; listEl.textContent = ""; statusEl.textContent = t("mapPick"); }
  }

  function refresh() {
    buildSelect();
    if (current) {
      var keep = districtSelect.value;
      buildDistricts();
      districtSelect.value = keep;
      if (lastSchemes) { renderList(); }
    } else if (states.length) {
      statusEl.textContent = t("mapPick");
    }
  }

  select.addEventListener("change", function () { choose(select.value); });
  districtSelect.addEventListener("change", function () { if (current) { load(); } });

  var previous = window.onLangChange;           // keep the chat screen's handler
  window.onLangChange = function (code) {
    if (previous) { previous(code); }
    refresh();
  };

  fetch("/api/map")
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("bad status")); })
    .then(function (data) {
      states = data.states || [];
      states.forEach(function (st) { byCode[st.code] = st; });
      buildTiles();
      buildSelect();
      statusEl.textContent = t("mapPick");
    })
    .catch(function () { statusEl.textContent = t("mapError"); });
})();
