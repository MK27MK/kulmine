/* kulmine: comments on any page the web app serves. The app adds this script to every page under /pages/, so a page
   takes comments whatever version of the shared component it was stamped with, or none. Comments live in the page's
   store as `comments` (quote: the selected passage, section: the id of its section or "", text: the comment, at: the
   ISO time it was saved) and `replies` (comment: the id it answers, role: "user" or "agent", text, at), the same
   documents as those in a session page's store; the agent reads them with `kulmine page comments` and answers with
   `kulmine page reply`. The page polls the store while it shows, so the agent's answers appear without a reload. */
(function () {
  "use strict";
  var STORE = location.pathname.indexOf("/pages/") === 0 ? decodeURIComponent(location.pathname.slice("/pages/".length)) : null;
  /* The page's own tokens when it defines them, else neutral colours that follow the light or dark scheme. */
  var STYLE = [
    ".k-cm { --cm-bg: var(--bg, light-dark(#f3f4f6, #17181b)); --cm-surface: var(--surface, light-dark(#fff, #222327)); --cm-ink: var(--ink, light-dark(#161a22, #ecebe6)); --cm-muted: var(--muted, light-dark(#5b6372, #a4a6ab)); --cm-line: var(--line, light-dark(#d9dde4, #35373c)); --cm-accent: var(--accent, light-dark(#2f4fd8, #7c9cf0)); --cm-ok: light-dark(#157f3b, #4cc27a); color: var(--cm-ink); font-family: system-ui, -apple-system, \"Segoe UI\", sans-serif; }",
    ".k-cm-bar { display: flex; justify-content: flex-end; padding: 8px max(16px, env(safe-area-inset-right, 0px)) 0; }",
    ".k-cm *, .k-cm *::before, .k-cm *::after { box-sizing: border-box; }",
    ".k-cm-toggle { position: relative; height: 40px; display: flex; align-items: center; gap: 8px; padding: 0 14px; border-radius: 999px; border: 1px solid var(--cm-line); background: var(--cm-surface); color: var(--cm-ink); font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }",
    ".k-cm-toggle svg { width: 20px; height: 20px; }",
    ".k-cm-count { min-width: 20px; height: 20px; padding: 0 6px; border-radius: 999px; background: var(--cm-accent); color: var(--cm-surface); font-size: 12px; font-weight: 600; display: grid; place-items: center; }",
    ".k-cm-count:empty { display: none; }",
    ".k-cm-pop { position: fixed; z-index: 70; height: 40px; padding: 0 16px; border-radius: 999px; border: 0; background: var(--cm-ink); color: var(--cm-surface); font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; box-shadow: 0 6px 18px rgb(0 0 0 / .22); }",
    ".k-cm-panel { position: fixed; top: 0; right: 0; bottom: 0; z-index: 60; width: min(400px, 100vw); display: flex; flex-direction: column; background: var(--cm-bg); border-left: 1px solid var(--cm-line); box-shadow: -12px 0 32px rgb(0 0 0 / .16); font-size: 14px; line-height: 1.45; }",
    ".k-cm-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 12px 12px 18px; border-bottom: 1px solid var(--cm-line); }",
    ".k-cm-head h2 { margin: 0; font-size: 16px; }",
    ".k-cm-icon { width: 40px; height: 40px; display: grid; place-items: center; padding: 0; border-radius: 8px; border: 1px solid var(--cm-line); background: var(--cm-surface); color: var(--cm-ink); cursor: pointer; }",
    ".k-cm-icon svg { width: 18px; height: 18px; }",
    ".k-cm-list { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 12px; }",
    ".k-cm-thread { background: var(--cm-surface); border: 1px solid var(--cm-line); border-radius: 12px; padding: 12px; display: flex; flex-direction: column; gap: 8px; }",
    ".k-cm-thread.k-cm-answered { border-color: color-mix(in srgb, var(--cm-ok) 50%, var(--cm-line)); }",
    ".k-cm-quote { border: 0; border-left: 3px solid var(--cm-accent); background: none; text-align: left; padding: 0 0 0 8px; color: var(--cm-muted); font: inherit; font-size: 13px; cursor: pointer; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }",
    ".k-cm-msg { max-width: 92%; padding: 7px 11px; border-radius: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }",
    ".k-cm-msg.k-cm-user { align-self: flex-end; background: color-mix(in srgb, var(--cm-accent) 16%, var(--cm-surface)); border-top-right-radius: 4px; }",
    ".k-cm-msg.k-cm-agent { align-self: flex-start; background: var(--cm-bg); border: 1px solid var(--cm-line); border-top-left-radius: 4px; }",
    ".k-cm-who { font-size: 12px; color: var(--cm-muted); }",
    ".k-cm-compose { display: flex; gap: 8px; align-items: flex-end; }",
    ".k-cm textarea { width: 100%; min-height: 40px; font: inherit; color: var(--cm-ink); background: var(--cm-bg); border: 1px solid var(--cm-line); border-radius: 8px; padding: 9px 11px; resize: vertical; }",
    ".k-cm-row { display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap; }",
    ".k-cm-btn { height: 40px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--cm-line); background: var(--cm-surface); color: var(--cm-ink); font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; flex: none; }",
    ".k-cm-btn.k-cm-primary { background: var(--cm-accent); border-color: var(--cm-accent); color: var(--cm-surface); }",
    ".k-cm-btn:disabled { opacity: .5; cursor: default; }",
    ".k-cm button:focus-visible, .k-cm textarea:focus-visible { outline: 2px solid var(--cm-ink); outline-offset: 2px; }",
    ".k-cm-empty { color: var(--cm-muted); margin: 0; }",
    "::highlight(k-comment) { background-color: color-mix(in srgb, var(--accent, #2f4fd8) 22%, transparent); }",
    "@media (pointer: coarse) { .k-cm-toggle, .k-cm-pop, .k-cm-icon, .k-cm-btn { min-height: 44px; } }"
  ].join("\n");

  function escapeHtml(text) { return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function readStore() {
    return fetch("/api/page-data?page=" + encodeURIComponent(STORE), { cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (answer) { return answer ? answer.collections : null; }, function () { return null; });
  }

  function mountComments() {
    var comments = [], replies = [], stored = "", draft = null, replyDraftByComment = {}, isOpen = false, panel = null;
    var icon = function (path) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + path + '"/></svg>'; };
    var BUBBLE = "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z", CLOSE = "M6 6l12 12M18 6L6 18";
    var toggle = document.createElement("button");
    toggle.type = "button"; toggle.className = "k-cm k-cm-toggle"; toggle.setAttribute("aria-expanded", "false");
    toggle.innerHTML = icon(BUBBLE) + '<span>Comments</span><span class="k-cm-count"></span>';
    var popup = document.createElement("button");
    popup.type = "button"; popup.className = "k-cm k-cm-pop"; popup.textContent = "Comment"; popup.hidden = true;
    /* The button sits in a bar at the top of the page, in its flow, where it covers no text however the page scrolls. */
    var bar = document.createElement("div");
    bar.className = "k-cm k-cm-bar";
    bar.appendChild(toggle);
    document.body.insertBefore(bar, document.body.firstChild);
    document.body.appendChild(popup);

    function thread(comment) {
      var later = replies.filter(function (reply) { return reply.comment === comment.key; })
        .sort(function (earlier, later) { return String(earlier.at).localeCompare(String(later.at)); });
      return [{ role: "user", text: comment.text }].concat(comment.reply ? [{ role: "agent", text: comment.reply }] : [], later);
    }
    function waiting(comment) { var turns = thread(comment); return turns[turns.length - 1].role !== "agent"; }

    /* The quote's place in the page: the text of its section, or of the body, with whitespace ignored. */
    function quoteRange(comment) {
      var root = (comment.section && document.getElementById(comment.section)) || document.querySelector("main") || document.body;
      var nodes = [], chars = [], walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode: function (node) { return node.parentElement.closest("script, style, .k-cm") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT; } });
      for (var node = walker.nextNode(); node; node = walker.nextNode()) {
        nodes.push(node);
        for (var offset = 0; offset < node.data.length; offset++) if (!/\s/.test(node.data[offset])) chars.push([node, offset, node.data[offset]]);
      }
      var needle = String(comment.quote || "").replace(/\s+/g, ""), needleAt = chars.map(function (char) { return char[2]; }).join("").indexOf(needle);
      if (!needle || needleAt < 0) return null;
      var range = document.createRange(), last = chars[needleAt + needle.length - 1];
      range.setStart(chars[needleAt][0], chars[needleAt][1]);
      range.setEnd(last[0], last[1] + 1);
      return range;
    }
    function highlight() {
      if (!window.CSS || !CSS.highlights || typeof Highlight === "undefined") return;
      var marks = new Highlight();
      comments.concat(draft ? [draft] : []).forEach(function (comment) { var range = quoteRange(comment); if (range) marks.add(range); });
      CSS.highlights.set("k-comment", marks);
    }

    function messageHtml(turn) {
      return '<div class="k-cm-msg k-cm-' + (turn.role === "agent" ? "agent" : "user") + '">' + escapeHtml(turn.text) + "</div>";
    }
    function render() {
      var n_of_waiting = comments.filter(waiting).length;
      toggle.querySelector(".k-cm-count").textContent = n_of_waiting ? String(n_of_waiting) : "";
      toggle.setAttribute("aria-label", n_of_waiting ? "Comments, " + n_of_waiting + " waiting for the agent" : "Comments");
      highlight();
      if (!isOpen) { if (panel) { panel.remove(); panel = null; } return; }
      if (!panel) {
        panel = document.createElement("aside");
        panel.className = "k-cm k-cm-panel"; panel.setAttribute("aria-label", "Comments");
        panel.innerHTML = '<div class="k-cm-head"><h2>Comments</h2><button type="button" class="k-cm-icon" data-act="close" aria-label="Close comments" title="Close (Esc)">' + icon(CLOSE) + '</button></div><div class="k-cm-list"></div>';
        document.body.appendChild(panel);
        panel.addEventListener("click", onClick);
        panel.addEventListener("input", function (event) { var key = event.target.getAttribute("data-reply"); if (key) replyDraftByComment[key] = event.target.value; else if (draft && event.target.id === "k-cm-draft") draft.text = event.target.value; });
        panel.addEventListener("keydown", function (event) {
          if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.target.tagName === "TEXTAREA") {
            event.preventDefault();
            var send = event.target.closest(".k-cm-thread").querySelector('[data-act="reply"], [data-act="save"]');
            if (send) send.click();
          }
        });
      }
      var focused = document.activeElement && panel.contains(document.activeElement) ? (document.activeElement.getAttribute("data-reply") || document.activeElement.id) : "";
      var html = "";
      if (draft) html += '<div class="k-cm-thread"><button type="button" class="k-cm-quote" data-act="show" data-quote="draft">' + escapeHtml(draft.quote) + "</button>" +
        '<textarea id="k-cm-draft" rows="3" aria-label="Your comment" placeholder="What should change here, or what is unclear?">' + escapeHtml(draft.text) + "</textarea>" +
        '<div class="k-cm-row"><button type="button" class="k-cm-btn" data-act="cancel">Cancel</button><button type="button" class="k-cm-btn k-cm-primary" data-act="save">Save</button></div></div>';
      comments.forEach(function (comment) {
        html += '<div class="k-cm-thread' + (waiting(comment) ? "" : " k-cm-answered") + '" data-key="' + escapeHtml(comment.key) + '">' +
          '<button type="button" class="k-cm-quote" data-act="show">' + escapeHtml(comment.quote) + "</button>" +
          thread(comment).map(messageHtml).join("") +
          '<span class="k-cm-who">' + (waiting(comment) ? "Waiting for the agent" : "The agent answered") + "</span>" +
          '<div class="k-cm-compose"><textarea data-reply="' + escapeHtml(comment.key) + '" rows="1" aria-label="Reply" placeholder="Reply…">' + escapeHtml(replyDraftByComment[comment.key] || "") + "</textarea>" +
          '<button type="button" class="k-cm-btn k-cm-primary" data-act="reply">Send</button></div>' +
          '<div class="k-cm-row"><button type="button" class="k-cm-btn" data-act="delete">Delete</button></div></div>';
      });
      if (!html) html = '<p class="k-cm-empty">Select a passage of the page and press Comment: the agent answers here and fixes the cause.</p>';
      panel.querySelector(".k-cm-list").innerHTML = html;
      var again = focused && (panel.querySelector('[data-reply="' + focused + '"]') || document.getElementById(focused));
      if (again) { again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
      else if (draft) panel.querySelector("#k-cm-draft").focus();
    }
    function show(shouldOpen) { isOpen = shouldOpen; toggle.setAttribute("aria-expanded", String(isOpen)); render(); if (!isOpen) toggle.focus({ preventScroll: true }); }

    function apply(collections) {
      var collectionsJson = JSON.stringify(collections || {});
      if (collectionsJson === stored) return;
      stored = collectionsJson;
      var documents = function (name) { return Object.keys((collections || {})[name] || {}).map(function (key) { var doc = collections[name][key]; doc.key = key; return doc; }); };
      comments = documents("comments").sort(function (earlier, later) { return String(earlier.at).localeCompare(String(later.at)); });
      replies = documents("replies");
      render();
    }
    function save(collection, operation, id, doc) {
      return fetch("/api/page-data", { method: "POST", headers: { "Content-Type": "application/json", "X-Kulmine-App": "1" },
        body: JSON.stringify({ page: STORE, collection: collection, operation: operation, id: id, doc: doc }) })
        .then(function (response) { if (!response.ok) throw new Error("the web app answered " + response.status); return response.json(); })
        .then(function (answer) { apply(answer.collections); });
    }
    function poll() { readStore().then(function (collections) { if (collections) apply(collections); }); }

    function onClick(event) {
      var button = event.target.closest("button[data-act]");
      if (!button) return;
      var action = button.getAttribute("data-act"), threadElement = button.closest(".k-cm-thread");
      var key = threadElement && threadElement.getAttribute("data-key");
      if (action === "close") return show(false);
      if (action === "cancel") { draft = null; return render(); }
      if (action === "show") {
        var shown = button.getAttribute("data-quote") === "draft" ? draft : comments.filter(function (comment) { return comment.key === key; })[0];
        var range = shown && quoteRange(shown), target = range && range.startContainer.parentElement;
        if (target) target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
        return;
      }
      var done;
      if (action === "save") {
        var text = (draft.text || "").trim();
        if (!text) { draft = null; return render(); }
        done = save("comments", "add", null, { quote: draft.quote, section: draft.section, text: text, at: new Date().toISOString() })
          .then(function () { draft = null; render(); });
      } else if (action === "reply") {
        var reply = (replyDraftByComment[key] || "").trim();
        if (!reply) return;
        done = save("replies", "add", null, { comment: key, role: "user", text: reply, at: new Date().toISOString() })
          .then(function () { delete replyDraftByComment[key]; render(); });
      } else if (action === "delete") {
        done = replies.filter(function (reply) { return reply.comment === key; })
          .reduce(function (previous, reply) { return previous.then(function () { return save("replies", "delete", reply.key, null); }); }, Promise.resolve())
          .then(function () { return save("comments", "delete", key, null); });
      }
      if (!done) return;
      button.disabled = true;
      done.catch(function (error) { button.disabled = false; button.textContent = "Save failed, retry"; button.title = error.message; });
    }

    /* The selection to comment on: inside the page's content, not in a field or in the comment panel. */
    function selection() {
      var current = getSelection();
      if (!current || current.isCollapsed || !current.rangeCount) return null;
      var range = current.getRangeAt(0), start = range.startContainer.parentElement, quote = current.toString().trim();
      if (!quote || !start || start.closest(".k-cm, textarea, input, [contenteditable]")) return null;
      var section = start.closest("[data-k-section]");
      return { quote: quote.slice(0, 600), section: section && section.id ? section.id : "", rect: range.getBoundingClientRect() };
    }
    /* The Comment button goes below the selection's last line, where it covers no line the user is reading above. */
    function place() {
      var target = !draft && selection();
      if (!target) { popup.hidden = true; return; }
      popup.hidden = false;
      var below = target.rect.bottom + 8;
      popup.style.top = (below + popup.offsetHeight > innerHeight - 8 ? target.rect.top - popup.offsetHeight - 8 : below) + "px";
      popup.style.left = Math.min(Math.max(8, target.rect.left + target.rect.width / 2 - popup.offsetWidth / 2), innerWidth - popup.offsetWidth - 8) + "px";
    }
    document.addEventListener("mouseup", function () { setTimeout(place); });
    document.addEventListener("touchend", function () { setTimeout(place, 300); });
    document.addEventListener("keyup", function (event) { if (event.shiftKey || event.key.indexOf("Arrow") === 0) place(); });
    document.addEventListener("selectionchange", function () { if (getSelection().isCollapsed) popup.hidden = true; });
    addEventListener("scroll", function () { if (!popup.hidden) place(); }, { passive: true });
    document.addEventListener("keydown", function (event) { if (event.key === "Escape" && isOpen) show(false); });
    popup.addEventListener("mousedown", function (event) { event.preventDefault(); });
    popup.addEventListener("click", function () {
      var target = selection();
      if (!target) return;
      draft = { quote: target.quote, section: target.section, text: "" };
      getSelection().removeAllRanges(); popup.hidden = true;
      show(true);
    });
    toggle.addEventListener("click", function () { show(!isOpen); });
    poll();
    setInterval(function () { if (document.visibilityState === "visible") poll(); }, 4000);
  }

  function boot() {
    /* A page shown inside another (a thumbnail on the home page) takes no comments. */
    if (!STORE || window.self !== window.top || document.querySelector(".k-cm-toggle")) return;
    var sheet = document.createElement("style");
    sheet.textContent = STYLE;
    document.head.appendChild(sheet);
    mountComments();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
