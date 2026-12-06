"""코드리뷰 12/4(Gemini) 수정 회귀 테스트 — 외부 API는 전부 목으로 막는다.

P0 #4 publish 보류·토큰 검증 / P0 #5 discover 0건 / P0 #6 Veo 선기록·환불
P1 #9 해외 최초등장일 캐시 / P1 #10 covered 기록
"""
import datetime as dt, json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import publish  # noqa: E402
import trend_products as tp  # noqa: E402
import veo  # noqa: E402


class TestDiscoverZero(unittest.TestCase):
    def test_zero_videos_returns_pair(self):
        c = {"trends": {"queries": ["a", "b"]}}
        with mock.patch.object(tp.src, "youtube_search_rich", return_value=[]):
            found, pool = tp.discover(c)          # 예전엔 ValueError(언패킹)
        self.assertEqual((found, pool), ([], []))

    def test_api_failure_returns_pair(self):
        c = {"trends": {"queries": ["a"]}}
        with mock.patch.object(tp.src, "youtube_search_rich", return_value=None):
            self.assertEqual(tp.discover(c), ([], []))


class TestOverseasCache(unittest.TestCase):
    def test_cached_within_ttl(self):
        today = dt.date(2026, 12, 7)
        p = {"key": "k1", "en_keyword": "egg tray"}
        wl = {"k1": {"name": "계란 트레이"}}
        with mock.patch.object(tp.src, "overseas_lead", return_value={"verdict": "korea_first"}) as m:
            a = tp._overseas_cached(wl, p, "계란 트레이", today)
            b = tp._overseas_cached(wl, p, "계란 트레이", today + dt.timedelta(days=3))
            self.assertEqual(m.call_count, 1)       # 3일 뒤엔 캐시
            tp._overseas_cached(wl, p, "계란 트레이", today + dt.timedelta(days=8))
            self.assertEqual(m.call_count, 2)       # 7일 지나면 다시 조회
        self.assertEqual(a, b)

    def test_failure_not_cached(self):
        p = {"key": "k1", "en_keyword": "x"}
        wl = {"k1": {}}
        with mock.patch.object(tp.src, "overseas_lead", return_value=None) as m:
            tp._overseas_cached(wl, p, "x", dt.date(2026, 12, 7))
            tp._overseas_cached(wl, p, "x", dt.date(2026, 12, 7))
        self.assertEqual(m.call_count, 2)
        self.assertNotIn("overseas_cache", wl["k1"])

    def test_no_en_keyword(self):
        self.assertIsNone(tp._overseas_cached({}, {"key": "k"}, "x", dt.date.today()))


class TestCoveredNames(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._orig = (tp.WATCHLIST, tp.COVERED)
        tp.WATCHLIST = os.path.join(self.tmp, "wl.json")
        tp.COVERED = os.path.join(self.tmp, "cov.json")
        json.dump({"egg_tray": {"name": "계란보관 트레이"}, "dryer": {"name": "미니건조기"}},
                  open(tp.WATCHLIST, "w", encoding="utf-8"), ensure_ascii=False)

    def tearDown(self):
        tp.WATCHLIST, tp.COVERED = self._orig

    def test_marks_matching_names(self):
        keys = tp.mark_covered_names(["계란보관 트레이", "없는 상품"])
        self.assertEqual(keys, ["egg_tray"])
        self.assertIn("egg_tray", json.load(open(tp.COVERED, encoding="utf-8")))


class TestVeoLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "veo.json")
        self._usage = veo.USAGE
        veo.USAGE = self.path
        # 기본 인자는 정의 시점 값이라 함수 기본값도 바꿔 준다
        for fn in (veo.charge, veo.refund, veo.spent, veo.usage, veo.within_budget):
            d = list(fn.__defaults__ or ())
            fn.__defaults__ = tuple(self.path if x == self._usage else x for x in d)
        self.img = os.path.join(self.tmp, "f.png")
        open(self.img, "wb").write(b"\x89PNG\r\n\x1a\n")
        os.environ.pop("VEO_DISABLED", None)
        os.environ["VEO_API_KEY"] = "test"

    def tearDown(self):
        for fn in (veo.charge, veo.refund, veo.spent, veo.usage, veo.within_budget):
            d = list(fn.__defaults__ or ())
            fn.__defaults__ = tuple(self._usage if x == self.path else x for x in d)
        veo.USAGE = self._usage
        os.environ.pop("VEO_API_KEY", None)

    def _post_ok(self, *a, **k):
        r = mock.Mock(status_code=200)
        r.json.return_value = {"name": "operations/1"}
        return r

    def test_timeout_keeps_precharge(self):
        """접수 뒤 시간 초과 — 예전엔 장부에서 빠졌다. 이제 선기록이 남는다."""
        with mock.patch.object(veo.requests, "post", side_effect=self._post_ok), \
             mock.patch.object(veo.requests, "get", return_value=mock.Mock(json=lambda: {"done": False})), \
             mock.patch.object(veo.time, "sleep"):
            out = veo.clip("p", self.img, os.path.join(self.tmp, "o.mp4"), seconds=4, timeout=0, poll=0)
        self.assertIsNone(out)
        self.assertGreater(veo.spent(), 0)

    def test_server_error_refunds(self):
        state = {"n": 0}

        def get(*a, **k):
            state["n"] += 1
            return mock.Mock(json=lambda: {"done": True, "error": {"code": 400}})
        with mock.patch.object(veo.requests, "post", side_effect=self._post_ok), \
             mock.patch.object(veo.requests, "get", side_effect=get), \
             mock.patch.object(veo.time, "sleep"):
            out = veo.clip("p", self.img, os.path.join(self.tmp, "o.mp4"), seconds=4, timeout=5, poll=0)
        self.assertIsNone(out)
        self.assertEqual(veo.spent(), 0)


class TestPublishHold(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._hold = publish.HOLD_FILE
        publish.HOLD_FILE = os.path.join(self.tmp, "hold.txt")

    def tearDown(self):
        publish.HOLD_FILE = self._hold
        os.environ.pop("YT_REFRESH_TOKEN", None)

    def test_hold_kept_when_token_invalid(self):
        open(publish.HOLD_FILE, "w").write("403 좀비")
        os.environ["YT_REFRESH_TOKEN"] = "x"
        with mock.patch.object(publish, "token_ok", return_value=False):
            self.assertIn("403 좀비", publish.on_hold())

    def test_hold_released_when_token_valid(self):
        open(publish.HOLD_FILE, "w").write("403 좀비")
        os.environ["YT_REFRESH_TOKEN"] = "x"
        with mock.patch.object(publish, "token_ok", return_value=True):
            self.assertIsNone(publish.on_hold())

    def test_invalid_token_blocks_webhook(self):
        """보류 파일이 없어도 등록된 토큰이 검증 실패면 Make를 부르지 않는다."""
        os.environ["YT_REFRESH_TOKEN"] = "x"
        vid = os.path.join(self.tmp, "short.mp4")
        open(vid, "wb").write(b"0")
        import common
        with mock.patch.dict(os.environ, {"MAKE_UPLOAD_HOOK": "https://hook"}), \
             mock.patch.object(publish, "token_ok", return_value=False), \
             mock.patch.object(publish, "github_release_asset", return_value="https://x/y.mp4") as rel, \
             mock.patch.object(publish, "request_upload") as up, \
             mock.patch.object(common, "telegram_video", return_value=True), \
             mock.patch.object(publish, "telegram_msg"):
            ok = publish.publish(video_path=vid, caption_path=os.path.join(self.tmp, "cap.txt"))
        self.assertFalse(ok)
        rel.assert_not_called()
        up.assert_not_called()


if __name__ == "__main__":
    unittest.main()
