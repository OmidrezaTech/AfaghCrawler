"""Run AfaghCrawler locally with Python 3.10+ and SQLite."""

import argparse
import json
import mimetypes
import os
import re
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import gapgpt
import storage
from api_schema import OPENAPI
from crawler import CrawlError, collect
from storage import AppError

STATIC = storage.ROOT / "static"
SWAGGER_ASSETS = {"swagger-ui-bundle.js", "swagger-ui.css"}
CONTENT_POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
SOURCE_ROUTE = re.compile(r"/api/sources/(\d{1,12})(?:/(test|crawl|activate|pause|archive|restore))?")
NOTICE_ROUTE = re.compile(r"/api/announcements/(\d{1,12})(?:/(read|analysis|drafts))?")
DRAFT_ROUTE = re.compile(r"/api/drafts/(\d{1,12})")
SETTINGS_LOCK = threading.RLock()
SOURCE_LOCK = threading.Lock()
CRAWL_LOCK = threading.Lock()
AI_LOCK = threading.Lock()
RUNNING_SOURCES = set()
SESSION_KEY = ""
BASE_URL = gapgpt.BASE


def load_config():
    path = storage.ROOT / ".env"
    file_settings = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() in {"GAPGPT_API_KEY", "GAPGPT_BASE_URL", "AI_MODEL"}:
                file_settings[name.strip()] = value.strip().strip("\"'")
    return {name: os.environ.get(name, default) for name, default in file_settings.items()} | {
        name: os.environ[name] for name in ("GAPGPT_API_KEY", "GAPGPT_BASE_URL", "AI_MODEL") if name in os.environ
    }


def get_ai_settings():
    with SETTINGS_LOCK:
        return SESSION_KEY, BASE_URL, storage.setting("model", os.environ.get("AI_MODEL", gapgpt.DEFAULT_MODEL))


def public_settings():
    key, base, model = get_ai_settings()
    return {"has_key": bool(key), "model": model, "base": base, "automatic": storage.setting("automatic", "0") == "1"}


def ai_form(data):
    current_key, _, current_model = get_ai_settings()
    key = storage.field(data, "key", 512)
    if key and (not key.isascii() or any(char.isspace() or not char.isprintable() for char in key)):
        raise AppError("فقط مقدار کلید API را بدون فاصله وارد کنید.")
    model = storage.field(data, "model", 140) or current_model
    if not re.fullmatch(r"[a-zA-Z0-9._:/-]+", model):
        raise AppError("شناسهٔ مدل معتبر نیست.")
    return key or current_key, model


def save_ai(data):
    global SESSION_KEY
    with SETTINGS_LOCK:
        key, model = ai_form(data)
        automatic = data.get("automatic", False)
        clear = data.get("clear", False)
        if not isinstance(automatic, bool) or not isinstance(clear, bool):
            raise AppError("تنظیمات GapGPT معتبر نیست.")
        storage.save_settings({"model": model, "automatic": "1" if automatic and key and not clear else "0"})
        SESSION_KEY = "" if clear else key
    return public_settings()


def check_ai(data):
    key, model = ai_form(data)
    choices = gapgpt.models(key, BASE_URL)
    if data.get("generate") is True:
        gapgpt.completion(key, BASE_URL, model, "در یک واژه به فارسی پاسخ بده.", {"پیام": "سلام"})
    return {"models": choices, "model_found": model in choices, "generation_checked": data.get("generate") is True}


def source_action(source_id, action, scheduled=False):
    with SOURCE_LOCK:
        if source_id in RUNNING_SOURCES:
            raise AppError("این منبع در حال بررسی است.", 409)
        row = storage.source(source_id)
        if action in ("activate", "pause", "archive", "restore"):
            return storage.set_source_status(source_id, action)
        if row["status"] == "archived" or (scheduled and row["status"] != "active"):
            raise AppError("این منبع برای بررسی فعال نیست.", 409)
        if action == "crawl" and not row["tested"]:
            raise AppError("ابتدا اتصال منبع را تست کنید.")
        if row["retry_until"] > time.time():
            raise AppError("منبع درخواست کرده کمی بعد دوباره بررسی شود.", 429)
        if not CRAWL_LOCK.acquire(blocking=False):
            raise AppError("یک بررسی در حال اجراست. کمی بعد دوباره تلاش کنید.", 409)
        RUNNING_SOURCES.add(source_id)
    try:
        items, warnings, retry = collect(row, preview=action == "test")
        if not items:
            raise CrawlError(warnings[0] if warnings else "اطلاعیه‌ای پیدا نشد.", retry)
        warning = " ".join(warnings) or None
        if action == "test":
            example = {"title": items[0].title, "url": items[0].url, "excerpt": items[0].text[:240], "published": items[0].published, "robots": "مجاز"}
            storage.finish_test(source_id, storage.dump(example), warning, retry)
            return example
        return storage.record_scan(row, items, warning, retry)
    except CrawlError as error:
        if action == "test":
            storage.finish_test(source_id, None, str(error), error.retry_after)
        else:
            storage.record_scan(row, [], str(error), error.retry_after)
        raise AppError(str(error), 422) from None
    finally:
        with SOURCE_LOCK:
            RUNNING_SOURCES.remove(source_id)
            CRAWL_LOCK.release()


def requested_version(data):
    return storage.integer(data["version"], 1, 1000000, "شمارهٔ نسخه معتبر نیست.") if "version" in data else None


def run_analysis(notice_id, data, scheduled=False):
    if not AI_LOCK.acquire(blocking=False):
        raise AppError("یک درخواست هوش مصنوعی در حال اجراست. کمی بعد دوباره تلاش کنید.", 409)
    try:
        item = storage.notice(notice_id, requested_version(data))
        settings = get_ai_settings()
        if not settings[0]:
            raise AppError("ابتدا کلید API را در تنظیمات GapGPT وارد کنید.")
        if item["analysis"] and item["model"] == settings[2] and (data.get("force") is not True or scheduled):
            return item
        if scheduled and item["ai_state"] != "pending":
            return item
        try:
            analysis = gapgpt.analyze(settings, item)
        except AppError as error:
            storage.set_analysis(notice_id, item["version"], "failed", item["model"], error=str(error))
            raise
        state = "review" if analysis["needs_review"] else "analyzed"
        storage.set_analysis(notice_id, item["version"], state, settings[2], analysis)
        return storage.notice(notice_id, item["version"])
    finally:
        AI_LOCK.release()


def generate_draft(notice_id, data):
    format_name = data.get("format")
    if not isinstance(format_name, str) or format_name not in gapgpt.FORMATS:
        raise AppError("قالب محتوا را انتخاب کنید.")
    if not AI_LOCK.acquire(blocking=False):
        raise AppError("یک درخواست هوش مصنوعی در حال اجراست. کمی بعد دوباره تلاش کنید.", 409)
    try:
        item = storage.notice(notice_id, requested_version(data))
        if item["version"] != item["current_version"]:
            raise AppError("برای نسخهٔ جاری اطلاعیه پیش‌نویس بسازید.", 409)
        settings = get_ai_settings()
        body = gapgpt.draft(settings, item, format_name)
        return storage.create_draft(item, format_name, body, settings[2])
    finally:
        AI_LOCK.release()


def schedule(stopped, task, interval):
    while not stopped.wait(interval):
        try:
            task()
        except AppError:
            continue
        except Exception:
            traceback.print_exc()


def scheduled_crawl():
    source_id = storage.due_source()
    if source_id is not None:
        source_action(source_id, "crawl", scheduled=True)


def scheduled_analysis():
    if get_ai_settings()[0] and storage.setting("automatic", "0") == "1":
        item = storage.due_analysis()
        if item:
            run_analysis(item["id"], {"version": item["current_version"]}, scheduled=True)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def log_message(self, _format, *_args):
        pass

    def send(self, body, status=200, mime="application/json; charset=utf-8", *, swagger_page=False):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        images = "img-src 'self' data:" if swagger_page else "img-src 'self'"
        style_attrs = "; style-src-attr 'unsafe-inline'" if swagger_page else ""
        self.send_header("Content-Security-Policy", f"{CONTENT_POLICY}; {images}{style_attrs}")
        self.end_headers()
        self.wfile.write(body)

    def respond(self, value, status=200):
        self.send(storage.dump(value).encode(), status)

    def body(self):
        if self.headers.get_content_type() != "application/json":
            raise AppError("قالب درخواست باید JSON باشد.", 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 100_000:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (ValueError, UnicodeError):
            raise AppError("دادهٔ درخواست معتبر نیست.") from None

    def file(self, name, *, swagger_page=False):
        file = STATIC / name
        if not file.is_file():
            raise AppError("صفحه پیدا نشد.", 404)
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if mime.startswith("text/") or name.endswith(".js"):
            mime += "; charset=utf-8"
        self.send(file.read_bytes(), mime=mime, swagger_page=swagger_page)

    def route(self, method, path, query):
        if method == "GET" and path in ("/", "/announcements", "/sources"):
            self.file("index.html")
            return
        if method == "GET" and path in ("/docs", "/docs/"):
            self.file("docs.html", swagger_page=True)
            return
        if method == "GET" and path == "/openapi.json":
            return self.respond(OPENAPI)
        if method == "GET" and path.startswith("/static/swagger/"):
            asset = path.removeprefix("/static/swagger/")
            if asset in SWAGGER_ASSETS:
                self.file(f"swagger/{asset}")
                return
        if method == "GET" and re.fullmatch(r"/static/[a-zA-Z0-9_.-]+", path):
            self.file(path.rsplit("/", 1)[-1])
            return
        if path == "/api/settings":
            if method == "GET":
                return self.respond(public_settings())
            if method == "POST":
                return self.respond(save_ai(self.body()))
        if path == "/api/settings/test" and method == "POST":
            return self.respond(check_ai(self.body()))
        if path == "/api/sources":
            if method == "GET":
                with SOURCE_LOCK:
                    result = [{**row, "running": row["id"] in RUNNING_SOURCES} for row in storage.sources()]
                return self.respond(result)
            if method == "POST":
                return self.respond(storage.save_source(self.body()), 201)
        if path == "/api/announcements" and method == "GET":
            return self.respond(storage.list_notices(query))
        if match := SOURCE_ROUTE.fullmatch(path):
            source_id, action = int(match[1]), match[2]
            if method == "PATCH" and action is None:
                data = self.body()
                with SOURCE_LOCK:
                    if source_id in RUNNING_SOURCES:
                        raise AppError("منبع در حال بررسی است. کمی بعد دوباره تلاش کنید.", 409)
                    return self.respond(storage.save_source(data, source_id))
            if method == "POST" and action:
                self.body()
                return self.respond(source_action(source_id, action))
        if match := NOTICE_ROUTE.fullmatch(path):
            notice_id, action = int(match[1]), match[2]
            if method == "GET" and action is None:
                return self.respond(storage.notice(notice_id, requested_version(query)))
            if method == "PATCH" and action == "read":
                storage.mark_read(notice_id, self.body().get("read"))
                return self.respond({"ok": True})
            if method == "POST" and action == "analysis":
                return self.respond(run_analysis(notice_id, self.body()))
            if method == "POST" and action == "drafts":
                return self.respond(generate_draft(notice_id, self.body()), 201)
        if method == "PATCH" and (match := DRAFT_ROUTE.fullmatch(path)):
            return self.respond(storage.save_draft(int(match[1]), self.body()))
        raise AppError("صفحه یا عملیات پیدا نشد.", 404)

    def dispatch(self, method):
        try:
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if self.headers.get("Host") not in hosts:
                raise AppError("این برنامه از نشانی محلی اجرا می‌شود.", 403)
            origin = self.headers.get("Origin")
            if origin and origin not in {f"http://{host}" for host in hosts}:
                raise AppError("درخواست از مبدأ دیگری ارسال شده است.", 403)
            parts = urlsplit(self.path)
            query = {key: values[-1] for key, values in parse_qs(parts.query, max_num_fields=24).items()}
            self.route(method, parts.path, query)
        except AppError as error:
            self.respond({"error": str(error)}, error.status)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except ValueError:
            self.respond({"error": "نشانی درخواست معتبر نیست."}, 400)
        except Exception:
            traceback.print_exc()
            self.respond({"error": "خطای داخلی برنامه رخ داد. دوباره تلاش کنید."}, 500)

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_PATCH(self):
        self.dispatch("PATCH")


def main():
    global SESSION_KEY, BASE_URL
    parser = argparse.ArgumentParser(description="AfaghCrawler local dashboard")
    parser.add_argument("--port", type=int, default=8060)
    parser.add_argument("--open", action="store_true", help="Open Afagh in the default browser")
    args = parser.parse_args()
    storage.initialize()
    config = load_config()
    SESSION_KEY = config.get("GAPGPT_API_KEY", "")
    BASE_URL = config.get("GAPGPT_BASE_URL", gapgpt.BASE).rstrip("/")
    if BASE_URL not in {gapgpt.BASE, gapgpt.BACKUP_BASE}:
        parser.error("GAPGPT_BASE_URL must use an official GapGPT endpoint")
    if config.get("AI_MODEL"):
        os.environ["AI_MODEL"] = config["AI_MODEL"]
    stopped = threading.Event()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"AfaghCrawler: {url}   (Ctrl+C to stop)", flush=True)
        for task, interval in ((scheduled_crawl, 8), (scheduled_analysis, 45)):
            threading.Thread(target=schedule, args=(stopped, task, interval), daemon=True).start()
        if args.open:
            threading.Timer(0.25, webbrowser.open, args=(url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stopped.set()


if __name__ == "__main__":
    main()
