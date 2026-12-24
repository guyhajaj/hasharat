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

  // records: [id, artist (show title for live reviews), album, editorial title, writer, genre, review year, rating, release year, has-cover (0/1), date, art, genre label, live (0/1)]
  function hdate(iso) {
    if (!iso) return "";
    var d = new Date(iso + "T12:00:00Z");
    try { return d.toLocaleDateString("he-IL", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }); } catch (_) { return iso; }
  }
  function dirOf(s) { var m = /[A-Za-z\u0590-\u05ff]/.exec(s || ""); return m && m[0] <= "z" ? "ltr" : "rtl"; }
  function work(r) { return '<span class="work" dir="' + (r[13] ? "rtl" : dirOf(r[1])) + '"><bdi>' + esc(r[1]) + "</bdi>" + (r[2] ? " \u2013 <bdi>" + esc(r[2]) + "</bdi>" : "") + "</span>"; }
  function sleeve(r, small, big) {
    var a = (r[11] || "0,200,30,50,40").split(",");
    return '<span class="sleeve art-' + a[0] + (small ? " sm" : "") + '" style="--h1:' + a[1] + ";--h2:" + a[2] + ";--x:" + a[3] + ";--y:" + a[4] + '" aria-hidden="true">' +
      (r[9] ? '<img src="' + root + "covers/" + r[0] + (big ? "-1000" : "-400") + '.jpg" alt="" loading="lazy" onerror="this.remove()">' : '<span class="nocover">\u05d0\u05d9\u05df \u05ea\u05de\u05d5\u05e0\u05ea \u05e2\u05d8\u05d9\u05e4\u05d4</span>') + "</span>";
  }
  function tileHtml(r) {
    var href = root + "reviews/" + r[0] + ".html";
    return '<a class="tile" href="' + href + '"><span class="tile-art">' + sleeve(r, false) +
      (r[7] ? '<span class="badge" title="\u05d3\u05d9\u05e8\u05d5\u05d2 \u05d4\u05de\u05d1\u05e7\u05e8">' + r[7] + "</span>" : "") + "</span>" +
      '<span class="tile-meta"><span class="tile-g"><i class="gdot g-' + r[5] + '"></i>' + esc(r[12] || "") + "</span>" +
      '<span class="tile-title">' + work(r) + "</span>" +
      '<span class="tile-by">\u05de\u05d0\u05ea <bdi>' + esc(r[4]) + "</bdi>" + (r[10] ? ", " + hdate(r[10]) : "") + "</span></span></a>";
  }
  function rowHtml(r, release) {
    var href = root + "reviews/" + r[0] + ".html";
    return '<li class="row"><a class="row-cover" tabindex="-1" href="' + href + '">' + sleeve(r, true) + "</a>" +
      '<div class="row-main"><a class="row-title" href="' + href + '">' + work(r) + "</a>" +
      '<div class="row-sub">\u05de\u05d0\u05ea <bdi>' + esc(r[4]) + "</bdi>" + (r[10] ? ", " + hdate(r[10]) : r[6] ? ", " + r[6] : "") + "</div>" +
      (release && r[8] ? '<div class="row-sub">\u05e9\u05e0\u05ea \u05d4\u05d5\u05e6\u05d0\u05d4 ' + r[8] + "</div>" : "") + "</div>" +
      (r[7] ? '<span class="score" title="\u05d3\u05d9\u05e8\u05d5\u05d2 \u05d4\u05de\u05d1\u05e7\u05e8">' + r[7] + "</span>" : "") + "</li>";
  }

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
        out.innerHTML = hits.slice(0, 60).map(function (h) { return rowHtml(h[1], false); }).join("");
      });
    };
    input.addEventListener("input", run);
    form.addEventListener("submit", function (e) { e.preventDefault(); run(); });
    run();
  }

  // home: review of the day, and the sortable list of every review
  var card = document.getElementById("today-card");
  var list = document.getElementById("browse-list");
  if (card || list) {
    var ISRAEL_DAY = function () {
      try { return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jerusalem", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()); }
      catch (_) { return new Date().toISOString().slice(0, 10); }
    };
    var dayNumber = function (iso) { var p = iso.split("-"); return Math.floor(Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000); };

    if (card) {
      fetch(root + "daily.json").then(function (r) { return r.json(); }).then(function (daily) {
        var today = ISRAEL_DAY();
        var n = daily.ids.length, idx = ((dayNumber(today) - dayNumber(daily.epoch)) % n + n) % n;
        var id = daily.ids[idx];
        var stamp = document.getElementById("today-date");
        stamp.setAttribute("datetime", today); stamp.textContent = hdate(today);
        if (String(card.getAttribute("data-id")) === String(id)) return;   // the pre-built page is already today's
        return load().then(function (d) {
          var r = d.filter(function (x) { return x[0] === id; })[0];
          if (!r) return;
          var href = root + "reviews/" + id + ".html";
          return fetch(href).then(function (x) { return x.text(); }).then(function (html) {
            var doc = new DOMParser().parseFromString(html, "text/html");
            var ed = doc.querySelector(".editorial"), sf = doc.querySelector(".standfirst");
            card.className = "today-card g-" + r[5];
            card.setAttribute("data-id", id);
            card.innerHTML =
              '<a class="today-cover" href="' + href + '" tabindex="-1">' + sleeve(r, false, true) + "</a>" +
              '<div class="today-body"><h3 class="today-title"><a href="' + href + '">' + work(r) + "</a></h3>" +
              (ed ? '<p class="today-ed" dir="rtl">' + esc(ed.textContent) + "</p>" : "") +
              (sf ? '<p class="today-teaser" dir="rtl">' + esc(sf.textContent) + "</p>" : "") +
              '<div class="today-foot"><span class="today-by">\u05de\u05d0\u05ea <bdi>' + esc(r[4]) + "</bdi>" + (r[10] ? ", " + hdate(r[10]) : "") + "</span>" +
              (r[7] ? '<span class="today-score" title="\u05d3\u05d9\u05e8\u05d5\u05d2 \u05d4\u05de\u05d1\u05e7\u05e8">' + r[7] + "<small>\u05de\u05ea\u05d5\u05da 10</small></span>" : "") +
              '<a class="today-go" href="' + href + '">\u05dc\u05e7\u05e8\u05d9\u05d0\u05ea \u05d4\u05d1\u05d9\u05e7\u05d5\u05e8\u05ea</a></div></div>';
          });
        });
      }).catch(function () {});
    }

    if (list) {
      var btns = [].slice.call(document.querySelectorAll(".sortbtn")), more = document.getElementById("browse-more"), note = document.getElementById("sortnote");
      var PAGE = 48, shown = PAGE, sorted = [];
      // field index, first-direction, label pieces
      var KEYS = {
        rating: { f: 7, name: "\u05e6\u05d9\u05d5\u05df", hi: "\u05d4\u05e6\u05d9\u05d5\u05df \u05d4\u05d2\u05d1\u05d5\u05d4 \u05d1\u05d9\u05d5\u05ea\u05e8 \u05e8\u05d0\u05e9\u05d5\u05df", lo: "\u05d4\u05e6\u05d9\u05d5\u05df \u05d4\u05e0\u05de\u05d5\u05da \u05d1\u05d9\u05d5\u05ea\u05e8 \u05e8\u05d0\u05e9\u05d5\u05df", none: "\u05d1\u05d9\u05e7\u05d5\u05e8\u05d5\u05ea \u05d1\u05dc\u05d9 \u05e6\u05d9\u05d5\u05df \u05de\u05d5\u05e4\u05d9\u05e2\u05d5\u05ea \u05d1\u05e1\u05d5\u05e3" },
        release: { f: 8, name: "\u05e9\u05e0\u05ea \u05d4\u05d5\u05e6\u05d0\u05d4", hi: "\u05d4\u05d0\u05dc\u05d1\u05d5\u05de\u05d9\u05dd \u05d4\u05d7\u05d3\u05e9\u05d9\u05dd \u05d1\u05d9\u05d5\u05ea\u05e8 \u05e8\u05d0\u05e9\u05d5\u05e0\u05d9\u05dd", lo: "\u05d4\u05d0\u05dc\u05d1\u05d5\u05de\u05d9\u05dd \u05d4\u05d9\u05e9\u05e0\u05d9\u05dd \u05d1\u05d9\u05d5\u05ea\u05e8 \u05e8\u05d0\u05e9\u05d5\u05e0\u05d9\u05dd", none: "\u05d1\u05d9\u05e7\u05d5\u05e8\u05d5\u05ea \u05d1\u05dc\u05d9 \u05e9\u05e0\u05ea \u05d4\u05d5\u05e6\u05d0\u05d4 \u05de\u05d5\u05e4\u05d9\u05e2\u05d5\u05ea \u05d1\u05e1\u05d5\u05e3" },
        review: { f: 10, name: "\u05e9\u05e0\u05ea \u05d4\u05d1\u05d9\u05e7\u05d5\u05e8\u05ea", hi: "\u05d4\u05d1\u05d9\u05e7\u05d5\u05e8\u05d5\u05ea \u05d4\u05d7\u05d3\u05e9\u05d5\u05ea \u05e8\u05d0\u05e9\u05d5\u05e0\u05d5\u05ea", lo: "\u05d4\u05d1\u05d9\u05e7\u05d5\u05e8\u05d5\u05ea \u05d4\u05d9\u05e9\u05e0\u05d5\u05ea \u05e8\u05d0\u05e9\u05d5\u05e0\u05d5\u05ea", none: "" }
      };
      var state = { key: "review", dir: "desc" };
      var paint = function () {
        list.innerHTML = sorted.slice(0, shown).map(tileHtml).join("");
        more.hidden = shown >= sorted.length;
      };
      var apply = function () {
        var k = KEYS[state.key], sign = state.dir === "desc" ? -1 : 1;
        sorted = records.filter(function (r) { return !r[13]; }).sort(function (a, b) {
          var x = a[k.f], y = b[k.f], mx = !x, my = !y;           // empty values always go last
          if (mx !== my) return mx ? 1 : -1;
          if (x !== y) return x < y ? -sign : sign;
          // ties: the newer review first, whichever way we sort
          return a[10] < b[10] ? 1 : a[10] > b[10] ? -1 : b[0] - a[0];
        });
        shown = PAGE;
        btns.forEach(function (b) {
          var on = b.getAttribute("data-sort") === state.key;
          b.setAttribute("aria-pressed", on ? "true" : "false");
          if (on) b.setAttribute("data-dir", state.dir); else b.removeAttribute("data-dir");
        });
        note.textContent = (state.dir === "desc" ? k.hi : k.lo) + (k.none ? ". " + k.none : "") + ". " + sorted.length.toLocaleString("he-IL") + " \u05d1\u05d9\u05e7\u05d5\u05e8\u05d5\u05ea";
        paint();
      };
      btns.forEach(function (b) {
        b.addEventListener("click", function () {
          var key = b.getAttribute("data-sort");
          state = { key: key, dir: state.key === key ? (state.dir === "desc" ? "asc" : "desc") : "desc" };
          if (!records) return;
          apply();
        });
      });
      more.addEventListener("click", function () { shown += PAGE; paint(); });
      load().then(function () { apply(); });
    }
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
