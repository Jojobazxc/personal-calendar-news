import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from defusedxml.ElementTree import fromstring

MAX_AGE = timedelta(hours=48)


def utc_now() -> datetime:
    # SQLite stores UTC timestamps without an offset. Calendar dates never enter this module.
    return datetime.now(UTC).replace(tzinfo=None)


def stamp(value: datetime | None) -> str | None:
    return value.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z") if value else None


def canonical_url(value: str) -> str:
    if len(value) > 2048 or re.search(r"[\x00-\x20\x7f]", value):
        raise ValueError("invalid_url")
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError("invalid_url")
    if parts.username or parts.password:
        raise ValueError("invalid_url")
    host = parts.hostname.encode("idna").decode().lower()
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    if port and (parts.scheme.lower(), port) not in {("http", 80), ("https", 443)}:
        host += f":{port}"
    tracking = {"fbclid", "gclid", "yclid", "ysclid", "_openstat", "mc_cid", "mc_eid"}
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in tracking
    ]
    # Sorting keys is stable: repeated values keep their original order.
    query.sort(key=lambda pair: pair[0])
    return urlunsplit((parts.scheme.lower(), host, parts.path or "/", urlencode(query), ""))


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def title_text(value: str) -> str:
    parser = PlainText()
    parser.feed(value[:10000])
    return " ".join(" ".join(parser.parts).split())[:500]


def publication_date(value: str) -> datetime:
    try:
        parsed = parsedate_to_datetime(value)
    except (ValueError, TypeError):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("missing_timezone")
    return parsed.astimezone(UTC).replace(tzinfo=None)


def parse_feed(body: bytes, now: datetime, max_items: int = 1000) -> list[dict]:
    root = fromstring(body, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    local = lambda tag: tag.rsplit("}", 1)[-1]  # noqa: E731
    if local(root.tag).lower() not in {"rss", "rdf", "feed"}:
        raise ValueError("invalid_feed")
    entries = [node for node in root.iter() if local(node.tag) in {"item", "entry"}]
    articles = []
    for entry in entries[:max_items]:
        fields = {}
        for node in entry:
            tag = local(node.tag)
            if tag == "link" and node.attrib.get("href"):
                if node.attrib.get("rel", "alternate") == "alternate":
                    fields["link"] = node.attrib["href"]
            elif tag not in fields:
                fields[tag] = "".join(node.itertext()).strip()
        try:
            published = publication_date(
                fields.get("pubDate") or fields.get("published") or fields.get("date") or ""
            )
            if not now - MAX_AGE < published <= now:
                continue
            url = canonical_url(fields.get("link", ""))
            title = title_text(fields.get("title", ""))
            if not title:
                continue
            articles.append(
                {"title": title, "url": url, "canonical_url": url, "published_at": published}
            )
        except (ValueError, TypeError, OverflowError, UnicodeError):
            continue
    return articles
