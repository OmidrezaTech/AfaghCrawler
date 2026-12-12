"""SQLite storage for sources, immutable notice versions and editable drafts."""

import hashlib
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from crawler import CrawlError, public_url

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "afagh.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
    scope TEXT NOT NULL, method TEXT NOT NULL, category TEXT NOT NULL DEFAULT '',
    interval INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', tested INTEGER NOT NULL DEFAULT 0,
    next_run INTEGER NOT NULL DEFAULT 0, retry_until INTEGER NOT NULL DEFAULT 0,
    last_check INTEGER, last_success INTEGER, error TEXT,
    preview TEXT, updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
    url TEXT NOT NULL, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 0, is_read INTEGER NOT NULL DEFAULT 0,
    UNIQUE(source_id, url)
);
CREATE TABLE IF NOT EXISTS versions (
    announcement_id INTEGER NOT NULL REFERENCES announcements(id), version INTEGER NOT NULL,
    fingerprint TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL, published TEXT NOT NULL,
    attachments TEXT NOT NULL, evidence TEXT NOT NULL, captured INTEGER NOT NULL,
    analysis TEXT, ai_state TEXT NOT NULL DEFAULT 'pending', ai_error TEXT, model TEXT,
    PRIMARY KEY (announcement_id, version)
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY, announcement_id INTEGER NOT NULL, version INTEGER NOT NULL,
    format TEXT NOT NULL, body TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL,
    updated INTEGER NOT NULL, FOREIGN KEY (announcement_id, version) REFERENCES versions(announcement_id, version)
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS sources_due ON sources(status, next_run);
CREATE INDEX IF NOT EXISTS drafts_notice ON drafts(announcement_id, version, updated);
"""


class AppError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def now():
    return int(time.time())


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def normalize(text):
    return re.sub(r"\s+", " ", text.translate(str.maketrans("يك۱۲۳۴۵۶۷۸۹۰١٢٣٤٥٦٧٨٩٠\u200c", "یک12345678901234567890 "))).strip().lower()


@contextmanager
def connect(write=False):
    db = sqlite3.connect(DB, timeout=8)
    db.execute("PRAGMA foreign_keys = ON")
    db.row_factory = sqlite3.Row
    db.create_function("normalize", 1, normalize)
    try:
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)


try:
    TEHRAN = ZoneInfo("Asia/Tehran")
except ZoneInfoNotFoundError:
    TEHRAN = timezone(timedelta(hours=3, minutes=30))


def setting(key, default):
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def save_settings(values):
    with connect(write=True) as db:
        db.executemany("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", values.items())


def source_values(data):
    name = field(data, "name", 100, required=True)
    try:
        url = public_url(field(data, "url", 2048, required=True))
    except CrawlError as error:
        raise AppError(str(error)) from None
    method = data.get("method", "auto")
    if method not in ("auto", "page", "list", "feed"):
        raise AppError("نوع منبع را از فهرست انتخاب کنید.")
    interval = integer(data.get("interval", 60), 10, 10080, "فاصلهٔ بررسی باید بین ۱۰ و ۱۰٬۰۸۰ دقیقه باشد.")
    category = field(data, "category", 45)
    scope = field(data, "scope", 250) or "/"
    if not scope.startswith("/") or "//" in scope or set(scope.split("/")) & {".", ".."} or re.search(r"[?#%\\\s]", scope):
        raise AppError("محدوده را به‌صورت پیشوند مسیر، مثل ‎/news‎، وارد کنید.")
    path = unquote(urlsplit(url).path)
    scope = scope.rstrip("/") or "/"
    if scope != "/" and path != scope and not path.startswith(scope + "/"):
        raise AppError("نشانی شروع باید در محدودهٔ مسیر منبع باشد.")
    return name, url, scope, method, category, interval


def field(data, key, size, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > size or (required and not value.strip()):
        raise AppError("فیلدهای فرم را کامل و با طول معتبر وارد کنید.")
    return value.strip()


def integer(value, minimum, maximum, message):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise AppError(message)
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise AppError(message) from None
    if not minimum <= value <= maximum:
        raise AppError(message)
    return value


def source(source_id):
    with connect() as db:
        row = db.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    if row is None:
        raise AppError("منبع پیدا نشد.", 404)
    return dict(row)


def sources():
    with connect() as db:
        rows = db.execute("""
            SELECT s.*, (SELECT count(*) FROM announcements a WHERE a.source_id = s.id) AS notice_count
            FROM sources s ORDER BY (s.status = 'archived'), s.id DESC
        """).fetchall()
    return [dict(row) for row in rows]


def save_source(data, source_id=None):
    values = source_values(data)
    try:
        with connect(write=True) as db:
            if source_id is None:
                row = db.execute("INSERT INTO sources(name,url,scope,method,category,interval,updated) VALUES (?,?,?,?,?,?,?)", (*values, now()))
                source_id = row.lastrowid
            else:
                previous = db.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
                if previous is None or previous["status"] == "archived":
                    raise AppError("منبع قابل ویرایش پیدا نشد.", 404)
                changed = values[1:4] != tuple(previous[key] for key in ("url", "scope", "method"))
                db.execute("""
                    UPDATE sources SET name=?, url=?, scope=?, method=?, category=?, interval=?, updated=?,
                    status=?, tested=?, preview=?, error=?, next_run=?, retry_until=? WHERE id=?
                """, (*values, now(), "pending" if changed else previous["status"],
                      0 if changed else previous["tested"], None if changed else previous["preview"],
                      None if changed else previous["error"], 0 if changed else now() + values[5] * 60,
                      0 if changed else previous["retry_until"], source_id))
    except sqlite3.IntegrityError:
        raise AppError("این نشانی قبلاً به‌عنوان منبع ثبت شده است.", 409) from None
    return source(source_id)


def set_source_status(source_id, action):
    row = source(source_id)
    status = {"activate": "active", "pause": "paused", "archive": "archived", "restore": "pending"}[action]
    if row["status"] == "archived" and action != "restore":
        raise AppError("ابتدا منبع را از بایگانی برگردانید.")
    if action == "activate" and not row["tested"]:
        raise AppError("قبل از فعال‌سازی، تست منبع را اجرا کنید.")
    if action == "restore" and row["status"] != "archived":
        raise AppError("منبع در بایگانی نیست.")
    with connect(write=True) as db:
        db.execute("UPDATE sources SET status=?, next_run=?, tested=?, error=NULL, updated=? WHERE id=?",
                   (status, now(), 0 if action == "restore" else row["tested"], now(), source_id))
    return source(source_id)


def finish_test(source_id, preview, error=None, retry=0):
    timestamp = now()
    with connect(write=True) as db:
        db.execute("""
            UPDATE sources SET tested=CASE WHEN ? IS NOT NULL THEN 1 ELSE tested END,
            preview=COALESCE(?,preview), error=?, last_check=?, retry_until=? WHERE id=?
        """, (preview, preview, error, timestamp, timestamp + retry if retry else 0, source_id))


def due_source():
    with connect() as db:
        timestamp = now()
        row = db.execute("SELECT id FROM sources WHERE status='active' AND next_run <= ? AND retry_until <= ? ORDER BY next_run, id LIMIT 1", (timestamp, timestamp)).fetchone()
    return row["id"] if row else None


def record_scan(source_row, items, error=None, retry=0):
    timestamp = now()
    source_id = source_row["id"]
    added = changed = 0
    with connect(write=True) as db:
        for item in items:
            attachments = dump(item.attachments)
            fingerprint = hashlib.sha256(dump([item.title, item.text, item.published, attachments]).encode()).hexdigest()
            previous = db.execute("""
                SELECT a.id, a.current_version, v.fingerprint FROM announcements a
                JOIN versions v ON v.announcement_id=a.id AND v.version=a.current_version
                WHERE a.source_id=? AND a.url=?
            """, (source_id, item.url)).fetchone()
            if previous is None:
                result = db.execute("INSERT INTO announcements(source_id,url,first_seen,last_seen) VALUES (?,?,?,?)",
                                    (source_id, item.url, timestamp, timestamp))
                notice_id, version = result.lastrowid, 1
                added += 1
            else:
                notice_id = previous["id"]
                if previous["fingerprint"] == fingerprint:
                    db.execute("UPDATE announcements SET last_seen=? WHERE id=?", (timestamp, notice_id))
                    continue
                version = previous["current_version"] + 1
                changed += 1
            db.execute("""
                INSERT INTO versions(announcement_id,version,fingerprint,title,text,published,attachments,evidence,captured)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (notice_id, version, fingerprint, item.title, item.text, item.published, attachments, dump(item.evidence), timestamp))
            db.execute("UPDATE announcements SET current_version=?, last_seen=?, is_read=0 WHERE id=?", (version, timestamp, notice_id))
            db.execute("UPDATE drafts SET status='stale' WHERE announcement_id=? AND version<?", (notice_id, version))
        db.execute("""
            UPDATE sources SET last_check=?, last_success=CASE WHEN ? THEN ? ELSE last_success END,
            next_run=?, retry_until=?, error=? WHERE id=?
        """, (timestamp, bool(items), timestamp, timestamp + max(retry, source_row["interval"] * 60),
              timestamp + retry if retry else 0, error, source_id))
    return {"added": added, "changed": changed, "found": len(items), "warning": error if items else None}


LIST_JOIN = """
    FROM announcements a JOIN sources s ON s.id=a.source_id
    JOIN versions v ON v.announcement_id=a.id AND v.version=a.current_version
"""


def list_notices(query):
    clauses, values = [], []
    term = normalize(query.get("q", "")[:160])
    if term:
        clauses.append("instr(normalize(v.title || ' ' || v.text), ?) > 0")
        values.append(term)
    filters = {"source": "a.source_id", "category": "s.category", "ai": "v.ai_state"}
    for key, column in filters.items():
        if query.get(key):
            clauses.append(f"{column} = ?")
            values.append(query[key][:100])
    state = query.get("status")
    if state in {"new", "read", "revised"}:
        clauses.append({"new": "a.is_read=0", "read": "a.is_read=1", "revised": "a.current_version>1"}[state])
    for key, comparison in (("from", ">="), ("to", "<")):
        if query.get(key):
            try:
                date = datetime.strptime(query[key], "%Y-%m-%d").replace(tzinfo=TEHRAN)
                if key == "to":
                    date += timedelta(days=1)
                values.append(int(date.timestamp()))
                clauses.append(f"v.captured {comparison} ?")
            except ValueError:
                raise AppError("بازهٔ تاریخ معتبر نیست.") from None
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    page = integer(query.get("page", 1), 1, 100000, "شمارهٔ صفحه معتبر نیست.")
    order = "ASC" if query.get("sort") == "old" else "DESC"
    with connect() as db:
        total = db.execute("SELECT count(*) " + LIST_JOIN + where, values).fetchone()[0]
        rows = db.execute(f"""
            SELECT a.id, a.url, a.source_id, s.name AS source, s.category, a.is_read, a.current_version,
            v.title, substr(v.text,1,230) AS excerpt, v.published, v.captured, v.ai_state, v.analysis
            {LIST_JOIN} {where} ORDER BY v.captured {order}, a.id {order} LIMIT 12 OFFSET ?
        """, (*values, (page - 1) * 12)).fetchall()
        stats = db.execute("""
            SELECT count(*) AS total, count(*) FILTER (WHERE a.is_read=0) AS unread,
            count(*) FILTER (WHERE a.current_version>1) AS revised,
            count(*) FILTER (WHERE v.ai_state IN ('review','failed')) AS review
        """ + LIST_JOIN).fetchone()
        active = db.execute("SELECT count(*) FROM sources WHERE status='active'").fetchone()[0]
    result = []
    for row in rows:
        item = dict(row)
        analysis = json.loads(item.pop("analysis") or "null")
        if analysis and analysis.get("summary"):
            item["excerpt"] = analysis["summary"]["value"]
        result.append(item)
    return {"items": result, "total": total, "page": page, "stats": {**dict(stats), "active": active}}


def notice(notice_id, version=None):
    with connect() as db:
        row = db.execute("""
            SELECT a.*, s.name AS source, s.category, v.version, v.title, v.text, v.published, v.attachments,
            v.evidence, v.captured, v.analysis, v.ai_state, v.ai_error, v.model
            FROM announcements a JOIN sources s ON s.id=a.source_id
            JOIN versions v ON v.announcement_id=a.id AND v.version=COALESCE(?,a.current_version)
            WHERE a.id=?
        """, (version, notice_id)).fetchone()
        if row is None:
            raise AppError("اطلاعیه یا نسخهٔ مورد نظر پیدا نشد.", 404)
        versions = db.execute("SELECT version,title,captured FROM versions WHERE announcement_id=? ORDER BY version DESC", (notice_id,)).fetchall()
        drafts = db.execute("SELECT * FROM drafts WHERE announcement_id=? AND version=? ORDER BY updated DESC,id DESC", (notice_id, row["version"])).fetchall()
    result = dict(row)
    for key in ("attachments", "evidence", "analysis"):
        result[key] = json.loads(result[key] or "null")
    return {**result, "versions": [dict(v) for v in versions], "drafts": [dict(d) for d in drafts]}


def mark_read(notice_id, read):
    if not isinstance(read, bool):
        raise AppError("وضعیت خوانده‌شدن معتبر نیست.")
    with connect(write=True) as db:
        result = db.execute("UPDATE announcements SET is_read=? WHERE id=?", (int(read), notice_id))
        if not result.rowcount:
            raise AppError("اطلاعیه پیدا نشد.", 404)


def set_analysis(notice_id, version, state, model, analysis=None, error=None):
    with connect(write=True) as db:
        db.execute("UPDATE versions SET ai_state=?, model=?, analysis=COALESCE(?,analysis), ai_error=? WHERE announcement_id=? AND version=?",
                   (state, model, dump(analysis) if analysis else None, error, notice_id, version))


def due_analysis():
    with connect() as db:
        return db.execute("SELECT a.id, a.current_version " + LIST_JOIN + " WHERE v.ai_state='pending' ORDER BY a.id LIMIT 1").fetchone()


def create_draft(item, format_name, body, model):
    with connect(write=True) as db:
        current = db.execute("SELECT current_version FROM announcements WHERE id=?", (item["id"],)).fetchone()[0]
        row = db.execute("INSERT INTO drafts(announcement_id,version,format,body,model,status,updated) VALUES (?,?,?,?,?,?,?)",
                         (item["id"], item["version"], format_name, body, model, "draft" if current == item["version"] else "stale", now()))
        return dict(db.execute("SELECT * FROM drafts WHERE id=?", (row.lastrowid,)).fetchone())


def save_draft(draft_id, data):
    body = field(data, "body", 16000, required=True)
    status = data.get("status")
    if status not in ("draft", "approved", "rejected"):
        raise AppError("وضعیت پیش‌نویس معتبر نیست.")
    with connect(write=True) as db:
        row = db.execute("SELECT d.*,a.current_version FROM drafts d JOIN announcements a ON a.id=d.announcement_id WHERE d.id=?", (draft_id,)).fetchone()
        if row is None:
            raise AppError("پیش‌نویس پیدا نشد.", 404)
        if row["version"] != row["current_version"]:
            raise AppError("این پیش‌نویس برای نسخهٔ قبلی است. یک پیش‌نویس برای نسخهٔ جاری بسازید.", 409)
        db.execute("UPDATE drafts SET body=?, status=?, updated=? WHERE id=?", (body, status, now(), draft_id))
        return dict(db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone())
