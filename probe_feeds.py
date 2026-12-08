from datetime import datetime, timedelta, timezone
import news_bot as b

NYT = "https://rss.nytimes.com/services/xml/rss/nyt/"
CNBC = "https://www.cnbc.com/id/%s/device/rss/rss.html"
FEEDS = {
    "SecurityWeek": "https://www.securityweek.com/feed/",
    "Dark Reading": "https://www.darkreading.com/rss.xml",
    "The Hacker News": "https://feeds.feedburner.com/TheHackersNews",
}
now = datetime.now(timezone.utc)
for name, url in FEEDS.items():
    try:
        items = b.parse_feed(b.http(url), "x", name)
        fresh = sum(1 for i in items if now - i["date"] <= timedelta(hours=24))
        print(f"RESULT {name} | items={len(items)} fresh={fresh}")
    except Exception as exc:
        print(f"RESULT {name} | ERROR {exc}")
