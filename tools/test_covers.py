#!/usr/bin/env python3
"""Offline tests for tools/covers.py: every network answer is mocked, nothing is downloaded.
Run:  python3 tools/test_covers.py"""
import csv, json, pathlib, os, shutil, struct, sys, tempfile, types, unittest, urllib.parse, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covers as C


def jpeg(px=1200):
    """A tiny byte string that looks like a JPEG of px x px to the header reader."""
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, px, px, 1) + b"\x01\x11\x00"
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + sof + b"\xff\xd9"


def png(px=600):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", px, px, 8, 2, 0, 0, 0)) + chunk(b"IEND", b"")


def rg(mbid, title, artist, ptype="Album", date="2001", secondary=None, aliases=None):
    a = {"id": "a-" + mbid, "name": artist}
    if aliases:
        a["aliases"] = [{"name": n} for n in aliases]
    return {"id": mbid, "title": title, "primary-type": ptype, "secondary-types": secondary or [],
            "first-release-date": date, "artist-credit": [{"name": artist, "artist": a}]}


class FakeNet(C.Net):
    """Answers from a table: MusicBrainz by (artist term, title term), CAA by (mbid, size)."""

    def __init__(self, mb=None, art=None, script=None):
        super().__init__(sleep=lambda s: None, clock=self._clock)
        self.t = 0.0
        self.mb, self.art, self.script = mb or {}, art or {}, list(script or [])
        self.urls = []

    def _clock(self):
        self.t += 0.001
        return self.t

    def raw(self, url, accept):
        self.urls.append(url)
        if self.script:
            return self.script.pop(0)
        if "musicbrainz.org" in url:
            q = urllib.parse.unquote(urllib.parse.urlsplit(url).query.split("query=")[1].split("&")[0])
            t = q.split("releasegroup:(")[1].split(")")[0].replace("\\", "")
            a = q.split("artist:(")[1].split(")")[0].replace("\\", "") if "artist:(" in q else None
            groups = self.mb.get((a, t), [])
            return 200, json.dumps({"release-groups": groups}).encode()
        parts = urllib.parse.urlsplit(url).path.split("/")
        body = self.art.get((parts[-2], parts[-1]))
        return (200, body) if body else (404, b"<html>not found</html>")


class FakeImaging:
    def __init__(self):
        self.calls = []

    def make(self, src, dst, maxpx=None, quality=90):
        self.calls.append((os.path.basename(dst), maxpx, quality))
        shutil.copyfile(src, dst)


REVIEWS = [
    {"id": 1, "artists": [{"id": 1, "name": "the flaming lips"}], "album": "clouds taste metallic", "year": 1995, "type": "אלבום", "writer": {"id": 1, "name": "דנה"}, "body": ["x"], "title": "cloudy with a chance", "teaser": "A <u>fun</u> record. " + "word " * 120},
    {"id": 2, "artists": [{"id": 2, "name": "beck"}], "album": "midnite vultures", "year": 1999, "type": "אלבום", "writer": {"id": 2, "name": "יוסי"}, "body": ["הפסקה הראשונה של הביקורת.", "שניה"], "title": "Midnite Vultures", "teaser": ""},
    {"id": 3, "artists": [{"id": 3, "name": "אריק איינשטיין"}], "album": "יושב על הגדר", "year": 1985, "type": "אלבום", "writer": {"id": 1, "name": "דנה"}, "body": ["x"]},
    {"id": 4, "artists": [{"id": 4, "name": "blur"}], "album": "13", "year": 1999, "type": "אלבום", "writer": {"id": 1, "name": "דנה"}, "body": ["x"]},
    {"id": 5, "artists": [{"id": 0, "name": ""}], "album": "", "year": 2000, "type": "", "writer": {"id": 1, "name": "דנה"}, "body": ["x"]},
    {"id": 6, "artists": [{"id": 1, "name": "The Flaming Lips"}], "album": "Clouds Taste Metallic", "year": 1995, "type": "אלבום", "writer": {"id": 2, "name": "יוסי"}, "body": ["x"]},
    {"id": 7, "artists": [{"id": 5, "name": "nobody known"}], "album": "lost tapes", "year": 2003, "type": "אלבום", "writer": {"id": 2, "name": "יוסי"}, "body": ["x"]},
    {"id": 8, "artists": [{"id": 6, "name": "mellow"}], "album": "another mellow summer", "year": 2001, "type": "סינגל", "writer": {"id": 2, "name": "יוסי"}, "body": ["x"]},
    {"id": 9, "artists": [{"id": 7, "name": "cake"}], "album": "comfort eagle", "year": 2001, "type": "אלבום", "writer": {"id": 2, "name": "יוסי"}, "body": []},
    {"id": 10, "artists": [{"id": 8, "name": "zero 7"}], "album": "simple things", "year": 2001, "type": "אלבום", "writer": {"id": 2, "name": "יוסי"}, "body": ["x"]},
]

MB = {
    ("the flaming lips", "clouds taste metallic"): [rg("m-lips", "Clouds Taste Metallic", "The Flaming Lips", date="1995-09-19"),
                                                 rg("m-lips-x", "Clouds Taste Metallic Tour", "The Flaming Lips", secondary=["Live"])],
    ("beck", "midnite vultures"): [rg("m-beck1", "Midnite Vultures", "Beck", date="1999"), rg("m-beck2", "Midnite Vultures", "Beck", date="2019")],
    ("blur", "13"): [rg("m-blur", "13", "Blur", date="1999")],
    ("mellow", "another mellow summer"): [rg("m-mellow", "Another Mellow Summer", "Mellow", ptype="Single")],
    (None, "יושב על הגדר"): [rg("m-arik", "יושב על הגדר", "Arik Einstein", aliases=["אריק אינשטיין"])],
    ("zero 7", "simple things"): [rg("m-zero", "Simple Things", "Zero 7")],
}
ART = {("m-lips", "front-1200"): jpeg(1200), ("m-beck2", "front-500"): jpeg(500), ("m-arik", "front"): png(700),
       ("m-mellow", "front-1200"): jpeg(1200)}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "data"))
        os.makedirs(os.path.join(self.root, "tools"))
        with open(os.path.join(self.root, "data", "reviews.json"), "w", encoding="utf-8") as f:
            json.dump(REVIEWS, f, ensure_ascii=False)
        self.paths = C.Paths(self.root)
        self.log = []

    def tearDown(self):
        shutil.rmtree(self.root)

    def scan(self, net, trial=0, seed=1):
        return C.cmd_scan(types.SimpleNamespace(trial=trial, seed=seed), self.paths, net=net, img=FakeImaging(),
                          out=self.log.append, clock=lambda: 0)

    def state(self):
        return C.load_json(self.paths.state, None)

    def index(self):
        return C.load_json(self.paths.index, None)

    def manual(self):
        with open(self.paths.manual, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def outcome(self, rid):
        albums = C.load_albums(self.paths)
        key = next(k for k, a in albums.items() if rid in a["reviews"])
        return self.state()["albums"][key]


class TestText(unittest.TestCase):
    def test_normalization(self):
        self.assertTrue(C.same("The Beatles", "beatles"))
        self.assertTrue(C.same("Björk", "bjork"))
        self.assertTrue(C.same("Simon & Garfunkel", "simon and garfunkel"))
        self.assertTrue(C.same("Simply Mortified (Remastered)", "simply mortified"))
        self.assertTrue(C.same("OK Computer [Deluxe Edition]", "ok computer"))
        self.assertTrue(C.same("Don’t Stop", "don't stop"))
        self.assertTrue(C.same("אמנים שונים", "Various Artists"))
        self.assertTrue(C.same('הפרויקט של עידן רייכל', "הפרויקט של עידן רייכל!"))
        self.assertTrue(C.same('צ\'רלי ומיכאל', "צ׳רלי ומיכאל"))
        self.assertFalse(C.same("Blur", "Blur Blur"))
        self.assertFalse(C.same("Theatre", "atre"))

    def test_lucene(self):
        self.assertEqual(C.lucene("AC/DC: Back In Black"), "ac\\/dc\\: back in black")
        self.assertEqual(C.lucene("Love AND Hate"), "love and hate")
        self.assertEqual(C.lucene('"Heroes" (live)'), '\\"heroes\\" \\(live\\)')

    def test_image_size(self):
        d = tempfile.mkdtemp()
        try:
            for name, body, px in (("a.jpg", jpeg(1200), 1200), ("b.png", png(640), 640)):
                p = os.path.join(d, name)
                pathlib.Path(p).write_bytes(body)
                self.assertEqual(C.image_size(p), px)
            self.assertEqual(C.image_kind(b"<html>"), None)
        finally:
            shutil.rmtree(d)


class TestScan(Base):
    def test_outcomes(self):
        net = FakeNet(MB, ART)
        self.assertEqual(self.scan(net), 0)
        self.assertEqual(self.outcome(1)["outcome"], "auto")          # one exact Album, live edition is not exact
        self.assertEqual(self.outcome(1)["mbid"], "m-lips")
        self.assertEqual(self.outcome(2)["outcome"], "review")        # two exact matches: never auto
        self.assertEqual(self.outcome(3)["outcome"], "review")        # title-only hit, artist only via alias spelling
        self.assertEqual(self.outcome(4)["outcome"], "nothing")       # exact but no cover art anywhere
        self.assertEqual(self.outcome(4)["reason"], "no-cover-art")
        self.assertEqual(self.outcome(5)["reason"], "no-artist")
        self.assertEqual(self.outcome(7)["reason"], "no-candidates")
        self.assertEqual(self.outcome(8)["outcome"], "review")        # Single: only by the owner's choice
        self.assertNotIn("9", self.index())                           # no body: not published, skipped
        self.assertFalse(any("cake" in u for u in net.urls))

    def test_shared_album_once(self):
        net = FakeNet(MB, ART)
        self.scan(net)
        self.assertEqual(sum("clouds" in u for u in net.urls), 1)
        idx = self.index()
        self.assertEqual(set(idx), {"1", "6"})
        self.assertEqual(idx["1"]["how"], "auto")
        self.assertEqual(idx["1"]["size"], 1200)
        for rid in (1, 6):
            for s in ("", "-1000", "-400"):
                self.assertTrue(os.path.exists(os.path.join(self.paths.hires, f"{rid}{s}.jpg")))

    def test_resume_never_repeats(self):
        self.scan(FakeNet(MB, ART))
        net2 = FakeNet(MB, ART)
        self.scan(net2)
        self.assertEqual(net2.urls, [])

    def test_trial(self):
        net = FakeNet(MB, ART)
        self.scan(net, trial=3)
        st = self.state()["albums"]
        self.assertEqual(len(st), 3)
        albums = C.load_albums(self.paths)
        self.assertTrue(any(C.is_hebrew(albums[k]["artist"]) for k in st))
        self.assertTrue(any("Trial finished: 3 albums" in l for l in self.log))
        self.scan(FakeNet(MB, ART))
        self.assertEqual(len(self.state()["albums"]), len(albums))  # the full run continues, skipping the trial's albums

    def test_manual_list(self):
        self.scan(FakeNet(MB, ART))
        rows = self.manual()
        by = {r["review_id"]: r for r in rows}
        self.assertEqual(set(by), {"4", "5", "7", "10"})
        self.assertEqual(by["4"]["reason"], "no-cover-art")
        self.assertEqual(by["5"]["reason"], "no-artist")
        self.assertIn("musicbrainz.org/search", by["7"]["musicbrainz_search"])
        self.assertIn("google.com/search", by["7"]["google_images"])
        self.assertEqual(by["7"]["review_link"], ".out/reviews/7.html")
        self.assertTrue(pathlib.Path(self.paths.manual).read_bytes().startswith(b"\xef\xbb\xbf"))
        self.scan(FakeNet(MB, ART))
        self.assertEqual([r["review_id"] for r in self.manual()], [r["review_id"] for r in rows])  # no duplicates

    def test_review_page(self):
        self.scan(FakeNet(MB, ART))
        html = pathlib.Path(self.paths.page).read_text(encoding="utf-8")
        data = json.loads(html.split('type="application/json">')[1].split("</script>")[0])
        self.assertEqual({r["ids"][0] for r in data}, {2, 3, 8})
        beck = next(r for r in data if r["ids"] == [2])
        self.assertEqual([c["mbid"] for c in beck["cands"]], ["m-beck1", "m-beck2"])  # year closest to 1999 first
        self.assertTrue(all(len(r["cands"]) <= C.MAX_CANDS for r in data))
        self.assertIn("None of these", html)
        self.assertIn("bdi", html)
        self.assertNotIn(".out/reviews", html)  # no dead links: the page carries excerpts instead
        self.assertEqual(beck["google"], "https://www.google.com/search?q=Beck%20Midnite%20Vultures")
        self.assertEqual(beck["excerpts"][0]["text"], "הפסקה הראשונה של הביקורת.")  # no teaser: first paragraph
        self.assertEqual(beck["excerpts"][0]["title"], "")  # editor's title equals the album: not repeated
        lips = next(a for a in C.load_albums(self.paths).values() if 1 in a["reviews"])
        ex = lips["excerpts"][0]
        self.assertEqual(ex["title"], "Cloudy with a Chance")
        self.assertTrue(ex["text"].startswith("A fun record. word"))
        self.assertNotIn("<", ex["text"])
        self.assertTrue(len(ex["text"]) <= 451 and ex["text"].endswith("\u2026"))

    def test_stops_after_4_connection_errors(self):
        net = FakeNet(MB, ART, script=[(None, b"")] * 4)
        self.assertEqual(self.scan(net), 2)
        self.assertEqual(len(net.urls), 4)
        self.assertEqual(self.state()["albums"], {})  # nothing half-done was recorded
        msg = "\n".join(self.log)
        self.assertIn("could not connect to musicbrainz.org", msg)
        self.assertIn("https://musicbrainz.org/ws/2/release-group/", msg)  # says which address failed

    def test_server_errors_set_album_aside_and_retry_at_end(self):
        net = FakeNet(MB, ART, script=[(503, b"")] * 6)  # one album's search fails 6 times, then everything works
        self.assertEqual(self.scan(net), 0)
        msg = "\n".join(self.log)
        self.assertIn("1 album(s) hit server errors", msg)
        albums = C.load_albums(self.paths)
        self.assertEqual(len(self.state()["albums"]), len(albums))  # the set-aside album was done at the end
        self.assertEqual(self.outcome(1)["outcome"], "auto")

    def test_persistent_server_errors_stop_and_name_the_address(self):
        net = FakeNet(MB, ART, script=[(503, b"")] * 100)
        self.assertEqual(self.scan(net), 2)
        msg = "\n".join(self.log)
        self.assertIn("HTTP 503", msg)
        self.assertIn("musicbrainz.org", msg)
        self.assertEqual(self.state()["albums"], {})  # none recorded as 'no match'

    def test_one_stubborn_album_is_not_recorded(self):
        class Picky(FakeNet):
            def raw(self, url, accept):
                if "releasegroup" in url and "midnite" in urllib.parse.unquote(url):
                    return 503, b""
                return super().raw(url, accept)
        net = Picky(MB, ART)
        self.assertEqual(self.scan(net), 0)
        msg = "\n".join(self.log)
        self.assertIn("NOT recorded", msg)
        albums = C.load_albums(self.paths)
        key = next(k for k, a in albums.items() if 2 in a["reviews"])
        self.assertNotIn(key, self.state()["albums"])  # a later run tries it again
        self.assertEqual(self.outcome(1)["outcome"], "auto")

    def test_cover_size_in_trouble_falls_to_next_size(self):
        class NoBig(FakeNet):
            def raw(self, url, accept):
                if url.endswith("front-1200"):
                    return 504, b""
                return super().raw(url, accept)
        art = {("m-lips", "front-500"): jpeg(500)}
        self.assertEqual(self.scan(NoBig(MB, art)), 0)
        self.assertTrue(self.index()["1"]["source"].endswith("front-500"))

    def test_backoff_then_success(self):
        net = FakeNet(MB, ART, script=[(429, b""), (503, b"")])
        self.assertEqual(self.scan(net), 0)
        self.assertEqual(self.outcome(1)["outcome"], "auto")


U = "https://musicbrainz.org/ws/2/release-group/?query=releasegroup:(nothing)&fmt=json"


class TestPacing(unittest.TestCase):
    def test_429_and_lost_connections_slow_down_then_recover(self):
        net = FakeNet(MB, ART, script=[(429, b""), (None, b""), (200, b"{}")])
        net.get(U)
        d = net.delay["musicbrainz.org"]
        self.assertGreater(d, 2 * C.PAUSE["musicbrainz.org"])
        self.assertLessEqual(d, C.MAX_GAP)
        self.assertEqual(net.codes, {"429": 1, "connection": 1})
        for _ in range(60):
            net.get(U)
        self.assertEqual(net.delay["musicbrainz.org"], C.PAUSE["musicbrainz.org"])  # back to the base pause

    def test_503_retries_quickly_and_keeps_the_pace(self):
        sleeps = []
        net = FakeNet(MB, ART, script=[(503, b""), (503, b""), (200, b"{}")])
        net.sleep = sleeps.append
        net.get(U)
        self.assertEqual(net.delay, {})                       # random 503s do not lengthen the pause
        self.assertEqual(net.codes, {"503": 2})
        self.assertIn(2, sleeps)
        self.assertIn(4, sleeps)                              # waits of 2 s then 4 s
        self.assertLessEqual(max(s for s in sleeps if s >= 2), 4)

    def test_429_waits_longer(self):
        sleeps = []
        net = FakeNet(MB, ART, script=[(429, b""), (200, b"{}")])
        net.sleep = sleeps.append
        net.get(U)
        self.assertIn(C.BACKOFF[0] * C.RATE_LIMIT_FACTOR, sleeps)

    def test_pause_is_capped(self):
        net = FakeNet(MB, ART, script=[(429, b"")] * 5 + [(200, b"{}")])
        net.get(U)
        self.assertLessEqual(net.delay["musicbrainz.org"], C.MAX_GAP)

    def test_stats_line_names_the_errors(self):
        net = FakeNet(MB, ART, script=[(503, b""), (503, b""), (429, b"")])
        net.get(U)
        line = C.net_stats("MusicBrainz", [net])
        self.assertIn("503 x2", line)
        self.assertIn("429 x1", line)
        self.assertIn("pause between requests now", line)
        quiet = FakeNet(MB, ART)
        quiet.get(U)
        self.assertIn("errors: none", C.net_stats("x", [quiet]))

    def test_paces_by_current_pause(self):
        sleeps = []
        net = FakeNet(MB, ART, script=[(429, b""), (200, b"{}"), (200, b"{}")])
        net.sleep = sleeps.append
        net.get(U)
        net.get(U)
        self.assertTrue(any(1.5 <= x <= C.MAX_GAP for x in sleeps))  # the next request waited for the longer pause


class TestParallel(Base):
    def scan_par(self, net, factory, workers=3):
        return C.cmd_scan(types.SimpleNamespace(trial=0, seed=1, workers=workers), self.paths, net=net, img=FakeImaging(),
                          out=self.log.append, clock=lambda: 0, net_factory=factory)

    def test_same_result_as_one_at_a_time(self):
        self.scan(FakeNet(MB, ART))
        seq_state, seq_index = self.state(), self.index()
        for f in (self.paths.state, self.paths.index):
            os.remove(f)
        shutil.rmtree(self.paths.hires)
        net = FakeNet(MB, ART)
        self.assertEqual(self.scan_par(net, lambda: FakeNet(MB, ART)), 0)
        self.assertEqual(self.state(), seq_state)
        self.assertEqual({k: (v["mbid"], v["how"]) for k, v in self.index().items()},
                         {k: (v["mbid"], v["how"]) for k, v in seq_index.items()})
        self.assertFalse(any("m-lips" in u for u in net.urls) and any("coverartarchive" in u for u in net.urls))  # covers came from workers
        msg = "\n".join(self.log)
        self.assertIn("3 cover downloads in parallel", msg)
        self.assertIn("MusicBrainz: ", msg)
        self.assertIn("cover downloads: ", msg)

    def test_worker_server_error_is_retried_at_end(self):
        class Flaky(FakeNet):
            def raw(self, url, accept):
                if "coverartarchive" in url:
                    return 503, b""
                return super().raw(url, accept)
        self.assertEqual(self.scan_par(FakeNet(MB, ART), lambda: Flaky(MB, ART), workers=2), 0)
        self.assertTrue(any("hit server errors" in l for l in self.log))
        self.assertEqual(self.outcome(1)["outcome"], "auto")  # the retry at the end used the main connection
        self.assertEqual(self.index()["1"]["how"], "auto")

    def test_repeated_worker_errors_stop_the_run(self):
        class Down(FakeNet):
            def raw(self, url, accept):
                return (503, b"") if "coverartarchive" in url else super().raw(url, accept)
        rev = []
        for i in range(10):
            rev.append({"id": 100 + i, "artists": [{"id": 50 + i, "name": f"band {i}"}], "album": f"record {i}", "year": 2000,
                        "type": "x", "writer": {"id": 1, "name": "w"}, "body": ["x"]})
        mb = dict(MB)
        for i in range(10):
            mb[(f"band {i}", f"record {i}")] = [rg(f"m-{i}", f"Record {i}", f"Band {i}")]
        pathlib.Path(self.root, "data", "reviews.json").write_text(json.dumps(rev), encoding="utf-8")
        self.assertEqual(self.scan_par(FakeNet(mb, ART), lambda: Down(mb, ART), workers=2), 2)
        msg = "\n".join(self.log)
        self.assertIn("HTTP 503", msg)
        self.assertIn("coverartarchive.org", msg)
        self.assertEqual(self.state()["albums"], {})  # nothing wrongly recorded as 'no cover art'


class TestChoices(Base):
    def choose(self, choices):
        p = os.path.join(self.root, "covers-choices.json")
        pathlib.Path(p).write_text(json.dumps(choices))
        return C.cmd_fetch_choices(types.SimpleNamespace(file=p), self.paths, net=FakeNet(MB, ART), img=FakeImaging(),
                                   out=self.log.append)

    def test_fetch_choices(self):
        self.scan(FakeNet(MB, ART))
        self.assertEqual(self.choose({"2": "m-beck2", "3": "none", "8": "noart"}), 0)
        self.assertEqual(self.outcome(8)["outcome"], "review")  # a stale "noart" mark is not believed
        self.assertTrue(any("marked 'no cover art' by the old review page" in l for l in self.log))
        idx = self.index()
        self.assertEqual(idx["2"]["how"], "chosen")
        self.assertEqual(idx["2"]["mbid"], "m-beck2")
        self.assertTrue(idx["2"]["source"].endswith("front-500"))
        by = {r["review_id"]: r["reason"] for r in self.manual()}
        self.assertEqual(by["3"], "none-chosen")
        self.assertNotIn("8", by)
        html = pathlib.Path(self.paths.page).read_text(encoding="utf-8")
        left = json.loads(html.split('type="application/json">')[1].split("</script>")[0])
        self.assertEqual([r["ids"] for r in left], [[8]])  # only the album whose old "noart" mark was ignored is left
        n = len(self.index())
        self.choose({"2": "m-beck1"})   # answered before: not asked or fetched again
        self.assertEqual(self.index()["2"]["mbid"], "m-beck2")
        self.assertEqual(len(self.index()), n)

    def test_choice_without_art(self):
        self.scan(FakeNet(MB, ART))
        self.choose({"2": "m-beck1"})
        self.assertNotIn("2", self.index())
        self.assertEqual({r["review_id"]: r["reason"] for r in self.manual()}["2"], "no-cover-art")


class TestFetchParallel(Base):
    def fetch(self, choices, workers=2, factory=None, net=None, clock=None):
        p = os.path.join(self.root, "covers-choices.json")
        pathlib.Path(p).write_text(json.dumps(choices))
        return C.cmd_fetch_choices(types.SimpleNamespace(file=p, workers=workers), self.paths, net=net or FakeNet(MB, ART),
                                   img=FakeImaging(), out=self.log.append, clock=clock or (lambda: 0),
                                   net_factory=factory or (lambda: FakeNet(MB, ART)))

    def test_same_result_as_one_at_a_time(self):
        self.scan(FakeNet(MB, ART))
        self.assertEqual(self.fetch({"2": "m-beck2", "3": "none", "8": "m-mellow"}, workers=3), 0)
        idx = self.index()
        self.assertEqual((idx["2"]["mbid"], idx["2"]["how"]), ("m-beck2", "chosen"))
        self.assertEqual(idx["8"]["mbid"], "m-mellow")
        self.assertEqual(self.outcome(3)["outcome"], "none")
        self.assertTrue(any("2 chosen cover(s) to fetch (3 downloads in parallel)" in l for l in self.log))
        self.assertTrue(any(l.startswith("  cover downloads: ") for l in self.log))

    def test_progress_line_every_minute(self):
        self.scan(FakeNet(MB, ART))
        t = [0]
        def tick():
            t[0] += 61
            return t[0]
        self.fetch({"2": "m-beck2", "8": "m-mellow"}, workers=1, clock=tick)
        self.assertTrue(any("done:" in l and "min left" in l for l in self.log))

    def test_server_errors_skip_and_stop_without_recording(self):
        class Down(FakeNet):
            def raw(self, url, accept):
                return (503, b"") if "coverartarchive" in url else super().raw(url, accept)
        rev = [{"id": 100 + i, "artists": [{"id": 50 + i, "name": f"band {i}"}], "album": f"record {i}", "year": 2000, "type": "x",
                "writer": {"id": 1, "name": "w"}, "body": ["x"]} for i in range(10)]
        pathlib.Path(self.root, "data", "reviews.json").write_text(json.dumps(rev), encoding="utf-8")
        albums = C.load_albums(self.paths)
        st = {"version": 1, "albums": {k: {"outcome": "review", "candidates": [{"mbid": f"m-{i}"}]} for i, k in enumerate(albums)}}
        C.save_json(self.paths.state, st)
        choices = {str(100 + i): f"m-{i}" for i in range(10)}
        self.assertEqual(self.fetch(choices, workers=2, factory=lambda: Down(MB, ART)), 2)
        msg = "\n".join(self.log)
        self.assertIn("HTTP 503", msg)
        self.assertIn("coverartarchive.org", msg)
        self.assertTrue(all(v["outcome"] == "review" for v in self.state()["albums"].values()))  # nothing marked 'no cover art'


class TestManualCovers(Base):
    def test_hand_placed_cover_wins_and_leaves_list(self):
        self.scan(FakeNet(MB, ART))
        self.assertIn("7", {r["review_id"] for r in self.manual()})
        pathlib.Path(self.paths.hires, "7.png").write_bytes(png(900))
        pathlib.Path(self.paths.hires, "1.jpg").write_bytes(jpeg(800))  # replaces an automatic cover
        C.cmd_add_manual(None, self.paths, img=FakeImaging(), out=self.log.append)
        idx = self.index()
        self.assertEqual(idx["7"]["how"], "manual")
        self.assertEqual(idx["1"]["how"], "manual")
        self.assertEqual(idx["1"]["size"], 800)
        self.assertFalse(os.path.exists(os.path.join(self.paths.hires, "7.png")))
        self.assertTrue(os.path.exists(os.path.join(self.paths.hires, "7-400.jpg")))
        self.assertNotIn("7", {r["review_id"] for r in self.manual()})
        C.cmd_add_manual(None, self.paths, img=FakeImaging(), out=self.log.append)
        self.assertTrue(self.log[-1].startswith("No new"))  # nothing re-processed

    def test_manual_before_scan_skips_lookup(self):
        os.makedirs(self.paths.hires)
        pathlib.Path(self.paths.hires, "10.jpg").write_bytes(jpeg(1000))
        net = FakeNet(MB, ART)
        self.scan(net)
        self.assertFalse(any("simple" in u for u in net.urls))
        self.assertEqual(self.index()["10"]["how"], "manual")


if __name__ == "__main__":
    unittest.main(verbosity=1)
