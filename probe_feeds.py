from datetime import datetime, timedelta, timezone
import news_bot as b

NYT = "https://rss.nytimes.com/services/xml/rss/nyt/"
CNBC = "https://www.cnbc.com/id/%s/device/rss/rss.html"
FEEDS = {
    "NYT world": NYT + "World.xml", "NYT business": NYT + "Business.xml",
    "NYT tech": NYT + "Technology.xml",
    "CNBC world": CNBC % "100727362", "CNBC business": CNBC % "10001147",
    "CNBC tech": CNBC % "19854910",
    "DW world": "https://rss.dw.com/xml/rss-en-world",
    "DW business": "https://rss.dw.com/xml/rss-en-bus",
    "France24": "https://www.france24.com/en/rss",
    "CNA world": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6311",
    "SCMP world": "https://www.scmp.com/rss/91/feed",
    "Nikkei Asia": "https://asia.nikkei.com/rss/feed/nar",
    "The Verge": "https://www.theverge.com/rss/index.xml",
    "Ars Technica": "https://feeds.arstechnica.com/arstechnica/index",
}
now = datetime.now(timezone.utc)
for name, url in FEEDS.items():
    try:
        items = b.parse_feed(b.http(url), "x", name)
        fresh = sum(1 for i in items if now - i["date"] <= timedelta(hours=24))
        print(f"RESULT {name} | items={len(items)} fresh={fresh}")
    except Exception as exc:
        print(f"RESULT {name} | ERROR {exc}")
