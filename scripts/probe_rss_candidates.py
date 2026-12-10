"""One-off research of official RSS endpoints, executed inside the backend container."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

CANDIDATES = [
    ("technology", "https://www.opennet.ru/opennews/opennews_all_utf.rss"),
    *[(category, f"https://www.vedomosti.ru/rss/rubric/{rubric}") for category, rubric in [
        ("technology", "technology"), ("economy", "economics"), ("cars", "auto"),
        ("society", "politics/social"), ("society", "society"), ("culture", "lifestyle/culture")]],
    *[(category, f"https://www.mk.ru/rss/{rubric}/index.xml") for category, rubric in [
        ("economy", "economics"), ("society", "social"), ("culture", "culture"),
        ("science", "science"), ("sports", "sport")]],
    *[(category, f"https://www.gazeta.ru/export/rss/{rubric}.xml") for category, rubric in [
        ("technology", "tech"), ("economy", "business"), ("cars", "auto"),
        ("society", "social"), ("culture", "culture"), ("science", "science"), ("sports", "sport")]],
    ("science", "https://nplus1.ru/rss"), ("science", "https://indicator.ru/rss"),
    ("health", "https://medportal.ru/rss/news.xml"), ("health", "https://medportal.ru/rss.xml"),
    ("health", "https://medportal.ru/mednovosti/news/rss.xml"),
    ("health", "https://medvestnik.ru/rss.xml"), ("health", "https://medvestnik.ru/rss/news.xml"),
    ("health", "https://www.24health.by/feed/"),
    ("travel", "https://www.trn-news.ru/twfeed"),
    ("travel", "https://www.turizm.ru/news/rss/yandex/"),
    ("travel", "https://www.votpusk.ru/newsrss/news.xml"),
    ("science", "https://ria.ru/export/rss2/science/index.xml"),
    ("cars", "https://rssexport.rbc.ru/autonews/news/30/full.rss"),
    ("sports", "https://www.sport-express.ru/services/materials/news/se/"),
]


def probe(candidate):
    category, url = candidate
    result = {"category": category, "url": url}
    try:
        with urlopen(Request(url, headers={"User-Agent": "PersonalJournalRSS/0.1", "Accept-Encoding": "identity"}), timeout=10) as response:
            raw = response.read(2_000_001)
            result.update(status=response.status, final_url=response.url, bytes=len(raw),
                          etag=response.headers.get("ETag"), modified=response.headers.get("Last-Modified"))
        if len(raw) > 2_000_000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("size_or_dtd")
        root = ET.fromstring(raw)
        items = root.findall(".//item") or root.findall("{http://www.w3.org/2005/Atom}entry")
        now = datetime.now(UTC)
        valid, fresh = 0, 0
        dates = []
        for item in items:
            value = item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date") or item.findtext("{http://www.w3.org/2005/Atom}published")
            if not value:
                continue
            try:
                try: published = parsedate_to_datetime(value)
                except (ValueError, TypeError): published = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if published.tzinfo is None: continue
                published = published.astimezone(UTC)
                valid += 1
                if now - timedelta(hours=48) < published <= now: fresh += 1
                dates.append(published.isoformat())
            except (ValueError, TypeError, OverflowError): pass
        result.update(channel=root.findtext("channel/title"), items=len(items), valid_dates=valid, fresh=fresh,
                      latest=max(dates) if dates else None,
                      sample=[item.findtext("title") for item in items[:2]])
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {error}"
    return result


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(probe, CANDIDATES):
            print(json.dumps(result, ensure_ascii=True), flush=True)
