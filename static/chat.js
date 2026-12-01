/* SchemeSathi AI assistant screen. All text from the server is shown with
   textContent, never innerHTML, so a reply cannot inject HTML or scripts. */
(function () {
  "use strict";
  var MAX_HISTORY = 6;
  var history = [];
  var statusMode = null;
  var busy = false;
  var log = document.getElementById("chat-log");
  var input = document.getElementById("chat-input");
  var send = document.getElementById("chat-send");
  var modeLine = document.getElementById("chat-mode");

  function modeLabel(mode) {
    if (mode === "live") { return t("chatLive"); }
    if (mode === "fallback") { return t("chatFallback"); }
    return t("chatDemo");
  }

  function showStatus() {
    modeLine.textContent = statusMode ? modeLabel(statusMode) : "";
  }

  function addMessage(kind, text, mode) {
    var box = document.createElement("div");
    box.className = "msg " + kind;
    if (mode) {
      var tag = document.createElement("div");
      tag.className = "tag " + mode;
      tag.setAttribute("data-mode", mode);
      tag.textContent = modeLabel(mode);
      box.appendChild(tag);
    }
    var body = document.createElement("div");
    body.textContent = text;
    box.appendChild(body);
    log.appendChild(box);
    if (box.scrollIntoView) { box.scrollIntoView({ block: "nearest" }); }
    return box;
  }

  function drop(node) {
    if (node && node.parentNode) { node.parentNode.removeChild(node); }
  }

  function setBusy(on) {
    busy = on;
    send.disabled = on;
  }

  function fail(text, question) {
    addMessage("error", text);
    input.value = question;   // keep the question so it can be sent again
  }

  function ask() {
    var question = input.value.trim();
    if (!question || busy) { return; }
    setBusy(true);
    addMessage("user", question);
    input.value = "";
    var pending = addMessage("pending", t("chatThinking"));
    var payload = { message: question, lang: currentLang, history: history.slice(-MAX_HISTORY) };

    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    })
      .then(function (r) {
        return r.json().then(
          function (data) { return { status: r.status, data: data }; },
          function () { return { status: r.status, data: {} }; }
        );
      })
      .then(function (res) {
        drop(pending);
        if (res.status === 200 && typeof res.data.reply === "string") {
          var box = addMessage("bot", res.data.reply, res.data.mode);
          if (res.data.notice) {
            var note = document.createElement("div");
            note.className = "note";
            note.textContent = res.data.notice;
            box.appendChild(note);
          }
          history.push({ role: "user", text: question }, { role: "assistant", text: res.data.reply });
        } else if (res.status === 429) {
          fail(t("chatTooMany"), question);
        } else if (res.status === 400) {
          fail(t("chatBadInput"), question);
        } else {
          fail(t("chatError"), question);
        }
      })
      .catch(function () {
        drop(pending);
        fail(t("chatError"), question);
      })
      .then(function () { setBusy(false); });
  }

  send.addEventListener("click", ask);

  // Called by setLang() in the page when the language changes.
  window.onLangChange = function () {
    showStatus();
    var tags = log.querySelectorAll(".tag[data-mode]");
    for (var i = 0; i < tags.length; i++) {
      tags[i].textContent = modeLabel(tags[i].getAttribute("data-mode"));
    }
  };

  // Say honestly whether this is live AI or demo mode.
  fetch("/api/chat/status")
    .then(function (r) { return r.json(); })
    .then(function (d) { statusMode = (d.mode === "live") ? "live" : "demo"; showStatus(); })
    .catch(function () {});
})();
