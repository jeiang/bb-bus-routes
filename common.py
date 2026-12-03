"""HTTP and HTML helpers shared by the Barbados bus scrapers."""

import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "bb-bus-routes/1.0 (route and timetable archiver)"
DELAY_SECONDS = 0.3
TIMEOUT_SECONDS = 60


def fetch(url, data=None):
    """GET url, or POST urlencoded data. Retries transient failures twice."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    headers = {"User-Agent": USER_AGENT}
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, data=body, headers=headers)
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                page = response.read().decode("utf-8", "replace")
            time.sleep(DELAY_SECONDS)
            return page
        except urllib.error.URLError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def text(fragment):
    """Visible text of an HTML fragment, with entities decoded and spaces collapsed."""
    fragment = re.sub(r"<br\s*/?>", " ", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return re.sub(r"\s+", " ", html.unescape(fragment).replace("\xa0", " ")).strip()


def balanced_div(page, start):
    """The <div> opening at start, including everything nested inside it."""
    depth = 0
    for match in re.finditer(r"<(/?)div\b[^>]*>", page[start:]):
        depth += -1 if match.group(1) else 1
        if depth == 0:
            return page[start : start + match.end()]
    raise ValueError("unbalanced <div> at offset %d" % start)


def paragraphs(fragment):
    return [t for t in (text(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", fragment, re.S)) if t]


def list_items(fragment):
    return [t for t in (text(li) for li in re.findall(r"<li[^>]*>(.*?)</li>", fragment, re.S)) if t]


def write_json(path, payload):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def timestamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
