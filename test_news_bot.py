"""Chạy: python3 -m unittest -v (không cần mạng, dùng dữ liệu giả)."""
import io
import json
import unittest
import urllib.error
from datetime import datetime, timezone
from unittest import mock

import news_bot as bot

NOW = datetime(2026, 12, 8, 23, 47, tzinfo=timezone.utc)


def rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link><pubDate>{d}</pubDate>"
        f"<description>mo ta</description></item>" for t, u, d in items)
    return f"<rss><channel>{body}</channel></rss>".encode()


FRESH = "Tue, 08 Dec 2026 20:00:00 GMT"
OLD = "Sun, 06 Dec 2026 20:00:00 GMT"


def fake_fetch(url):
    if "bbci" in url and "world" in url:
        return rss(("Leaders meet to discuss shipping safety", "https://a.example/1", FRESH),
                   ("Old story from two days ago", "https://a.example/2", OLD))
    if "aljazeera" in url:
        return rss(("Leaders meet to discuss shipping safety", "https://b.example/1", FRESH))
    if "techcrunch" in url:
        return rss(("New chip &amp; memory prices &lt;rise&gt;", "https://c.example/1?utm=x", FRESH))
    raise OSError("nguon gia bi loi")


def items():
    with mock.patch("sys.stderr", new=io.StringIO()):
        return bot.collect(now=NOW, fetch=fake_fetch)


class BotTest(unittest.TestCase):
    def test_collect_filters_old_and_duplicates(self):
        found = items()
        self.assertEqual(len(found), 2)
        self.assertEqual([i["id"] for i in found], [1, 2])

    def test_atom_feed(self):
        raw = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title>'
               b'<link href="https://d.example/1"/><updated>2026-12-08T20:00:00Z</updated>'
               b'</entry></feed>')
        self.assertEqual(bot.parse_feed(raw, "Công nghệ", "X")[0]["link"],
                         "https://d.example/1")

    def test_links_come_from_feed_not_model(self):
        answer = {"Thế giới": [{"text": "Tin <b>giả</b>", "ids": [1]},
                               {"text": "Không có nguồn", "ids": [999]}]}
        digest = bot.build_digest(items(), "key", ask=lambda *a: answer, now=NOW)
        self.assertIn("https://a.example/1", digest.replace("b.example", "a.example"))
        self.assertNotIn("Không có nguồn", digest)
        self.assertIn("Tin giả", digest)
        self.assertIn("09/12/2026", digest)  # giờ Việt Nam

    def test_tries_next_model_then_falls_back(self):
        tried = []

        def broken(model, *_):
            tried.append(model)
            raise RuntimeError("429")

        with mock.patch("time.sleep"), mock.patch("sys.stderr", new=io.StringIO()):
            digest = bot.build_digest(items(), "key", ask=broken, now=NOW)
        self.assertEqual(tried, bot.MODELS)
        self.assertIn("tiêu đề gốc", digest)

    def test_split_long_message(self):
        text = "\n".join(["x" * 300] * 40)
        chunks = bot.split_message(text)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c) <= bot.TELEGRAM_LIMIT for c in chunks))
        self.assertEqual("\n".join(chunks), text)

    def test_telegram_send_and_token_not_leaked(self):
        sent = []
        with mock.patch("time.sleep"):
            bot.send_telegram("xin chào", "TOKEN", "1",
                              post=lambda url, data, headers: sent.append(json.loads(data)))
        self.assertEqual(sent[0]["text"], "xin chào")

        def fail(url, data, headers):
            raise urllib.error.HTTPError(url, 401, "no", {}, None)

        with self.assertRaises(SystemExit) as ctx:
            bot.send_telegram("a", "SECRET", "1", post=fail)
        self.assertNotIn("SECRET", str(ctx.exception))

    def test_many_recipients_one_failure(self):
        self.assertEqual(bot.parse_chat_ids(" 1, -100,\n1 ;2 "), ["1", "-100", "2"])
        sent = []

        def send(text, token, chat_id):
            if chat_id == "222":
                raise SystemExit("Telegram trả lỗi HTTP 403")
            sent.append(chat_id)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", new=out), mock.patch("sys.stderr", new=err):
            with self.assertRaises(SystemExit):
                bot.broadcast("a", "t", ["111", "222", "333"], send=send)
        self.assertEqual(sent, ["111", "333"])
        self.assertNotIn("222", out.getvalue() + err.getvalue())


if __name__ == "__main__":
    unittest.main()
