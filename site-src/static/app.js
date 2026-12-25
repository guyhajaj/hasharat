/* Search, name filters and the random-review button. No dependencies. */
(function () {
  var root = (document.querySelector("[data-root]") || document.body).getAttribute("data-root") || "";
  var ver = "?v=" + (document.querySelector("[data-v]") || document.body).getAttribute("data-v");  // new files after every change of the site
  var records = null;

  function load() {
    if (records) return Promise.resolve(records);
    return fetch(root + "search.json" + ver).then(function (r) { return r.json(); }).then(function (d) { records = d; return d; });
  }
  function norm(s) {   // must stay identical to norm() in scripts/build_search.py
    return String(s || "").toLowerCase().normalize("NFD")
      .replace(/[\u0300-\u036f\u0591-\u05C7]/g, "")    // accents, Hebrew vowel and cantillation marks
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

  // search page: names (search.json) and full text (search/*.json, only the pieces that hold the searched words)
  var form = document.querySelector("[data-live-search]");
  if (form) {
    var out = document.getElementById("results"), status = document.getElementById("search-status"), input = form.q;
    var kindsBar = document.getElementById("search-kinds"), moreBtn = document.getElementById("search-more");
    var intro = status.textContent, STEP = 30, WORD = /[\u05D0-\u05EA]+|[a-z0-9]+/g;
    var KINDS = [["r", "ביקורות"], ["m", "מגזין"], ["a", "כתבות"], ["s", "ספיישלים"], ["g", "עשרה שצריך"]];
    var FOLDER = { r: "reviews/", m: "mag/", s: "specials/", g: "guides/", a: "articles/" };
    var ONE = { m: "מגזין", s: "ספיישל", g: "עשרה שצריך", a: "כתבה" };
    var hits = [], kind = "", limit = STEP, terms = [], turn = 0, timer = null;
    var pieces = {}, entries = null, base = null;

    var getJson = function (path) {
      return fetch(root + path + ver).then(function (r) { if (!r.ok) throw new Error(path); return r.json(); });
    };
    // every document: {n: number, k: kind, id, f: [normalized names, most important first], r: record}
    var loadBase = function () {
      if (!base) base = Promise.all([load(), getJson("search/manifest.json")]).then(function (d) {
        entries = {};
        d[0].forEach(function (r) { entries[r[0]] = { n: r[0], k: "r", id: r[0], f: [norm(r[1]), norm(r[2]), norm(r[3]), norm(r[4])], r: r }; });
        d[1].docs.forEach(function (r) {
          entries[r[0]] = { n: r[0], k: " msga".charAt(Math.floor(r[0] / 100000)), id: r[0] % 100000, f: [norm(r[1]), "", norm(r[2]), norm(r[3])], r: r };
        });
        return d[1].first;
      });
      base.catch(function () { base = null; });
      return base;
    };
    // numbers of the pieces that can hold words starting with t (the words are sorted across the pieces)
    var piecesFor = function (first, t) {
      var list = [];
      for (var i = 0; i < first.length; i++) {
        if (first[i] > t && first[i].lastIndexOf(t, 0) !== 0) break;
        if (i + 1 === first.length || first[i + 1] > t) list.push(i);
      }
      return list;
    };
    var loadPiece = function (i) {
      if (!pieces[i]) {
        pieces[i] = getJson("search/p" + ("00" + i).slice(-3) + ".json");
        pieces[i].catch(function () { delete pieces[i]; });
      }
      return pieces[i];
    };
    // document number -> weight, for one searched word; words of two letters must match whole
    var lookup = function (first, t) {
      return Promise.all(piecesFor(first, t).map(loadPiece)).then(function (ps) {
        var found = {}, count = 0;
        ps.forEach(function (p) {
          Object.keys(p).forEach(function (w) {
            if (w !== t && (t.length < 3 || w.lastIndexOf(t, 0) !== 0)) return;
            var nums = p[w], n = 0, part = w === t ? 1 : 0.5;
            for (var i = 0; i < nums.length; i += 2) {
              n += nums[i];
              if (!found[n]) { found[n] = 0; count++; }
              found[n] = Math.max(found[n], nums[i + 1] * part);
            }
          });
        });
        return { found: found, rare: Math.log(1 + 2500 / (1 + count)) };
      });
    };

    var stripped = function (w) { return /^[והבלמשכ]/.test(w) ? [w, w.slice(1), w.slice(2), w.slice(3)] : [w]; };
    var matches = function (w) {
      return stripped(w).some(function (x, i) {
        // letters are dropped only while they are all prefix letters
        if (i && !/^[והבלמשכ]+$/.test(w.slice(0, i))) return false;
        return terms.some(function (t) { return t.length > 1 && (x === t || (t.length > 2 && x.lastIndexOf(t, 0) === 0)); });
      });
    };
    // text of a page -> a short passage around the first (and densest) match, with the words marked
    var passage = function (text) {
      var re = /[A-Za-z0-9\u00C0-\u024F]+(?:['\u2019][A-Za-z]+)*|[\u05D0-\u05EA\u0591-\u05C7]+(?:["'\u05F3\u05F4\u2019\u201D][\u05D0-\u05EA]+)*/g, m, at = [];
      while ((m = re.exec(text))) if (matches(norm(m[0]))) at.push([m.index, m.index + m[0].length]);
      if (!at.length) return "";
      var best = 0, top = 0;
      at.forEach(function (a, i) {
        var seen = {}, c = 0;
        for (var j = i; j < at.length && at[j][1] - a[0] < 170; j++) {
          var w = norm(text.slice(at[j][0], at[j][1]));
          if (!seen[w]) { seen[w] = 1; c++; }
        }
        if (c > top) { top = c; best = i; }
      });
      var from = Math.max(0, at[best][0] - 60), to = Math.min(text.length, from + 230);
      if (from) from = text.indexOf(" ", from) + 1 || from;
      if (from > at[best][0]) from = at[best][0];
      if (to < text.length) to = Math.max(text.lastIndexOf(" ", to), at[best][1]);
      var html = from ? "… " : "", pos = from;
      at.forEach(function (a) {
        if (a[0] < pos || a[1] > to) return;
        html += esc(text.slice(pos, a[0])) + "<mark>" + esc(text.slice(a[0], a[1])) + "</mark>";
        pos = a[1];
      });
      return html + esc(text.slice(pos, to)) + (to < text.length ? " …" : "");
    };
    var texts = {};
    var pageText = function (href) {
      if (!texts[href]) {
        texts[href] = fetch(href).then(function (x) { if (!x.ok) throw new Error(href); return x.text(); }).then(function (html) {
          var doc = new DOMParser().parseFromString(html, "text/html");
          doc.querySelectorAll("br, p, div, li").forEach(function (e) { e.after(" "); });
          return [].map.call(doc.querySelectorAll(".standfirst, .editorial, .prose, .picks"), function (e) { return e.textContent; }).join(" ").replace(/\s+/g, " ");
        });
        texts[href].catch(function () { delete texts[href]; });
      }
      return texts[href];
    };
    var fill = function (li) {
      var box = li.querySelector(".snip"), mine = turn;
      if (!box) return;
      pageText(li.querySelector(".row-title").href).then(function (t) { if (mine === turn) box.innerHTML = passage(t); }).catch(function () {});
    };
    // passages are fetched only for rows that come into view
    var watcher = "IntersectionObserver" in window ? new IntersectionObserver(function (list) {
      list.forEach(function (e) { if (e.isIntersecting) { watcher.unobserve(e.target); fill(e.target); } });
    }, { rootMargin: "200px" }) : null;

    var otherRow = function (e) {
      var r = e.r, href = root + FOLDER[e.k] + e.id + ".html";
      return '<li class="row"><a class="row-cover" tabindex="-1" aria-hidden="true" href="' + href + '">' +
        (r[5] ? '<img class="row-pic" src="' + root + (e.k === "a" ? "art-files/" : "mag-files/") + esc(r[5]) + '" alt="" loading="lazy" onerror="this.remove()">' : "") + "</a>" +
        '<div class="row-main"><a class="row-title" href="' + href + '"><bdi>' + esc(r[1]) + "</bdi></a>" +
        '<div class="row-sub">' + (r[4] ? esc(r[4]) : ONE[e.k]) + (r[3] ? ", מאת <bdi>" + esc(r[3]) + "</bdi>" : "") + "</div></div></li>";
    };
    var draw = function (failed) {
      var by = {}, shown = hits.filter(function (h) { by[h.e.k] = (by[h.e.k] || 0) + 1; return !kind || h.e.k === kind; });
      if (kind && !by[kind]) { kind = ""; shown = hits; }
      kindsBar.hidden = Object.keys(by).length < 2;
      kindsBar.innerHTML = [["", "הכל"]].concat(KINDS).filter(function (k) { return !k[0] || by[k[0]]; }).map(function (k) {
        return '<button type="button" class="sortbtn" data-kind="' + k[0] + '" aria-pressed="' + (k[0] === kind) + '">' + k[1] + " " + (k[0] ? by[k[0]] : hits.length).toLocaleString("he-IL") + "</button>";
      }).join("");
      status.textContent = (shown.length === 1 ? "תוצאה אחת" : shown.length ? shown.length.toLocaleString("he-IL") + " תוצאות" : "לא נמצאו תוצאות. כדאי לנסות מילה אחרת או פחות מילים.") +
        (failed ? ". החיפוש בטקסט המלא לא נטען, אלה תוצאות לפי שמות בלבד." : "");
      out.innerHTML = shown.slice(0, limit).map(function (h) { return h.e.k === "r" ? rowHtml(h.e.r, false) : otherRow(h.e); }).join("");
      [].forEach.call(out.children, function (li, i) {
        if (!shown[i].text) return;
        li.querySelector(".row-main").insertAdjacentHTML("beforeend", '<p class="snip" dir="rtl"></p>');
        if (watcher) watcher.observe(li); else fill(li);
      });
      moreBtn.hidden = shown.length <= limit;
    };
    // every searched word must be found, in the names or in the text; matches by name alone come first
    var rank = function (list, words, found) {
      var res = [];
      list.forEach(function (e) {
        var names = 0, text = 0, inNames = true, inText = !!found;
        for (var i = 0; i < words.length; i++) {
          var t = words[i], s = 0, x = found ? (found[i].found[e.n] || 0) * found[i].rare : 0;
          for (var j = 0; j < 4 && !s; j++) if (t.length > 2 ? e.f[j].indexOf(t) > -1 : (" " + e.f[j]).indexOf(" " + t) > -1) s = 4 - j;  // short words: only at the start of a word
          if (!s && !x) return;
          if (!s) inNames = false;
          if (!x) inText = false;
          names += s; text += x + s * 8;
        }
        res.push({ e: e, first: inNames, names: names, score: text, text: inText || !inNames });
      });
      return res.sort(function (a, b) {
        if (a.first !== b.first) return a.first ? -1 : 1;
        if (!a.first) return b.score - a.score;
        var x = a.e.k === "r" ? a.e.r : [], y = b.e.k === "r" ? b.e.r : [];
        return b.names - a.names || (y[7] || 0) - (x[7] || 0) || (y[6] || 0) - (x[6] || 0);
      });
    };
    var run = function () {
      var mine = ++turn, all = norm(input.value).match(WORD) || [];
      var words = all.filter(function (w, i) { return all.indexOf(w) === i; });
      if (words.some(function (w) { return w.length > 1; })) words = words.filter(function (w) { return w.length > 1; });
      try { history.replaceState(null, "", location.pathname + (words.length ? "?q=" + encodeURIComponent(input.value.trim()) : "")); } catch (_) {}
      limit = STEP; terms = words;
      if (!words.length) { hits = []; kind = ""; kindsBar.hidden = moreBtn.hidden = true; out.innerHTML = ""; status.textContent = intro; return; }
      if (!entries) status.textContent = "מחפש…";
      loadBase().then(function (first) {
        if (words[0].length < 2) return null;
        return Promise.all(words.map(function (t) { return lookup(first, t); }));
      }).then(function (found) {
        if (mine !== turn) return;
        hits = rank(Object.keys(entries).map(function (n) { return entries[n]; }), words, found);
        draw(false);
      }).catch(function () {
        // no full text (offline, or a missing file): fall back to names only
        load().then(function (d) {
          if (mine !== turn) return;
          hits = rank(d.map(function (r) { return { n: r[0], k: "r", id: r[0], f: [norm(r[1]), norm(r[2]), norm(r[3]), norm(r[4])], r: r }; }), words, null);
          draw(true);
        }).catch(function () { if (mine === turn) status.textContent = "החיפוש לא נטען. כדאי לרענן את הדף."; });
      });
    };

    var fromUrl = new URLSearchParams(location.search).get("q");
    if (fromUrl == null) { try { fromUrl = sessionStorage.getItem("q"); } catch (_) {} }
    try { sessionStorage.removeItem("q"); } catch (_) {}
    input.value = fromUrl || "";
    input.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(run, 180); });
    form.addEventListener("submit", function (e) { e.preventDefault(); clearTimeout(timer); run(); });
    kindsBar.addEventListener("click", function (e) {
      var b = e.target.closest("[data-kind]");
      if (!b) return;
      kind = b.getAttribute("data-kind"); limit = STEP; draw(false);
      var again = kindsBar.querySelector('[data-kind="' + kind + '"]');
      if (again) again.focus();
    });
    moreBtn.addEventListener("click", function () { limit += STEP; draw(false); });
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

    var cardReady = Promise.resolve();
    if (card) {
      cardReady = fetch(root + "daily.json" + ver).then(function (r) { return r.json(); }).then(function (daily) {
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
      // "random" is the default: every visit or refresh gets a new seed, and the seed decides the order.
      // Going back to this page (from a review) keeps the seed, the chosen sort, the number of tiles and the place on the page.
      var newSeed = function () { return Math.floor(Math.random() * 4294967296); };
      var state = { key: "random", dir: "", seed: newSeed() }, back = null;
      try {
        var nav = performance.getEntriesByType("navigation")[0];
        if (nav && nav.type === "back_forward") back = JSON.parse(sessionStorage.getItem("home-list"));
      } catch (_) {}
      if (back && (back.key === "random" || KEYS[back.key])) state = { key: back.key, dir: back.dir, seed: back.seed }; else back = null;
      window.addEventListener("pagehide", function () {
        if (!sorted.length) return;
        try { sessionStorage.setItem("home-list", JSON.stringify({ key: state.key, dir: state.dir, seed: state.seed, shown: shown, top: list.getBoundingClientRect().top })); } catch (_) {}
      });
      var shuffle = function (a, seed) {
        var rnd = function () {   // mulberry32
          seed = (seed + 0x6D2B79F5) | 0;
          var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
          t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
          return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
        };
        for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(rnd() * (i + 1)), x = a[i]; a[i] = a[j]; a[j] = x; }
        return a;
      };
      var paint = function () {
        list.innerHTML = sorted.slice(0, shown).map(tileHtml).join("");
        more.hidden = shown >= sorted.length;
      };
      var apply = function () {
        var k = KEYS[state.key], sign = state.dir === "desc" ? -1 : 1;
        sorted = records.filter(function (r) { return !r[13]; });
        if (!k) shuffle(sorted, state.seed);
        else sorted.sort(function (a, b) {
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
          if (on && k) b.setAttribute("data-dir", state.dir); else b.removeAttribute("data-dir");
        });
        var total = sorted.length.toLocaleString("he-IL") + " \u05d1\u05d9\u05e7\u05d5\u05e8\u05d5\u05ea";
        note.textContent = !k ? total + " בסדר אקראי" : (state.dir === "desc" ? k.hi : k.lo) + (k.none ? ". " + k.none : "") + ". " + total;
        paint();
      };
      btns.forEach(function (b) {
        b.addEventListener("click", function () {
          var key = b.getAttribute("data-sort");
          if (key === "random") state = { key: key, dir: "", seed: newSeed() };
          else state = { key: key, seed: state.seed, dir: state.key === key ? (state.dir === "desc" ? "asc" : "desc") : "desc" };
          if (!records) return;
          apply();
        });
      });
      more.addEventListener("click", function () { shown += PAGE; paint(); });
      load().then(function () {
        apply();
        if (!back) return;
        shown = Math.max(PAGE, back.shown || 0); paint();
        var place = function () { window.scrollBy({ top: list.getBoundingClientRect().top - back.top, behavior: "instant" }); };
        place();
        var y = window.scrollY;
        cardReady.then(function () { if (Math.abs(window.scrollY - y) < 2) place(); });   // the review of the day may have changed the height above
      }).catch(function () { note.textContent = "הרשימה לא נטענה. כדאי לרענן את הדף."; });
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

  // כתבות: issues start closed; a link to one issue (articles.html#issue-12) opens that one
  function openIssue() {
    var d = /^#issue-\d+$/.test(location.hash) && document.querySelector("details" + location.hash);
    if (d) { d.open = true; d.scrollIntoView(); }
  }
  openIssue();
  window.addEventListener("hashchange", openIssue);
})();
