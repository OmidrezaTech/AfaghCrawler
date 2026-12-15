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
from concurrent.futures import CancelledError, ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import editorial
import gapgpt
import storage
from ai_jobs import AIQueue, AI_WORKERS
from api_schema import OPENAPI
from crawler import CrawlError, collect, source_host
from storage import AppError

STATIC = storage.ROOT / "static"
SWAGGER_ASSETS = {"swagger-ui-bundle.js", "swagger-ui.css"}
CONTENT_POLICY = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
SOURCE_ROUTE = re.compile(r"/api/sources/(\d{1,12})(?:/(test|crawl|activate|pause|archive|restore))?")
NOTICE_ROUTE = re.compile(r"/api/announcements/(\d{1,12})(?:/(read|analysis|drafts|review))?")
DRAFT_ROUTE = re.compile(r"/api/drafts/(\d{1,12})(?:/(production))?")
SETTINGS_LOCK = threading.RLock()
SOURCE_LOCK = threading.Lock()
AI_JOB_ROUTE = re.compile(r"/api/ai/jobs/([a-f0-9]{32})")
AI_JOBS = AIQueue()
MAX_SOURCE_JOBS = 4
MAX_AUTOMATIC_SOURCE_JOBS = 3
MAX_QUEUED_SOURCE_JOBS = 32
RUNNING_SOURCES = {}
QUEUED_SOURCES = {}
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
    return {
        "has_key": bool(key), "model": model, "base": base, "reasoning_effort": gapgpt.REASONING_EFFORT,
        "automatic": storage.setting("automatic", "0") == "1",
        "automatic_drafts": storage.setting("automatic_drafts", "0") == "1",
        "automatic_sources": storage.setting("automatic_sources", "1") == "1",
        "source_updates": storage.source_updates_enabled(),
        "ai_concurrency": AI_WORKERS,
        "checks_per_day": int(storage.setting("checks_per_day", storage.DEFAULT_CHECKS_PER_DAY)),
        "editorial": True,
    }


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
        automatic = data.get("automatic", storage.setting("automatic", "0") == "1")
        automatic_drafts = data.get("automatic_drafts", storage.setting("automatic_drafts", "0") == "1")
        clear = data.get("clear", False)
        if not all(isinstance(value, bool) for value in (automatic, automatic_drafts, clear)):
            raise AppError("تنظیمات GapGPT معتبر نیست.")
        preferences = {"model": model, "automatic": "1" if automatic and not clear else "0",
                       "automatic_drafts": "1" if automatic_drafts and not clear else "0"}
        for field in ("automatic_sources", "source_updates"):
            if field in data:
                if not isinstance(data[field], bool):
                    raise AppError("تنظیم بررسی منابع معتبر نیست.")
                preferences[field] = "1" if data[field] else "0"
        if "checks_per_day" in data:
            preferences["checks_per_day"] = str(storage.integer(
                data["checks_per_day"], 1, storage.MAX_CHECKS_PER_DAY, "تعداد بررسی روزانه باید بین ۱ و ۲۴ باشد.",
            ))
        if "source_updates" in preferences:
            with SOURCE_LOCK:
                storage.save_settings(preferences)
                if preferences["source_updates"] == "0":
                    QUEUED_SOURCES.clear()
        else:
            storage.save_settings(preferences)
        SESSION_KEY = "" if clear else key
    return public_settings()


def check_ai(data):
    key, model = ai_form(data)
    if data.get("generate") is True:
        output = gapgpt.responses(key, BASE_URL, model, "Write a short bedtime story")
        return {"models": [], "model_found": True, "generation_checked": True, "output_text": output[:4000]}
    choices = gapgpt.models(key, BASE_URL)
    return {"models": choices, "model_found": model in choices, "generation_checked": False}


def reserve_source(row, limit):
    source_id, host = row["id"], source_host(row["url"])
    if len(RUNNING_SOURCES) >= limit or source_id in RUNNING_SOURCES or host in RUNNING_SOURCES.values():
        return False
    RUNNING_SOURCES[source_id] = host
    return True


def source_action(source_id, action):
    with SOURCE_LOCK:
        if action in ("test", "crawl", "activate", "pause") and not storage.source_updates_enabled():
            raise AppError("به‌روزرسانی منابع خاموش است.", 409)
        if source_id in RUNNING_SOURCES:
            raise AppError("این منبع در حال بررسی است.", 409)
        row = storage.source(source_id)
        if action in ("activate", "pause", "archive", "restore"):
            result = storage.set_source_status(source_id, action)
            QUEUED_SOURCES.pop(source_id, None)
            return result
        if row["status"] == "archived":
            raise AppError("این منبع برای بررسی فعال نیست.", 409)
        if action == "crawl" and not row["tested"]:
            raise AppError("ابتدا اتصال منبع را تست کنید.")
        if source_id in QUEUED_SOURCES:
            return {"queued": True}
        if row["cooldown_until"] > storage.now() or not reserve_source(row, MAX_SOURCE_JOBS):
            if len(QUEUED_SOURCES) >= MAX_QUEUED_SOURCE_JOBS:
                raise AppError("صف بررسی منابع پر است. کمی بعد دوباره تلاش کنید.", 429)
            QUEUED_SOURCES[source_id] = action
            return {"queued": True}
    return collect_source(row, action)


def collect_source(row, action):
    source_id = row["id"]
    connecting = action == "connect"
    try:
        items, warnings, retry = collect(row, preview=action == "test", strict=connecting)
        if not items:
            raise CrawlError(warnings[0] if warnings else "اطلاعیه‌ای پیدا نشد.", retry)
        warning = " ".join(dict.fromkeys(warnings)) or None
        preview = None
        if action == "test" or connecting:
            example = {"title": items[0].title, "url": items[0].url, "excerpt": items[0].text[:240], "published": items[0].published, "robots": "مجاز"}
            preview = storage.dump(example)
        if action == "test":
            storage.finish_test(source_id, preview, warning, retry)
            return example
        return storage.record_scan(row, items, warning, retry, connection_preview=preview)
    except CrawlError as error:
        if action == "test":
            storage.finish_test(source_id, None, str(error), error.retry_after, transient=error.transient)
        else:
            storage.record_scan(row, [], str(error), error.retry_after, transient=error.transient)
        raise AppError(str(error), 422) from None
    finally:
        with SOURCE_LOCK:
            RUNNING_SOURCES.pop(source_id, None)


def requested_version(data):
    return storage.integer(data["version"], 1, 1000000, "شمارهٔ نسخه معتبر نیست.") if "version" in data else None


def run_analysis(notice_id, data, scheduled=False):
    item = storage.notice(notice_id, requested_version(data))
    settings = get_ai_settings()
    if not settings[0]:
        raise AppError("ابتدا کلید API را در تنظیمات GapGPT وارد کنید.")
    if item["analysis"] and item["model"] == settings[2] and (data.get("force") is not True or scheduled):
        return editorial.notice_view(item)
    if scheduled and (item["ai_state"] != "pending" or item["version"] != item["current_version"]):
        return editorial.notice_view(item)
    try:
        analysis = gapgpt.analyze(settings, item)
    except AppError as error:
        storage.set_analysis(notice_id, item["version"], "failed", item["model"], error=str(error))
        raise
    state = "review" if analysis["needs_review"] else "analyzed"
    storage.set_analysis(notice_id, item["version"], state, settings[2], analysis)
    return editorial.notice_view(storage.notice(notice_id, item["version"]))


def generate_draft(notice_id, data, automatic=False):
    format_name = draft_format(data)
    item = storage.notice(notice_id, requested_version(data))
    if item["version"] != item["current_version"]:
        raise AppError("برای نسخهٔ جاری اطلاعیه پیش‌نویس بسازید.", 409)
    if automatic and (item["drafts"] or item["editorial"]["validity"] == "hold"):
        return None
    settings = get_ai_settings()
    body = gapgpt.draft(settings, item, format_name)
    return storage.create_draft(item, format_name, body, settings[2])


def draft_format(data):
    format_name = data.get("format")
    if not isinstance(format_name, str) or format_name not in gapgpt.FORMATS:
        raise AppError("قالب محتوا را انتخاب کنید.")
    return format_name


def queue_ai(notice_id, action, data, automatic=False):
    item = storage.notice(notice_id, requested_version(data))
    if not get_ai_settings()[0]:
        raise AppError("ابتدا کلید API را در تنظیمات GapGPT وارد کنید.")
    version = item["version"]
    payload = {**data, "version": version}
    if action == "analysis":
        return AI_JOBS.submit((notice_id, version, action, None), lambda: run_analysis(notice_id, payload, automatic))
    format_name = draft_format(data)
    if version != item["current_version"]:
        raise AppError("برای نسخهٔ جاری اطلاعیه پیش‌نویس بسازید.", 409)
    return AI_JOBS.submit((notice_id, version, action, format_name), lambda: generate_draft(notice_id, payload, automatic))


def schedule(stopped, task, interval):
    while not stopped.wait(interval):
        try:
            task()
        except AppError:
            continue
        except Exception:
            traceback.print_exc()


def run_source_job(row, action):
    try:
        collect_source(row, action)
    except AppError:
        pass
    except Exception:
        traceback.print_exc()


def scheduled_crawl(pool):
    with SOURCE_LOCK:
        if not storage.source_updates_enabled():
            return
        for source_id, action in list(QUEUED_SOURCES.items()):
            if len(RUNNING_SOURCES) >= MAX_SOURCE_JOBS:
                break
            row = storage.source(source_id)
            if row["status"] == "archived" or (action == "crawl" and not row["tested"]):
                QUEUED_SOURCES.pop(source_id)
            elif row["cooldown_until"] <= storage.now() and reserve_source(row, MAX_SOURCE_JOBS):
                QUEUED_SOURCES.pop(source_id)
                pool.submit(run_source_job, row, action)
        if len(RUNNING_SOURCES) >= MAX_AUTOMATIC_SOURCE_JOBS:
            return
        for row in storage.due_sources():
            if len(RUNNING_SOURCES) >= MAX_AUTOMATIC_SOURCE_JOBS:
                break
            if row["id"] not in QUEUED_SOURCES and reserve_source(row, MAX_AUTOMATIC_SOURCE_JOBS):
                pool.submit(run_source_job, row, "connect" if row["status"] == "pending" else "crawl")


def scheduled_analysis():
    if get_ai_settings()[0] and storage.setting("automatic", "0") == "1":
        item = storage.due_analysis()
        if item:
            id, version = item["id"], item["current_version"]
            try:
                analysis, _ = queue_ai(id, "analysis", {"version": version}, automatic=True)
                updated = analysis.future.result()
                if updated["analysis"] and updated["current_version"] == version and storage.setting("automatic_drafts", "0") == "1":
                    format_name = {"P0": "story", "P3": "reels"}.get(updated["editorial"]["priority"], "instagram")
                    draft, _ = queue_ai(id, "drafts", {"version": version, "format": format_name}, automatic=True)
                    draft.future.result()
            except CancelledError:
                pass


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
        if method == "GET" and (path in ("/", "/announcements", "/sources", "/settings", "/production")
                                or re.fullmatch(r"/announcements/\d{1,12}", path)):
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
                    result = [{**row, "running": row["id"] in RUNNING_SOURCES, "queued": row["id"] in QUEUED_SOURCES}
                              for row in storage.sources()]
                return self.respond(result)
            if method == "POST":
                return self.respond(storage.save_source(self.body()), 201)
        if path == "/api/announcements" and method == "GET":
            return self.respond(storage.list_notices(query))
        if path == "/api/editorial" and method == "GET":
            return self.respond(editorial.report())
        if method == "GET" and path == "/api/ai/jobs":
            notice_id = storage.integer(query.get("notice_id"), 1, 999999999999, "شناسهٔ اطلاعیه معتبر نیست.")
            version = requested_version(query)
            if version is None:
                raise AppError("نسخهٔ اطلاعیه را مشخص کنید.")
            return self.respond(AI_JOBS.for_notice(notice_id, version))
        if method == "GET" and (match := AI_JOB_ROUTE.fullmatch(path)):
            return self.respond(AI_JOBS.status(match[1], with_result=True))
        if match := SOURCE_ROUTE.fullmatch(path):
            source_id, action = int(match[1]), match[2]
            if method == "PATCH" and action is None:
                data = self.body()
                with SOURCE_LOCK:
                    if source_id in RUNNING_SOURCES:
                        raise AppError("منبع در حال بررسی است. کمی بعد دوباره تلاش کنید.", 409)
                    result = storage.save_source(data, source_id)
                    QUEUED_SOURCES.pop(source_id, None)
                    return self.respond(result)
            if method == "POST" and action:
                self.body()
                result = source_action(source_id, action)
                return self.respond(result, 202 if result.get("queued") else 200)
        if match := NOTICE_ROUTE.fullmatch(path):
            notice_id, action = int(match[1]), match[2]
            if method == "GET" and action is None:
                version = requested_version(query)
                # Read job states before storage so a completed job always has its saved result in the response.
                jobs = AI_JOBS.for_notice(notice_id, version)
                item = editorial.notice_view(storage.notice(notice_id, version))
                return self.respond({**item, "ai_jobs": [job for job in jobs if job["version"] == item["version"]]})
            if method == "PATCH" and action == "review":
                data = self.body()
                version = requested_version(data)
                if version is None:
                    raise AppError("نسخهٔ اطلاعیه را مشخص کنید.")
                return self.respond(editorial.save_review(notice_id, version, data))
            if method == "PATCH" and action == "read":
                storage.mark_read(notice_id, self.body().get("read"))
                return self.respond({"ok": True})
            if method == "POST" and action in ("analysis", "drafts"):
                data = self.body()
                job, available = queue_ai(notice_id, action, data)
                if data.get("async") is True or not available:
                    return self.respond({"job": AI_JOBS.status(job.id)}, 202)
                return self.respond(job.future.result(), 201 if action == "drafts" else 200)
        if method == "PATCH" and (match := DRAFT_ROUTE.fullmatch(path)):
            draft_id = int(match[1])
            if match[2] == "production":
                return self.respond(editorial.update_production(draft_id, self.body()))
            return self.respond(editorial.draft_view(storage.save_draft(draft_id, self.body())))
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
    if BASE_URL not in gapgpt.ALLOWED_BASES:
        parser.error("GAPGPT_BASE_URL must use an official GapGPT endpoint")
    if config.get("AI_MODEL"):
        os.environ["AI_MODEL"] = config["AI_MODEL"]
    stopped = threading.Event()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server, ThreadPoolExecutor(max_workers=MAX_SOURCE_JOBS) as pool:
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"AfaghCrawler: {url}   (Ctrl+C to stop)", flush=True)
        crawler_thread = threading.Thread(target=schedule, args=(stopped, lambda: scheduled_crawl(pool), 3), daemon=True)
        crawler_thread.start()
        analysis_thread = threading.Thread(target=schedule, args=(stopped, scheduled_analysis, 45), daemon=True)
        analysis_thread.start()
        if args.open:
            threading.Timer(0.25, webbrowser.open, args=(url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stopped.set()
            crawler_thread.join()
            AI_JOBS.close()
            analysis_thread.join()


if __name__ == "__main__":
    main()
