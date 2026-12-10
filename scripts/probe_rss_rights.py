"""One-off publisher conditions research; never used by the application RSS worker."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from urllib.request import Request, urlopen

URLS = [
    "https://3dnews.ru/", "https://www.opennet.ru/", "https://www.autonews.ru/",
    "https://www.gazeta.ru/copyright.shtml", "https://medvestnik.ru/pages/eula.html",
    "https://www.tourdom.ru/", "https://www.sport-express.ru/company/rss/",
]


def check(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": "PersonalJournalRSS/1.0"}), timeout=10) as r:
            html = r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", errors="replace")
            text = unescape(re.sub("<[^>]+>", " ", html))
            text = " ".join(text.split())
            snippets = [text[max(0, m.start()-80):m.start()+420] for m in re.finditer(
                r"\u043f\u0435\u0440\u0435\u043f\u0435\u0447\u0430\u0442|\u0438\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043d\u0438[\u0435\u044f] \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b|\u0433\u0438\u043f\u0435\u0440\u0441\u0441\u044b\u043b|\u043f\u0438\u0441\u044c\u043c\u0435\u043d\u043d\u043e\u0433\u043e \u0440\u0430\u0437\u0440\u0435\u0448|\u043a\u043e\u043f\u0438\u0440\u043e\u0432\u0430\u043d\u0438\u0435|All rights", text, re.I)]
            links = re.findall(r'href=[\'"]([^\'"]*(?:copyright|terms|condition|usage|prav|eula)[^\'"]*)', html, re.I)
            excerpt = " ".join(" ".join(snippets).split()[:25])
            return dict(url=url, status=r.status, rights_notice_found=bool(snippets),
                        excerpt=excerpt, links=links)
    except Exception as exc:
        return dict(url=url, error=f"{type(exc).__name__}: {exc}")


with ThreadPoolExecutor(max_workers=5) as pool:
    for result in pool.map(check, URLS):
        print(json.dumps(result, ensure_ascii=True), flush=True)
