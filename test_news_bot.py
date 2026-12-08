"""Chạy: python3 -m unittest -v (không cần mạng, dùng dữ liệu giả)."""
import http.client
import io
import json
import os
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock

import news_bot as bot

NOW = datetime(2026, 12, 8, 23, 47, tzinfo=timezone.utc)
FRESH = "Tue, 08 Dec 2026 20:00:00 GMT"
OLD = "Sun, 06 Dec 2026 20:00:00 GMT"


def rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link><pubDate>{d}</pubDate>"
        f"<description>mo ta</description></item>" for t, u, d in items)
    return f"<rss><channel>{body}</channel></rss>".encode()


def fake_fetch(url):
    if "bbci" in url and "world" in url:
        return rss(("Leaders meet to discuss shipping safety", "https://a.example/1", FRESH),
                   ("Old story from two days ago", "https://a.example/2", OLD))
    if "aljazeera" in url:
        return rss(("Leaders meet to discuss shipping safety", "https://b.example/1", FRESH))
    if "techcrunch" in url:
        return rss(("New chip &amp; memory prices &lt;rise&gt;", "https://c.example/1?utm=x", FRESH))
    raise OSError("nguon gia bi loi")


def items(seen=()):
    with mock.patch("sys.stderr", new=io.StringIO()):
        return bot.collect(now=NOW, fetch=fake_fetch, seen=seen, retry_wait=0)[0]


def http_error(code, body=b""):
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(body))


def ticking(step=20):
    """Đồng hồ giả: mỗi lần hỏi trôi thêm step giây, để vòng thử lại hết giờ nhanh."""
    now = [0]

    def clock():
        now[0] += step
        return now[0]
    return clock


def quiet():
    return mock.patch("sys.stderr", new=io.StringIO())


class FeedTest(unittest.TestCase):
    def test_collect_filters_old_and_duplicates(self):
        with quiet():
            found, failed = bot.collect(now=NOW, fetch=fake_fetch, retry_wait=0)
        self.assertEqual([i["id"] for i in found], [1, 2])
        self.assertEqual(len(failed), len(bot.FEEDS) - 3)

    def test_transient_feed_error_is_retried_once(self):
        calls = []

        def flaky(url):
            calls.append(url)
            if "techcrunch" not in url:
                raise ValueError("không phải lỗi mạng")  # không tải lại
            if calls.count(url) == 1:
                raise http.client.IncompleteRead(b"")
            return fake_fetch(url)

        with quiet():
            found, failed = bot.collect(now=NOW, fetch=flaky, retry_wait=0)
        self.assertEqual(len(found), 1)
        self.assertEqual(len(calls), len(bot.FEEDS) + 1)
        for code, expected in ((503, True), (403, True), (404, False)):
            err = http_error(code)
            self.assertEqual(bot.transient(err), expected)
            err.close()

    def test_same_story_from_other_outlet_is_merged_and_counted(self):
        found = items()
        world = next(i for i in found if i["section"] == "Thế giới")
        self.assertEqual(bot.coverage(world), 2)
        self.assertEqual(world["also"][0]["source"], "Al Jazeera")
        self.assertIn('"so_bao": 2', bot.build_prompt(found))
        links = bot.links_for([world])
        self.assertIn("a.example/1", links)
        self.assertIn("b.example/1", links)

    def test_more_than_three_outlets_shows_count(self):
        item = {"source": "A", "link": "https://a/1",
                "also": [{"source": s, "link": f"https://{s}/1"} for s in "BCDE"]}
        self.assertTrue(bot.links_for([item]).endswith("+2 báo"))

    def test_balance_puts_widely_covered_story_first(self):
        base = {"section": "Kinh tế", "source": "X", "title": "t", "desc": "", "link": "l"}
        lone = {**base, "title": "lone", "also": []}
        big = {**base, "title": "big", "also": [{"source": "Y", "link": "m"}]}
        self.assertEqual(bot.balance([lone, big])[0]["title"], "big")

    def test_feed_403_is_tried_three_times(self):
        calls = []

        def blocked(url):
            calls.append(url)
            raise http_error(403)

        with quiet():
            found, failed = bot.collect(now=NOW, fetch=blocked, retry_wait=0)
        self.assertEqual(len(calls), bot.FEED_TRIES * len(bot.FEEDS))
        self.assertEqual(len(failed), len(bot.FEEDS))

    def test_atom_feed(self):
        raw = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title>'
               b'<link href="https://d.example/1"/><updated>2026-12-08T20:00:00Z</updated>'
               b'</entry></feed>')
        self.assertEqual(bot.parse_feed(raw, "Công nghệ", "X")[0]["link"],
                         "https://d.example/1")

    def test_tuoi_tre_date_is_vietnam_time(self):
        dt = bot.parse_date("12/8/2026 5:05:00 PM")
        self.assertEqual(dt, datetime(2026, 12, 8, 10, 5, tzinfo=timezone.utc))
        self.assertIsNone(bot.parse_date("không phải ngày"))

    def test_skip_video_and_strip_tracking(self):
        raw = rss(("Clip", "https://x.example/video/1", FRESH),
                  ("Live", "https://x.example/europe/20261208-live-ukraine", FRESH),
                  ("Bai", "https://x.example/news/2?utm_source=rss&amp;id=5&amp;traffic_source=rss", FRESH))
        found = bot.parse_feed(raw, "Thế giới", "X")
        self.assertEqual([i["link"] for i in found], ["https://x.example/news/2?id=5"])

    def test_vietnamese_short_words_kept(self):
        self.assertIn("mỹ", bot.words("Mỹ áp thuế với hàng Việt Nam"))
        self.assertNotIn("với", bot.words("Mỹ áp thuế với hàng Việt Nam"))

    def test_history_skips_stories_sent_before(self):
        seen = [{"link": "https://a.example/1", "title": "x", "date": ""},
                {"link": "https://z.example", "title": "New chip memory prices rise",
                 "date": ""}]
        self.assertEqual(items(seen), [])

    def test_history_load_save_and_prune(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.json")
            self.assertEqual(bot.load_history(path, NOW), [])
            old = [{"date": (NOW - timedelta(days=20)).isoformat(), "link": "a", "title": "a"}]
            bot.save_history(path, old, items()[:1], NOW)  # tin có thêm 1 báo cùng đưa
            with open(path, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 3)
            kept = bot.load_history(path, NOW)
            self.assertEqual([k["link"] for k in kept],
                             ["https://a.example/1", "https://b.example/1"])
            with open(path, "w") as f:
                f.write("hỏng")
            with quiet():
                self.assertEqual(bot.load_history(path, NOW), [])


def no_article(url):
    raise OSError("không có mạng trong test")


class SummaryTest(unittest.TestCase):
    def setUp(self):
        q = quiet()
        q.start()
        self.addCleanup(q.stop)
        a = mock.patch.object(bot, "fetch_article", no_article)
        a.start()
        self.addCleanup(a.stop)

    def test_links_come_from_feed_not_model(self):
        answer = {"Thế giới": [{"text": "Tin <b>giả</b>", "ids": ["1"]}],
                  "Công nghệ": [{"text": "Chip", "ids": [2]}]}
        digest, used, note = bot.build_digest(items(), "key", now=NOW,
                                              ask=lambda *a: answer)
        self.assertIn("https://a.example/1", digest)
        self.assertIn("Tin giả", digest)
        self.assertIn("09/12/2026", digest)  # giờ Việt Nam
        self.assertEqual(len(used), 2)
        self.assertIsNone(note)

    def test_bad_answer_is_sent_back_once(self):
        prompts = []
        good = {"Thế giới": [{"text": "A", "ids": [1]}], "Công nghệ": [{"text": "B", "ids": [2]}]}

        def ask(model, prompt, key):
            prompts.append(prompt)
            return {"Thế giới": [{"text": "A", "ids": [999]}]} if len(prompts) == 1 else good

        with quiet():
            digest, _, note = bot.build_digest(items(), "key", now=NOW, ask=ask)
        self.assertEqual(len(prompts), 2)
        self.assertIn("id 999", prompts[1])
        self.assertIsNone(note)

    def test_same_source_merge_is_flagged_and_shown_once(self):
        data = [{"id": 1, "section": "Kinh tế", "source": "Thanh Niên", "link": "https://t/1", "title": "A"},
                {"id": 2, "section": "Kinh tế", "source": "Thanh Niên", "link": "https://t/2", "title": "B"}]
        picks, problems = bot.render_summary({"Kinh tế": [{"text": "AB", "ids": [1, 2]}]}, data)
        self.assertEqual(bot.format_picks(picks)[0].count("Thanh Niên"), 1)
        self.assertEqual(len(picks[0]["refs"]), 2)
        self.assertTrue(any("cùng một báo" in p for p in problems))

    def test_malformed_answers_do_not_crash(self):
        for answer in ([], {"Thế giới": {"text": "a"}}, {"Thế giới": ["x", {"ids": True}]}):
            picks, problems = bot.render_summary(answer, items())
            self.assertEqual(picks, [])
            self.assertTrue(problems)

    def test_overload_keeps_retrying_until_time_is_up_then_titles(self):
        tried, waits = [], []

        def broken(model, *_):
            tried.append(model)
            raise http_error(503)

        digest, used, note = bot.build_digest(items(), "key", now=NOW, ask=broken,
                                              sleep=waits.append, clock=ticking(5))
        m = bot.MODELS
        self.assertEqual(tried[:5], [m[0], m[0], m[1], m[2], m[0]])
        self.assertGreater(len(tried), 2 * len(m))
        self.assertEqual(waits[:4], [5, 10, 20, 30])
        self.assertTrue(all(w <= bot.MAX_WAIT for w in waits))
        self.assertIn("tiêu đề gốc", digest)
        self.assertIn("Gemini", note)
        self.assertEqual(len(used), 2)

    def test_unfixable_errors_drop_model_without_waiting(self):
        tried = []

        def ask(model, prompt, key):
            tried.append(model)
            if model == bot.MODELS[0]:
                raise http_error(404)
            if model == bot.MODELS[1]:
                body = json.dumps({"error": {
                    "status": "RESOURCE_EXHAUSTED", "message": "You exceeded your current quota " + "x" * 200,
                    "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}).encode()
                raise http_error(429, body)
            return {"Thế giới": [{"text": "A", "ids": [1]}], "Công nghệ": [{"text": "B", "ids": [2]}]}

        result = bot.summarize(items(), "key", ask=ask, sleep=self.fail, clock=ticking())
        self.assertEqual(result[1], bot.MODELS[2])
        self.assertEqual(tried, list(bot.MODELS))

    def test_article_text_keeps_paragraphs_only(self):
        page = ("<html><nav><p>" + "menu " * 20 + "</p></nav><article>"
                "<p>Ngắn</p><p>" + "Nội dung chính của bài viết. " * 3 + "</p>"
                "<script>var x = '<p>không lấy</p>';</script></article>"
                "<footer><p>" + "bản quyền " * 10 + "</p></footer></html>").encode()
        text = bot.article_text(page)
        self.assertTrue(text.startswith("Nội dung chính"))
        self.assertNotIn("menu", text)
        self.assertNotIn("bản quyền", text)
        long_page = ("<p>" + "chữ " * 200 + "</p>") * 5
        self.assertLessEqual(len(bot.article_text(long_page.encode())), bot.ARTICLE_CHARS)

    def test_second_pass_rewrites_from_article(self):
        first = {"Thế giới": [{"text": "Bản lượt 1", "ids": [1]}],
                 "Công nghệ": [{"text": "Chip lượt 1", "ids": [2]}]}
        prompts = []

        def ask(model, prompt, key):
            prompts.append(prompt)
            if len(prompts) == 1:
                return first
            return {"items": [{"n": 1, "text": "Bản đúng theo bài gốc"}, {"n": 9, "text": "ZZZ"}]}

        fetched = []

        def fetch(url):
            fetched.append(url)
            if "a.example" in url:
                raise OSError("báo chặn")  # thử báo thứ hai
            return "Bài gốc " * 40 if "b.example" in url else ""

        digest, used, note = bot.build_digest(items(), "key", now=NOW, ask=ask, fetch=fetch)
        self.assertIn("Bản đúng theo bài gốc", digest)
        self.assertIn("Chip lượt 1", digest)  # không có bài gốc thì giữ nguyên
        self.assertNotIn("ZZZ", digest)
        self.assertIn("1/2 ý viết lại theo bài gốc: gemini-3.5-flash", digest)
        self.assertIn("bai_goc", prompts[1])
        self.assertEqual(fetched[:2], ["https://a.example/1", "https://b.example/1"])
        self.assertIsNone(note)

    def test_second_pass_failure_keeps_first_pass(self):
        first = {"Thế giới": [{"text": "Bản lượt 1", "ids": [1]}],
                 "Công nghệ": [{"text": "Chip", "ids": [2]}]}
        calls = []

        def ask(model, prompt, key):
            calls.append(model)
            if len(calls) == 1:
                return first
            raise http_error(503)

        digest, _, note = bot.build_digest(items(), "key", now=NOW, ask=ask, clock=ticking(5),
                                           sleep=lambda s: None, fetch=lambda u: "Bài gốc " * 40)
        self.assertIn("Bản lượt 1", digest)
        self.assertNotIn("bài gốc", digest)
        self.assertGreater(len(calls), 1 + len(bot.MODELS))  # lượt 2 thử lại tới khi hết giờ
        self.assertIsNone(note)

    def test_second_pass_uses_next_model_and_names_it(self):
        first = {"Thế giới": [{"text": "A", "ids": [1]}], "Công nghệ": [{"text": "B", "ids": [2]}]}
        calls = []

        def ask(model, prompt, key):
            calls.append(model)
            if len(calls) == 1:
                return first
            if model == bot.MODELS[0]:
                raise http_error(503)
            return {"items": [{"n": 1, "text": "A mới"}, {"n": 2, "text": "B mới"}]}

        waits = []
        digest, _, _ = bot.build_digest(items(), "key", now=NOW, ask=ask, sleep=waits.append,
                                        fetch=lambda u: "Bài gốc " * 40)
        self.assertEqual(calls, [bot.MODELS[0]] * 3 + [bot.MODELS[1]])
        self.assertEqual(waits, [5, 10])
        self.assertIn(f"Chọn tin: {bot.MODELS[0]} · 2/2 ý viết lại theo bài gốc: {bot.MODELS[1]}",
                      digest)

    def test_second_pass_timeout_is_retried_then_next_model(self):
        first = {"Thế giới": [{"text": "A", "ids": [1]}], "Công nghệ": [{"text": "B", "ids": [2]}]}
        calls = []

        def ask(model, prompt, key):
            calls.append(model)
            if len(calls) == 1:
                return first
            if model == bot.MODELS[0]:
                raise TimeoutError("chậm")
            return {"items": [{"n": 1, "text": "A mới"}]}

        waits = []
        digest, _, _ = bot.build_digest(items(), "key", now=NOW, ask=ask, sleep=waits.append,
                                        fetch=lambda u: "Bài gốc " * 40)
        self.assertEqual(calls, [bot.MODELS[0]] * 3 + [bot.MODELS[1]])
        self.assertEqual(waits, [5, 10])
        self.assertIn("A mới", digest)

    def test_second_pass_skipped_when_time_is_short(self):
        ticks = iter([0, 0, 0, 0, bot.GEMINI_BUDGET - 10] + [bot.GEMINI_BUDGET - 10] * 20)
        answers = [{"Thế giới": [{"text": "A", "ids": [1]}], "Công nghệ": [{"text": "B", "ids": [2]}]}]
        digest, _, _ = bot.build_digest(items(), "key", now=NOW, ask=lambda *a: answers.pop(0),
                                        clock=lambda: next(ticks), fetch=lambda u: "x " * 200)
        self.assertIn("A", digest)
        self.assertEqual(answers, [])  # chỉ một lần gọi Gemini

    def test_error_reason_is_read_and_short(self):
        body = json.dumps({"error": {"status": "UNAVAILABLE", "message": "x" * 500}}).encode()
        reason = bot.error_reason(http_error(503, body))
        self.assertTrue(reason.startswith("UNAVAILABLE: x"))
        self.assertLessEqual(len(reason), 160)
        self.assertEqual(bot.error_reason(http_error(503)), "")

    def test_time_budget_stops_gemini(self):
        clock = iter([0, bot.GEMINI_BUDGET + 1] + [10 ** 6] * 20)
        with quiet():
            result = bot.summarize(items(), "key", ask=lambda *a: self.fail("không được gọi"),
                                   clock=lambda: next(clock))
        self.assertIsNone(result)


class TelegramTest(unittest.TestCase):
    def test_split_long_message(self):
        text = "\n".join(["x" * 300] * 40)
        chunks = bot.split_message(text)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c) <= bot.TELEGRAM_LIMIT for c in chunks))
        self.assertEqual("\n".join(chunks), text)

    def test_sections_are_collapsible_and_never_split_inside(self):
        answer = {s: [{"text": "y" * 500, "ids": [n]}] for n, s in enumerate(bot.SECTIONS, 1)}
        data = [{"id": n, "section": s, "source": "X", "link": f"https://x/{n}", "title": "t"}
                for n, s in enumerate(bot.SECTIONS, 1)]
        blocks = bot.format_picks(bot.render_summary(answer, data)[0])
        self.assertTrue(all(bot.QUOTE_OPEN in b for b in blocks))
        chunks = bot.split_message("\n\n".join(["Tiêu đề"] + blocks * 3), limit=2500)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 2500)
            self.assertEqual(chunk.count(bot.QUOTE_OPEN), chunk.count(bot.QUOTE_CLOSE))

    def test_html_rejected_falls_back_to_plain_quote(self):
        sent = []

        def post(url, data, headers):
            text = json.loads(data)["text"]
            sent.append(text)
            if bot.QUOTE_OPEN in text:
                raise http_error(400)

        bot.send_telegram(bot.section_block("Kinh tế", ["• a"]), "T", "1", post=post,
                          sleep=lambda s: None)
        self.assertEqual(len(sent), 2)
        self.assertNotIn("blockquote", sent[1])

    def test_retry_on_429_and_token_not_leaked(self):
        calls, waits = [], []

        def post(url, data, headers):
            calls.append(json.loads(data))
            if len(calls) == 1:
                raise http_error(429, b'{"parameters": {"retry_after": 7}}')

        bot.send_telegram("xin chào", "TOKEN", "1", post=post, sleep=waits.append)
        self.assertEqual(len(calls), 2)
        self.assertEqual(waits[0], 7)

        def fail(url, data, headers):
            raise http_error(401)

        with self.assertRaises(SystemExit) as ctx:
            bot.send_telegram("a", "SECRET", "1", post=fail, sleep=lambda s: None)
        self.assertNotIn("SECRET", str(ctx.exception))

    def test_many_recipients_one_failure(self):
        self.assertEqual(bot.split_list(" 1, -100,\n1 ;2 "), ["1", "-100", "2"])
        sent = []

        def send(text, token, chat_id):
            if chat_id == "222":
                raise SystemExit("Telegram trả lỗi HTTP 403")
            sent.append(chat_id)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", new=out), mock.patch("sys.stderr", new=err):
            failed = bot.broadcast("a", "t", ["111", "222", "333"], send=send)
        self.assertEqual(failed, [2])
        self.assertEqual(sent, ["111", "333"])
        self.assertNotIn("222", out.getvalue() + err.getvalue())

    def test_alert_escapes_text(self):
        got = []
        bot.alert(["lỗi <x>"], "t", "1", send=lambda text, *a: got.append(text))
        self.assertIn("lỗi &lt;x&gt;", got[0])
        bot.alert([], "t", "1", send=lambda *a: self.fail("không cần báo"))


class MainTest(unittest.TestCase):
    def run_main(self, env, digest=("D", [], None), failed=(), patch_digest=True):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.json")
            alerts = []
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(bot, "HISTORY_FILE", path), \
                    mock.patch.object(bot, "collect", return_value=(items(), [])), \
                    mock.patch.object(bot, "alert", lambda p, t, c: alerts.append((p, c))), \
                    mock.patch("sys.stdout", new=io.StringIO()), quiet():
                if patch_digest:
                    with mock.patch.object(bot, "build_digest", return_value=digest), \
                            mock.patch.object(bot, "broadcast", return_value=list(failed)):
                        code = bot.main()
                else:
                    code = bot.main()
            saved = os.path.exists(path)
        return code, saved, alerts

    def test_no_telegram_prints_and_keeps_history(self):
        code, saved, _ = self.run_main({})
        self.assertEqual(code, 0)
        self.assertFalse(saved)

    def test_nothing_new_is_not_an_error(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(bot, "collect", return_value=([], [])), \
                mock.patch("sys.stdout", new=io.StringIO()), quiet():
            self.assertEqual(bot.main(), 0)
        failed = [f[1] for f in bot.FEEDS]
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(bot, "collect", return_value=([], failed)), \
                mock.patch("sys.stdout", new=io.StringIO()), quiet():
            self.assertEqual(bot.main(), 1)

    def test_sent_saves_history_and_alerts_admin(self):
        env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "5,6",
               "TELEGRAM_ADMIN_CHAT_ID": "9"}
        code, saved, alerts = self.run_main(env, digest=("D", items(), "Gemini lỗi"),
                                            failed=[2])
        self.assertEqual(code, 1)
        self.assertTrue(saved)
        self.assertEqual(alerts[0][1], "9")
        self.assertEqual(len(alerts[0][0]), 2)

    def test_dry_run_sends_nothing_and_uses_chosen_models(self):
        env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "5", "DRY_RUN": "1",
               "GEMINI_MODELS": "m1, m2"}
        with tempfile.TemporaryDirectory() as d:
            summary = os.path.join(d, "summary.md")
            env["GITHUB_STEP_SUMMARY"] = summary
            digest = mock.Mock(return_value=("A\nB", items(), None))
            with mock.patch.object(bot, "build_digest", digest), \
                    mock.patch.object(bot, "broadcast", lambda *a: self.fail("không được gửi")):
                code, saved, _ = self.run_main(env, patch_digest=False)
            with open(summary, encoding="utf-8") as f:
                self.assertEqual(f.read(), "A<br>\nB\n")
        self.assertEqual(code, 0)
        self.assertFalse(saved)
        self.assertEqual(digest.call_args.kwargs["models"], ["m1", "m2"])

    def test_backup_schedule_skips_slot_already_sent(self):
        slot_sent = (datetime(2026, 12, 8, 12, 12, tzinfo=timezone.utc)).isoformat()  # 19:12 VN
        late = datetime(2026, 12, 8, 13, 10, tzinfo=timezone.utc)                     # 20:10 VN
        self.assertEqual(bot.current_slot(late).strftime("%H:%M"), "19:10")
        self.assertEqual(bot.current_slot(datetime(2026, 12, 8, 23, 0, tzinfo=timezone.utc))
                         .strftime("%d %H:%M"), "08 19:10")  # 06:00 VN ngày 9: mốc tối hôm trước
        self.assertTrue(bot.already_sent([{"date": slot_sent}], late))
        earlier = (datetime(2026, 12, 8, 7, 15, tzinfo=timezone.utc)).isoformat()      # 14:15 VN
        self.assertFalse(bot.already_sent([{"date": earlier}, {"date": "hỏng"}], late))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump([{"date": slot_sent, "link": "x", "title": "x"}], f)
            with mock.patch.dict(os.environ, {"SCHEDULED": "1"}, clear=True), \
                    mock.patch.object(bot, "HISTORY_FILE", path), \
                    mock.patch.object(bot, "datetime", wraps=datetime) as fake_dt, \
                    mock.patch.object(bot, "collect", lambda *a, **k: self.fail("không được chạy")), \
                    mock.patch("sys.stdout", new=io.StringIO()), quiet():
                fake_dt.now.return_value = late
                self.assertEqual(bot.main(), 0)


if __name__ == "__main__":
    unittest.main()
