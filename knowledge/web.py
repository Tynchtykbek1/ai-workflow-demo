"""Read an official web page politely: check robots.txt, short timeout, plain text out."""

from __future__ import annotations

import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urlsplit

from engine import StepError, TransientError

USER_AGENT = "ai-workflow-demo/0.1 (student learning project)"
SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "header", "svg"}


class _TextExtractor(HTMLParser):
    """Keep visible text only. One line per block of text."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        text = " ".join(data.split())
        if text and not self._skip:
            self.lines.append(text)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return "\n".join(parser.lines)


def _get(url: str, timeout: float) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read(2_000_000).decode(charset, errors="replace")
    except urllib.error.HTTPError as error:
        if error.code in (429, 500, 502, 503, 504):
            raise TransientError(f"{url}: HTTP {error.code}") from None
        raise StepError(f"{url}: HTTP {error.code}") from None
    except (urllib.error.URLError, TimeoutError) as error:
        raise TransientError(f"{url}: network error {error}") from None


def allowed_by_robots(url: str, timeout: float = 15) -> bool:
    parts = urlsplit(url)
    robots = urllib.robotparser.RobotFileParser()
    try:
        robots.parse(_get(f"{parts.scheme}://{parts.netloc}/robots.txt", timeout).splitlines())
    except StepError:
        return True  # no robots.txt (404) = no rules
    return robots.can_fetch(USER_AGENT, url)


def fetch_text(url: str, timeout: float = 15) -> str:
    """Download a page and return its visible text. Refuse if robots.txt says no."""
    if not allowed_by_robots(url, timeout):
        raise StepError(f"robots.txt does not allow reading {url}")
    return html_to_text(_get(url, timeout))
