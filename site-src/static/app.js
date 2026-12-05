/* Search, name filters and the random-review button. No dependencies. */
(function () {
  var root = (document.querySelector("[data-root]") || document.body).getAttribute("data-root") || "";
  var records = null;

  function load() {
    if (records) return Promise.resolve(records);
    return fetch(root + "search.json").then(function (r) { return r.json(); }).then(function (d) { records = d; return d; });
  }
  function norm(s) {
    return String(s || "").toLowerCase()
      .replace(/[\u0591-\u05C7]/g, "")                 // Hebrew vowel and cantillation marks
      .replace(/["'\u05F3\u05F4\u2018\u2019\u201C\u201D`]/g, "")  // quotes and gershayim
      .replace(/[\u05DA\u05DD\u05DF\u05E3\u05E5]/g, function (c) { return { "\u05DA": "\u05DB", "\u05DD": "\u05DE", "\u05DF": "\u05E0", "\u05E3": "\u05E4", "\u05E5": "\u05E6" }[c]; })  // final letters
      .replace(/\s+/g, " ").trim();
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  // random review
  document.querySelectorAll("[data-random]").forEach(function (b) {
    b.addEventListener("click", function () {
      load().then(function (d) { location.href = root + "reviews/" + d[Math.floor(Math.random() * d.length)][0] + ".html"; });
    });
  });

  // home search box hands the query to the search page
  var home = document.querySelector("[data-search-form]");
  if (home) home.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = home.q.value.trim();
    try { sessionStorage.setItem("q", q); } catch (_) {}
    location.href = root + "search.html?q=" + encodeURIComponent(q);
  });

  // search page
  var form = document.querySelector("[data-live-search]");
  if (form) {
    var out = document.getElementById("results"), status = document.getElementById("search-status"), input = form.q;
    var intro = status.textContent;
    var fromUrl = new URLSearchParams(location.search).get("q");
    if (fromUrl == null) { try { fromUrl = sessionStorage.getItem("q"); } catch (_) {} }
    input.value = fromUrl || "";
    var run = function () {
      var tokens = norm(input.value).split(" ").filter(Boolean);
      if (!tokens.length) { out.innerHTML = ""; status.textContent = intro; return; }
      load().then(function (d) {
        var hits = [];
        d.forEach(function (r) {
          var f = [norm(r[1]), norm(r[2]), norm(r[3]), norm(r[4])], score = 0, ok = true;
          tokens.forEach(function (t) {
            var s = 0;
            if (f[0].indexOf(t) > -1) s = 4; else if (f[1].indexOf(t) > -1) s = 3; else if (f[2].indexOf(t) > -1) s = 2; else if (f[3].indexOf(t) > -1) s = 1;
            if (!s) ok = false; score += s;
          });
          if (ok) hits.push([score, r]);
        });
        hits.sort(function (a, b) { return b[0] - a[0] || (b[1][7] || 0) - (a[1][7] || 0) || b[1][6] - a[1][6]; });
        status.textContent = hits.length ? (hits.length + " תוצאות" + (hits.length > 60 ? ", מוצגות 60 הראשונות" : "")) : "לא נמצאו ביקורות. כדאי לנסות שם אחר או פחות מילים.";
        out.innerHTML = hits.slice(0, 60).map(function (h) {
          var r = h[1];
          return '<li class="row"><a class="row-cover" tabindex="-1" href="' + root + "reviews/" + r[0] + '.html"><span class="sleeve sm g-' + r[5] + '"><span class="sl-init">' + esc((r[1] || "·").replace(/^the /i, "").charAt(0).toUpperCase()) + "</span></span></a>" +
            '<div class="row-main"><a class="row-title" dir="auto" href="' + root + "reviews/" + r[0] + '.html">' + esc(r[3] || r[2]) + "</a>" +
            '<div class="row-sub"><bdi>' + esc(r[1]) + "</bdi>" + (r[2] ? " :: <bdi>" + esc(r[2]) + "</bdi>" : "") + "</div>" +
            '<div class="row-sub">מאת <bdi>' + esc(r[4]) + "</bdi>" + (r[6] ? ", " + r[6] : "") + "</div></div>" + (r[7] ? '<span class="score">' + r[7] + "</span>" : "") + "</li>";
        }).join("");
      });
    };
    input.addEventListener("input", run);
    form.addEventListener("submit", function (e) { e.preventDefault(); run(); });
    run();
  }

  // type-to-filter on the artist and writer indexes
  var f = document.querySelector("[data-filter]");
  if (f) {
    var scope = document.querySelector(f.getAttribute("data-filter")), empty = scope.querySelector("[data-empty]");
    f.addEventListener("input", function () {
      var t = norm(f.value), shown = 0;
      scope.querySelectorAll("[data-item]").forEach(function (li) {
        var on = !t || norm(li.getAttribute("data-item")).indexOf(t) > -1;
        li.hidden = !on; if (on) shown++;
      });
      scope.querySelectorAll("[data-group]").forEach(function (g) {
        g.hidden = !g.querySelector("[data-item]:not([hidden])");
      });
      if (empty) empty.hidden = shown > 0;
    });
  }
})();
