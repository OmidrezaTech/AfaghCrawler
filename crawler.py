"""Bounded collection from administrator-approved public sources."""

import http.client
import io
import ipaddress
import os
import posixpath
import re
import socket
import ssl
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

AGENT = "AfaghCrawler/1.0"
MAX_TEXT = 60_000
MAX_PAGES = 10
MAX_PDF = 12 * 1024 * 1024
SPACE = re.compile(r"\s+")
SKIP_TAGS = {"script", "style", "nav", "header", "aside", "footer", "noscript", "svg", "template", "select", "textarea"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BREAK_TAGS = {"article", "div", "section", "h1", "h2", "h3", "li", "p", "br", "tr", "blockquote"}
LINK_HINT = re.compile(r"خبر|اطلاعیه|فراخوان|آگهی|تمدید|ثبت.?نام|آزمون|notice|announcement|news|article|release|update|\.pdf", re.I)
NEWS_PATH = re.compile(r"/(?:news|articles?|announcements?|notices?|showitem)(?:/|\.|$)", re.I)
RECORD_PATH = re.compile(r"/\d{3,}(?=[/?.-]|$)|[?&](?:id|newsid|articleid|itemid)=\d+", re.I)
LOGIN_PATH = re.compile(r"/(?:login|logon|sign-?in|sso|oidc)(?:[/\.]|$)", re.I)
LOGIN_TITLE = re.compile(r"^(?:ورود به (?:سامانه|حساب|پروفایل)|صفحه.? ورود|احراز هویت|sign in|log ?in|just a moment|access denied)", re.I)
FEED_TYPES = {"application/rss+xml", "application/atom+xml"}
STORY_MARKERS = {"articlebody", "article-body", "news-body", "news-text", "nvcontentdescription", "printarea", "story-body"}
WINDOWS_CURL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"


class CrawlError(ValueError):
    def __init__(self, message, retry_after=0):
        super().__init__(message)
        self.retry_after = retry_after


def clean(value):
    return SPACE.sub(" ", value or "").strip()


def clean_text(value):
    return "\n".join(line for part in value.splitlines() if (line := clean(part)))[:MAX_TEXT]


def public_url(value):
    try:
        if not isinstance(value, str) or len(value) > 2048 or re.search(r"[\x00-\x20\x7f\\]", value):
            raise ValueError
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            raise ValueError
        if parts.port not in {None, 443 if parts.scheme == "https" else 80}:
            raise ValueError
        host = parts.hostname.rstrip(".").encode("idna").decode("ascii")
        if "." not in host or not re.fullmatch(r"[a-z0-9.-]+", host) or ".." in host:
            raise ValueError
        if host.endswith((".localhost", ".local", ".internal", ".home.arpa")):
            raise ValueError
        if not re.search(r"[a-z]", host):
            address = ipaddress.ip_address(host)
            if not address.is_global or address.is_multicast:
                raise ValueError
        path = parts.path or "/"
        decoded = unquote(path)
        if re.search(r"[\x00-\x1f\x7f\\]", decoded) or decoded.startswith("//"):
            raise ValueError
        if set(decoded.split("/")) & {".", ".."}:
            raise ValueError
        path = quote(path, safe="/%:@!$&'()*+,;=-._~")
        query = quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")
        return urlunsplit((parts.scheme, host, path, query, ""))
    except (UnicodeError, ValueError):
        raise CrawlError("یک نشانی عمومی HTTP یا HTTPS معتبر وارد کنید.") from None


def public_addresses(host, port):
    try:
        results = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise CrawlError("نام دامنه پیدا نشد. نشانی یا اتصال اینترنت را بررسی کنید.") from None
    addresses = list(dict.fromkeys(item[4][0] for item in results))
    ips = [ipaddress.ip_address(address) for address in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast or getattr(ip, "is_site_local", False) for ip in ips):
        raise CrawlError("دسترسی به نشانی‌های خصوصی یا محلی مجاز نیست.")
    return addresses


def retry_seconds(value):
    try:
        seconds = int(value[:12]) if value.isascii() and value.isdigit() else (
            parsedate_to_datetime(value) - datetime.now(timezone.utc)
        ).total_seconds()
        return max(60, int(seconds))
    except (AttributeError, TypeError, ValueError, OverflowError):
        return 600


def windows_https(url, host, address, limit):
    if os.name != "nt" or not WINDOWS_CURL.is_file():
        return None
    # Schannel can build incomplete chains from the Windows certificate store.
    # Keep certificate checks and pin the same validated public IP used by Python.
    resolved = f"[{address}]" if ":" in address else address
    with tempfile.TemporaryDirectory(prefix="afagh-https-") as temp:
        headers_file = Path(temp) / "headers.txt"
        body_file = Path(temp) / "body.bin"
        try:
            result = subprocess.run(
                [str(WINDOWS_CURL), "--disable", "--silent", "--noproxy", "*", "--proto", "=https",
                 "--resolve", f"{host}:443:{resolved}", "--max-time", "10", "--max-filesize", str(limit),
                 "--user-agent", AGENT, "--header", "Accept-Encoding: identity", "--dump-header", str(headers_file),
                 "--output", str(body_file), "--write-out", "%{http_code}", "--url", url],
                capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if result.returncode == 63:
                raise CrawlError("حجم پاسخ منبع بیشتر از سقف مجاز است.")
            if result.returncode or not result.stdout.isdigit():
                return None
            blocks = headers_file.read_bytes().strip().split(b"\r\n\r\n")
            headers = BytesParser().parsebytes(blocks[-1].partition(b"\r\n")[2])
            with body_file.open("rb") as body:
                data = body.read(limit + 1)
            if len(data) > limit:
                raise CrawlError("حجم پاسخ منبع بیشتر از سقف مجاز است.")
            return int(result.stdout), headers, data
        except (OSError, subprocess.TimeoutExpired):
            return None


class Fetcher:
    def __init__(self, source):
        host = urlsplit(source["url"]).hostname
        alias = host[4:] if host.startswith("www.") else f"www.{host}"
        self.hosts = {host, alias}
        self.scope = source["scope"].rstrip("/")
        self.last_request = 0.0
        self.request_count = 0
        self.rules = {}

    def scoped(self, value, base):
        try:
            url = public_url(urljoin(base, value.strip().replace(" ", "%20")))
        except CrawlError:
            return None
        parts = urlsplit(url)
        path = posixpath.normpath(unquote(parts.path))
        if parts.hostname not in self.hosts or (self.scope and not (
            path == self.scope or path.startswith(self.scope + "/")
        )):
            return None
        if urlsplit(base).scheme == "https" and parts.scheme != "https":
            return None
        return url

    def request(self, url, limit, delay):
        if self.request_count >= 24:
            raise CrawlError("سقف درخواست‌های این بررسی تکمیل شد.")
        self.request_count += 1
        parts = urlsplit(url)
        secure = parts.scheme == "https"
        port = 443 if secure else 80
        addresses = public_addresses(parts.hostname, port)
        time.sleep(max(0, self.last_request + delay - time.monotonic()))
        self.last_request = time.monotonic()
        connection_type = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        target = parts.path + ("?" + parts.query if parts.query else "")
        certificate_error = timed_out = False
        for address in addresses[:2]:
            connection = connection_type(parts.hostname, port, timeout=9)
            # Keep the original host for TLS verification and connect to the vetted address.
            connection._create_connection = lambda _target, *args: socket.create_connection((address, port), *args)
            try:
                connection.request("GET", target, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
                response = connection.getresponse()
                headers = response.headers
                if response.status >= 300:
                    return response.status, headers, b""
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise CrawlError("حجم پاسخ منبع بیشتر از سقف مجاز است.")
                return response.status, headers, data
            except ssl.SSLCertVerificationError:
                certificate_error = True
                if result := windows_https(url, parts.hostname, address, limit):
                    return result
            except TimeoutError:
                timed_out = True
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()
        if certificate_error:
            raise CrawlError("گواهی HTTPS منبع معتبر شناخته نشد. نشانی عمومی دیگری از همان سازمان را بررسی کنید.")
        if timed_out:
            raise CrawlError("مهلت انتظار برای پاسخ سایت تمام شد. ممکن است منبع از این شبکه در دسترس نباشد.")
        raise CrawlError("دریافت از منبع انجام نشد. اینترنت یا پاسخ‌دهی سایت را بررسی کنید.")

    def robots(self, url):
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.rules:
            robots_url = origin + "/robots.txt"
            for _ in range(4):
                status, headers, data = self.request(robots_url, 512 * 1024, 1)
                if status not in {301, 302, 303, 307, 308}:
                    break
                robots_url = public_url(urljoin(robots_url, headers.get("Location", "")))
                target = urlsplit(robots_url)
                if target.hostname not in self.hosts or (parts.scheme == "https" and target.scheme != "https"):
                    raise CrawlError("مسیر robots.txt به نشانی خارج از دامنه هدایت شد.")
            rules = RobotFileParser()
            if status in {404, 410}:
                rules.allow_all = True
            elif status == 200:
                rules.parse(data.decode("utf-8-sig", "replace").splitlines())
            else:
                raise CrawlError(f"خواندن قوانین دسترسی robots.txt ممکن نبود (HTTP {status}).",
                                 retry_seconds(headers.get("Retry-After")) if status in {429, 503} else 0)
            self.rules[origin] = rules
        rules = self.rules[origin]
        if not rules.can_fetch(AGENT, url):
            raise CrawlError("قوانین robots.txt دسترسی به این مسیر را محدود کرده است.")
        rate = rules.request_rate(AGENT)
        delay = max(1, rules.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
        if delay > 15:
            raise CrawlError("فاصلهٔ مجاز درخواست‌های این منبع برای بررسی محلی زیاد است.")
        return delay

    def get(self, url):
        for _ in range(4):
            status, headers, data = self.request(url, MAX_PDF, self.robots(url))
            if 200 <= status < 300:
                return url, headers, data
            if status in {301, 302, 303, 307, 308}:
                target = self.scoped(headers.get("Location", ""), url)
                if not target or target == url:
                    raise CrawlError("تغییر مسیر خارج از محدودهٔ منبع است.")
                url = target
                continue
            if status in {429, 503}:
                raise CrawlError(f"منبع موقتاً در دسترس نیست (HTTP {status}).", retry_seconds(headers.get("Retry-After")))
            if status in {401, 403}:
                raise CrawlError(f"سایت دسترسی عمومی به این صفحه را محدود کرده است (HTTP {status}).")
            raise CrawlError(f"سایت پاسخ HTTP {status} برگرداند.")
        raise CrawlError("تعداد تغییر مسیرهای منبع بیشتر از سقف مجاز است.")


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.pieces = {key: [] for key in ("body", "main", "article", "story", "h1", "title")}
        self.story_scopes = []
        self.links = []
        self.meta = {}
        self.feeds = []
        self.password = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in BREAK_TAGS:
            self.handle_data("\n")
        if tag == "meta":
            name = attrs.get("property") or attrs.get("name") or attrs.get("itemprop")
            if name and attrs.get("content"):
                self.meta.setdefault(name.lower(), attrs["content"])
        if tag == "link" and (attrs.get("type") or "").lower() in FEED_TYPES and "alternate" in (attrs.get("rel") or "").lower().split():
            if attrs.get("href"):
                self.feeds.append(attrs["href"])
        if tag == "input" and (attrs.get("type") or "").lower() == "password":
            if not any(node[0] in SKIP_TAGS for node in self.stack):
                self.password = True
        if tag == "a" and not (attrs.get("href") or "").strip("# ") and attrs.get("data-href"):
            attrs["href"] = attrs["data-href"]
        if tag == "time" and attrs.get("datetime"):
            self.meta.setdefault("time", attrs["datetime"])
        if tag not in VOID_TAGS:
            markers = " ".join(attrs.get(key) or "" for key in ("id", "class", "itemprop")).lower().split()
            if STORY_MARKERS.intersection(markers):
                self.story_scopes.append(len(self.stack))
            self.stack.append((tag, attrs, [] if tag == "a" else None))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                _, attrs, label = self.stack[index]
                if tag == "a" and attrs.get("href") and not any(node[0] in SKIP_TAGS for node in self.stack[:index]):
                    self.links.append((attrs["href"], clean(" ".join(label))))
                if tag == "h1":
                    self.pieces["h1"].append(" ")
                del self.stack[index:]
                while self.story_scopes and self.story_scopes[-1] >= index:
                    self.story_scopes.pop()
                if tag in BREAK_TAGS:
                    self.handle_data("\n")
                break

    def handle_data(self, data):
        tags = {node[0] for node in self.stack}
        if SKIP_TAGS & tags:
            return
        if "title" in tags:
            self.pieces["title"].append(data)
            return
        if "head" in tags:
            return
        self.pieces["body"].append(data)
        if self.story_scopes:
            self.pieces["story"].append(data)
        for tag in tags & {"article", "main", "h1"}:
            self.pieces[tag].append(data)
        for tag, _, label in reversed(self.stack):
            if tag == "a":
                label.append(data)
                break


def decode_html(data, headers):
    match = re.search(rb"charset\s*=\s*[\"']?([a-z0-9_-]+)", data[:4096], re.I)
    candidates = [headers.get_content_charset(), match[1].decode() if match else None, "utf-8-sig", "windows-1256"]
    for encoding in filter(None, candidates):
        try:
            return data.decode(encoding)
        except (UnicodeError, LookupError):
            continue
    return data.decode("utf-8", "replace")


@dataclass
class Notice:
    url: str
    title: str
    text: str
    published: str = ""
    attachments: list = field(default_factory=list)
    evidence: list = field(default_factory=list)


def html_notice(url, parser, fetcher, fallback_title="", fallback_date=""):
    title = clean(parser.meta.get("og:title") or "".join(parser.pieces["h1"]) or fallback_title or "".join(parser.pieces["title"]))
    passages = [clean_text("".join(parser.pieces[key])) for key in ("story", "article", "main", "body")]
    text = next((passage for passage in passages if len(passage) >= 55), passages[-1])
    attachments = []
    for href, label in parser.links:
        link = fetcher.scoped(href, url)
        if link and urlsplit(link).path.lower().endswith(".pdf") and not any(f["url"] == link for f in attachments):
            attachments.append({"url": link, "name": (label or "فایل PDF")[:200]})
    date = parser.meta.get("article:published_time") or parser.meta.get("datepublished") or parser.meta.get("time") or fallback_date
    return Notice(url, (title or "اطلاعیه")[:300], text, clean(date)[:150], attachments[:12])


def pdf_notice(url, data, title="", date=""):
    try:
        try:
            from pypdf import PdfReader
        except ImportError:
            import pymupdf

            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                pages = [(index + 1, pdf[index].get_text()) for index in range(min(len(pdf), 40))]
                metadata_title = (pdf.metadata or {}).get("title")
        else:
            pdf = PdfReader(io.BytesIO(data))
            pages = [(index, page.extract_text()) for index, page in enumerate(pdf.pages[:40], 1)]
            metadata_title = (pdf.metadata or {}).get("/Title")
    except ImportError:
        raise CrawlError("برای خواندن PDF، بستهٔ pypdf را نصب کنید: python -m pip install pypdf") from None
    except Exception:
        raise CrawlError("متن این فایل PDF قابل استخراج نیست.") from None
    evidence = []
    remaining = MAX_TEXT
    for page, value in pages:
        value = clean_text(value or "")[:remaining]
        if value:
            evidence.append({"page": page, "text": value})
            remaining -= len(value)
        if remaining <= 0:
            break
    if not evidence:
        raise CrawlError("این PDF متن قابل استخراج ندارد و احتمالاً اسکن شده است.")
    text = "\n\n".join(item["text"] for item in evidence)[:MAX_TEXT]
    title = clean(title or metadata_title or text.splitlines()[0])[:300]
    return Notice(url, title, text, date, [{"name": "اصل فایل PDF", "url": url}], evidence)


def local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()


def xml_string(node, *tags):
    for child in node:
        if local_name(child.tag) in tags:
            value = " ".join(child.itertext()).strip()
            if value:
                return value
    return ""


def feed_entries(data):
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", data, re.I):
        raise CrawlError("قالب XML منبع پشتیبانی نمی‌شود.")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise CrawlError("ساختار خوراک RSS یا نقشهٔ سایت معتبر نیست.") from None
    kind = local_name(root.tag)
    if kind == "urlset":
        return [(xml_string(node, "loc"), "", "", "") for node in root if local_name(node.tag) == "url"]
    if kind not in {"rss", "feed", "rdf"}:
        raise CrawlError("این نشانی باید به خوراک RSS، Atom یا نقشهٔ مستقیم نشانی‌ها برسد.")
    entries = []
    for item in root.iter():
        if local_name(item.tag) not in {"item", "entry"}:
            continue
        link = next((node.get("href") or node.text for node in item if local_name(node.tag) == "link" and node.get("rel", "alternate") == "alternate" and (node.get("href") or node.text)), "")
        description = xml_string(item, "encoded", "content", "summary", "description")
        parser = PageParser()
        parser.feed(description)
        entries.append((link, xml_string(item, "title"), xml_string(item, "pubdate", "published", "updated", "date"), clean_text("".join(parser.pieces["body"]))))
    return entries


def parse_response(url, headers, data, fetcher, title="", date=""):
    content_type = headers.get_content_type()
    if data.startswith(b"%PDF-"):
        return pdf_notice(url, data, title, date), None
    if len(data) > 3 * 1024 * 1024:
        raise CrawlError("حجم صفحه بیشتر از سقف مجاز است.")
    if content_type not in {"text/html", "application/xhtml+xml", "text/plain"} and not data.lstrip().startswith(b"<"):
        raise CrawlError("نوع محتوای منبع پشتیبانی نمی‌شود.")
    parser = PageParser()
    parser.feed(decode_html(data, headers))
    item = html_notice(url, parser, fetcher, title, date)
    if (LOGIN_PATH.search(unquote(urlsplit(url).path)) or LOGIN_TITLE.search(item.title)
            or (parser.password and len(clean("".join(parser.pieces["article"]))) < 55 and not item.published)):
        raise CrawlError("این نشانی صفحهٔ ورود یا دسترسی محدود است. نشانی عمومی اطلاعیه‌های سازمان را وارد کنید.")
    return item, parser


def page_entries(parser, fetcher, base):
    ranked = {}
    for href, label in parser.links:
        url = fetcher.scoped(href, base)
        if not url or url == base:
            continue
        parts = urlsplit(url)
        path = unquote(parts.path)
        record = RECORD_PATH.search(path + "?" + parts.query)
        is_news = NEWS_PATH.search(path)
        if LOGIN_PATH.search(path) or LOGIN_TITLE.search(label):
            continue
        if path.lower().endswith(".pdf") or (is_news and record):
            score = 3
        elif len(label) >= 16 and LINK_HINT.search(path + " " + label):
            score = 2
        elif len(label) >= 24 and record:
            score = 1
        else:
            continue
        if url not in ranked or len(label) > len(ranked[url][1]):
            ranked[url] = (score, label)
    ordered = sorted(ranked.items(), key=lambda entry: -entry[1][0])
    return [(url, label, "", "") for url, (_, label) in ordered]


def collect(source, preview=False):
    fetcher = Fetcher(source)
    url, headers, data = fetcher.get(source["url"])
    method = source["method"]
    media_type = headers.get_content_type()
    is_xml = ("xml" in media_type and "xhtml" not in media_type) or bool(re.search(rb"<(rss|feed|urlset|rdf:RDF)\b", data[:1024], re.I))
    if method == "feed" or is_xml:
        candidates = feed_entries(data)
        root = None
    else:
        root, parser = parse_response(url, headers, data, fetcher)
        if parser is None or method == "page":
            if len(root.text) < 35:
                raise CrawlError("متن کافی از این صفحه استخراج نشد.")
            return [root], [], 0
        candidates = page_entries(parser, fetcher, url)
        if method == "auto":
            path = urlsplit(url).path
            direct_notice = NEWS_PATH.search(path) and RECORD_PATH.search(url)
            article_text = clean("".join(parser.pieces["story"] + parser.pieces["article"]))
            has_heading = bool(clean("".join(parser.pieces["h1"])))
            single_page = bool(path.strip("/")) and has_heading
            if len(root.text) >= 35 and (direct_notice or (not candidates and (root.published or len(article_text) >= 55 or single_page))):
                return [root], [], 0
            for href in parser.feeds[:1]:
                if feed_url := fetcher.scoped(href, url):
                    try:
                        feed_url, _, feed_data = fetcher.get(feed_url)
                        entries = feed_entries(feed_data)
                        candidates = [(urljoin(feed_url, href), title, date, excerpt) for href, title, date, excerpt in entries if href] + candidates
                    except CrawlError as error:
                        if error.retry_after:
                            raise
    notices, warnings, seen = [], [], {url}
    for href, title, date, description in candidates:
        candidate = fetcher.scoped(href, url) if href else None
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            target, reply_headers, body = fetcher.get(candidate)
            if target != candidate and target in seen:
                continue
            seen.add(target)
            item, _ = parse_response(target, reply_headers, body, fetcher, title, date)
            if len(item.text) < 35 and description:
                item.text = description
            if len(item.text) >= 35:
                notices.append(item)
        except CrawlError as error:
            if error.retry_after:
                return notices, [str(error)], error.retry_after
            if description and len(description) >= 35:
                notices.append(Notice(candidate, clean(title or "اطلاعیه")[:300], description, clean(date)[:150]))
            elif len(warnings) < 3:
                warnings.append(str(error))
        if len(seen) - 1 >= (3 if preview else MAX_PAGES) or (preview and notices):
            break
    if not notices:
        raise CrawlError(warnings[0] if warnings else "صفحه باز شد، اما اطلاعیهٔ قابل‌خواندن پیدا نشد. نشانی مستقیم بخش اخبار یا خوراک RSS را وارد کنید.")
    return notices, warnings, 0
