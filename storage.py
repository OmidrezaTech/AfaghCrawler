"""SQLite storage for sources, immutable notice versions and editable drafts."""

import hashlib
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from crawler import CrawlError, PERSIAN_NEWS_DATE, news_index_url, public_url, source_host

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "afagh.sqlite3"
DEFAULT_CHECKS_PER_DAY = 2
MAX_CHECKS_PER_DAY = 24
SOURCE_RETRY_DELAYS = (300, 900, 2700, 7200, 21600)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
    scope TEXT NOT NULL, method TEXT NOT NULL, category TEXT NOT NULL DEFAULT '',
    interval INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', tested INTEGER NOT NULL DEFAULT 0,
    next_run INTEGER NOT NULL DEFAULT 0, retry_until INTEGER NOT NULL DEFAULT 0,
    last_check INTEGER, last_success INTEGER, error TEXT,
    preview TEXT, updated INTEGER NOT NULL, failure_streak INTEGER NOT NULL DEFAULT 0,
    source_page TEXT NOT NULL DEFAULT '', source_evidence TEXT NOT NULL DEFAULT '', source_attribution TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS source_cooldowns (
    host TEXT PRIMARY KEY, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
    url TEXT NOT NULL, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 0, is_read INTEGER NOT NULL DEFAULT 0, view_count INTEGER,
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
CREATE TABLE IF NOT EXISTS notice_keys (
    announcement_id INTEGER NOT NULL, version INTEGER NOT NULL, signature TEXT NOT NULL,
    PRIMARY KEY (announcement_id, version), FOREIGN KEY (announcement_id, version) REFERENCES versions(announcement_id, version)
);
CREATE TABLE IF NOT EXISTS notice_reviews (
    announcement_id INTEGER NOT NULL, version INTEGER NOT NULL, priority TEXT NOT NULL,
    topic TEXT NOT NULL, validity TEXT NOT NULL, published_date TEXT NOT NULL,
    deadline_at INTEGER, reviewed_at INTEGER, note TEXT NOT NULL,
    PRIMARY KEY (announcement_id, version), FOREIGN KEY (announcement_id, version) REFERENCES versions(announcement_id, version)
);
CREATE TABLE IF NOT EXISTS production (
    draft_id INTEGER PRIMARY KEY REFERENCES drafts(id), approved_at INTEGER,
    stage TEXT NOT NULL DEFAULT 'queued', planned_at INTEGER, published_at INTEGER,
    channel TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
    views INTEGER, saves INTEGER, shares INTEGER, actions INTEGER, measured_at INTEGER
);
CREATE INDEX IF NOT EXISTS sources_due ON sources(status, next_run);
CREATE INDEX IF NOT EXISTS drafts_notice ON drafts(announcement_id, version, updated);
CREATE INDEX IF NOT EXISTS notice_keys_signature ON notice_keys(signature);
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


def notice_key(title, text):
    return hashlib.sha256(dump([normalize(title), normalize(text)]).encode()).hexdigest()


@contextmanager
def connect(write=False):
    db = sqlite3.connect(DB, timeout=8)
    db.execute("PRAGMA foreign_keys = ON")
    db.row_factory = sqlite3.Row
    db.create_function("normalize", 1, normalize)
    db.create_function("notice_key", 2, notice_key)
    db.create_function("suggested_priority", 1, suggested_priority)
    db.create_function("notice_importance", 2, notice_importance, deterministic=True)
    db.create_function("curated_title_key", 2, curated_title_key, deterministic=True)
    db.create_function("publication_timestamp", 1, publication_timestamp, deterministic=True)
    db.create_function("source_topic", 2, source_topic, deterministic=True)
    db.create_function("news_index", 1, news_index_url, deterministic=True)
    db.create_function("source_host", 1, source_host, deterministic=True)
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
    with connect(write=True) as db:
        source_columns = {row["name"] for row in db.execute("PRAGMA table_info(sources)")}
        if "failure_streak" not in source_columns:
            db.execute("ALTER TABLE sources ADD COLUMN failure_streak INTEGER NOT NULL DEFAULT 0")
        for column in ("source_page", "source_evidence", "source_attribution"):
            if column not in source_columns:
                db.execute(f"ALTER TABLE sources ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
        if not any(row["name"] == "view_count" for row in db.execute("PRAGMA table_info(announcements)")):
            db.execute("ALTER TABLE announcements ADD COLUMN view_count INTEGER")
        db.execute("""
            INSERT INTO notice_keys
            SELECT v.announcement_id, v.version, notice_key(v.title, v.text)
            FROM versions v JOIN announcements a ON a.id=v.announcement_id AND a.current_version=v.version
            LEFT JOIN notice_keys k ON k.announcement_id=v.announcement_id AND k.version=v.version
            WHERE k.announcement_id IS NULL
        """)
        inserted = db.execute("INSERT OR IGNORE INTO settings VALUES ('checks_per_day', ?)", (str(DEFAULT_CHECKS_PER_DAY),))
        if inserted.rowcount:
            reschedule_active_sources(db, DEFAULT_CHECKS_PER_DAY)


try:
    TEHRAN = ZoneInfo("Asia/Tehran")
except ZoneInfoNotFoundError:
    TEHRAN = timezone(timedelta(hours=3, minutes=30))

PERSIAN_MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
                  "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
RECENT_DAYS = 3
CURATED_LIMIT = 24


def persian_date(year, month, day):
    if not (1300 <= year < 1500 and 1 <= month <= 12 and 1 <= day <= (31 if month < 7 else 30)):
        raise ValueError("Invalid Persian date")
    shifted = year + 1595
    days = -355668 + 365 * shifted + (shifted // 33) * 8 + ((shifted % 33 + 3) // 4)
    offset = (month - 1) * 31 if month <= 7 else 186 + (month - 7) * 30
    return date(1, 1, 1) + timedelta(days=days + offset + day - 366)


@lru_cache(maxsize=4096)
def publication_timestamp(value):
    if not value:
        return None
    text = normalize(value).strip("\u200e\u200f\u202a\u202c ")
    try:
        named = PERSIAN_NEWS_DATE.search(text)
        numeric = re.fullmatch(r"(1[34]\d{2})[-/](\d{1,2})[-/](\d{1,2})", text)
        if named:
            day, month, year = named[1].replace("،", "").split()
            local = persian_date(int(year), PERSIAN_MONTHS.index(month) + 1, int(day))
            parsed = datetime.combine(local, datetime.min.time(), TEHRAN)
        elif numeric:
            local = persian_date(*map(int, numeric.groups()))
            parsed = datetime.combine(local, datetime.min.time(), TEHRAN)
        else:
            try:
                parsed = datetime.fromisoformat(text.upper().replace("Z", "+00:00"))
            except ValueError:
                parsed = parsedate_to_datetime(text)
        return int((parsed if parsed.tzinfo else parsed.replace(tzinfo=TEHRAN)).timestamp())
    except (ValueError, TypeError, OverflowError):
        return None


def read_setting(db, key, default):
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def setting(key, default):
    with connect() as db:
        return read_setting(db, key, default)


def source_updates_enabled():
    return setting("source_updates", "1") == "1"


def scan_period(checks_per_day):
    return (86400 + checks_per_day - 1) // checks_per_day


def reschedule_active_sources(db, checks_per_day):
    db.execute("""
        UPDATE sources SET next_run = MAX(retry_until, COALESCE(last_check + ?, ?))
        WHERE status = 'active' AND failure_streak = 0
    """, (scan_period(checks_per_day), now()))


def save_settings(values):
    with connect(write=True) as db:
        if (rate := values.get("checks_per_day")) is not None and rate != read_setting(db, "checks_per_day", None):
            reschedule_active_sources(db, int(rate))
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


SOURCE_COOLDOWN = "MAX(s.retry_until, COALESCE(c.expires, 0))"
SOURCE_JOIN = " FROM sources s LEFT JOIN source_cooldowns c ON c.host = source_host(s.url)"
SOURCE_APPROVED = """(s.status = 'active' OR (s.status <> 'archived' AND COALESCE(
    (SELECT value FROM settings WHERE key='source_updates'), '1')='0'))"""

SOURCE_TOPICS = {
    "education": ("آموزش و دانشگاه", r"آموزش|دانشگاه|فرهنگیان|مدرسه|دانش آموز|دانشجو|پژوهش|نوآموز|مهارت"),
    "exams": ("سنجش و استخدام", r"سنجش|آزمون|استخدام|کنکور"),
    "health": ("بهداشت و درمان", r"علوم پزشکی|وزارت بهداشت|درمان|اورژانس|بیمه سلامت|هلال احمر"),
    "finance": ("بانک، مالیات و تجارت", r"بانک|مالیات|گمرک|اصناف|تجارت|بورس|تسهیلات|وام|سهام"),
    "welfare": ("بیمه، کار و رفاه", r"بیمه|بازنشست|تامین اجتماعی|تأمین اجتماعی|رفاه|بهزیستی|کارفرما|روابط کار|تعاون"),
    "justice": ("قضایی، ثبتی و انتظامی", r"پلیس|قضایی|سربازی|راهور|سخا|وکلا|ثبت شرکت|ثبت احوال|ثبت اسناد|دفاتر اسناد|سردفتران|گذرنامه|نظام وظیفه"),
    "transport": ("مسکن، راه و خودرو", r"مسکن|راهداری|راه و شهرسازی|املاک|خودرو"),
    "energy": ("آب، برق و گاز", r"فاضلاب|شرکت گاز|برق|نیروگاه|آب و|آب،"),
    "local": ("استانداری و خدمات شهری", r"استانداری|شهردار|شورای شهر|دهیاری|امور شهری"),
    "general": ("سازمان‌ها و خدمات عمومی", r"(?!)"),
}
SOURCE_TOPIC_ORDER = ("health", "exams", "justice", "energy", "local", "finance", "welfare", "transport", "education")


@lru_cache(maxsize=1024)
def source_topic(name, category):
    for text in (normalize(name), normalize(category)):
        for key in SOURCE_TOPIC_ORDER:
            if re.search(SOURCE_TOPICS[key][1], text):
                return key
    return "general"


def source_view(row):
    topic = source_topic(row["name"], row["category"])
    return {**row, "approved": bool(row["approved"]), "source_group": topic, "source_group_name": SOURCE_TOPICS[topic][0]}


def source(source_id):
    with connect() as db:
        row = db.execute(f"SELECT s.*, {SOURCE_COOLDOWN} AS cooldown_until, {SOURCE_APPROVED} AS approved" + SOURCE_JOIN + " WHERE s.id = ?", (source_id,)).fetchone()
    if row is None:
        raise AppError("منبع پیدا نشد.", 404)
    return source_view(row)


def sources():
    with connect() as db:
        rows = db.execute(f"""
            SELECT s.*, {SOURCE_COOLDOWN} AS cooldown_until, {SOURCE_APPROVED} AS approved,
                (SELECT count(*) FROM announcements a WHERE a.source_id = s.id AND NOT news_index(a.url)) AS notice_count
            {SOURCE_JOIN} ORDER BY (s.status = 'archived'), s.id DESC
        """).fetchall()
    return [source_view(row) for row in rows]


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
                url_changed = values[1] != previous["url"]
                db.execute("""
                    UPDATE sources SET name=?, url=?, scope=?, method=?, category=?, interval=?, updated=?,
                    status=?, tested=?, preview=?, error=?, next_run=?, retry_until=?, failure_streak=?,
                    source_page=CASE WHEN ? THEN '' ELSE source_page END,
                    source_evidence=CASE WHEN ? THEN '' ELSE source_evidence END,
                    source_attribution=CASE WHEN ? THEN '' ELSE source_attribution END
                    WHERE id=?
                """, (*values, now(), "pending" if changed else previous["status"],
                      0 if changed else previous["tested"], None if changed else previous["preview"],
                      None if changed else previous["error"], 0 if changed else previous["next_run"],
                      0 if changed else previous["retry_until"], 0 if changed else previous["failure_streak"],
                      url_changed, url_changed, url_changed, source_id))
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


def source_schedule(db, row, success, retry, transient, timestamp):
    streak = 0 if success else min(row["failure_streak"] + 1, len(SOURCE_RETRY_DELAYS))
    retry_until = timestamp + retry if retry else 0
    if retry_until:
        db.execute("""
            INSERT INTO source_cooldowns VALUES (?, ?) ON CONFLICT(host) DO UPDATE
            SET expires = MAX(expires, excluded.expires)
        """, (source_host(row["url"]), retry_until))
    if success:
        frequency = int(read_setting(db, "checks_per_day", DEFAULT_CHECKS_PER_DAY))
        delay = retry or scan_period(frequency)
    else:
        delay = SOURCE_RETRY_DELAYS[streak - 1] if transient else 86400
    return max(timestamp + delay, retry_until), retry_until, streak


def finish_test(source_id, preview, error=None, retry=0, transient=False):
    timestamp = now()
    with connect(write=True) as db:
        if read_setting(db, "source_updates", "1") == "0":
            raise AppError("به‌روزرسانی منابع خاموش است.", 409)
        row = db.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
        next_run, retry_until, streak = source_schedule(db, row, bool(preview), retry, transient, timestamp)
        if preview:
            next_run = max(timestamp if row["status"] == "pending" else row["next_run"], retry_until)
        db.execute("""
            UPDATE sources SET tested=CASE WHEN ? IS NOT NULL THEN 1 ELSE tested END,
            preview=COALESCE(?,preview), error=?, last_check=?, next_run=?, retry_until=?, failure_streak=? WHERE id=?
        """, (preview, preview, error, timestamp, next_run, retry_until, streak, source_id))


def due_sources():
    with connect() as db:
        timestamp = now()
        return [dict(row) for row in db.execute(f"""
            SELECT s.*, {SOURCE_COOLDOWN} AS cooldown_until {SOURCE_JOIN}
            WHERE COALESCE((SELECT value FROM settings WHERE key='source_updates'), '1')='1'
                AND (s.status='active' OR (s.status='pending' AND COALESCE(
                (SELECT value FROM settings WHERE key='automatic_sources'), '1')='1'))
                AND s.next_run <= ? AND {SOURCE_COOLDOWN} <= ?
            ORDER BY (s.status='pending'), s.next_run, s.id
        """, (timestamp, timestamp))]


def record_scan(source_row, items, error=None, retry=0, *, transient=False, connection_preview=None):
    timestamp = now()
    source_id = source_row["id"]
    added = changed = 0
    with connect(write=True) as db:
        if read_setting(db, "source_updates", "1") == "0":
            raise AppError("به‌روزرسانی منابع خاموش است.", 409)
        for item in items:
            attachments = dump(item.attachments)
            fields = [item.title, item.text, item.published, attachments]
            fingerprint = hashlib.sha256(dump(fields).encode()).hexdigest()
            previous = db.execute("""
                SELECT a.id, a.current_version, v.fingerprint, v.published FROM announcements a
                JOIN versions v ON v.announcement_id=a.id AND v.version=a.current_version
                WHERE a.source_id=? AND a.url=?
            """, (source_id, item.url)).fetchone()
            if previous is None:
                result = db.execute("INSERT INTO announcements(source_id,url,first_seen,last_seen,view_count) VALUES (?,?,?,?,?)",
                                    (source_id, item.url, timestamp, timestamp, item.view_count))
                notice_id, version = result.lastrowid, 1
                added += 1
            else:
                notice_id = previous["id"]
                unchanged = previous["fingerprint"] == fingerprint
                if not unchanged and (not item.published or not previous["published"]):
                    fields[2] = previous["published"]
                    unchanged = previous["fingerprint"] == hashlib.sha256(dump(fields).encode()).hexdigest()
                    if unchanged and item.published:
                        db.execute("UPDATE versions SET published=?,fingerprint=? WHERE announcement_id=? AND version=?",
                                   (item.published, fingerprint, notice_id, previous["current_version"]))
                if unchanged:
                    db.execute("UPDATE announcements SET last_seen=?, view_count=COALESCE(?,view_count) WHERE id=?",
                               (timestamp, item.view_count, notice_id))
                    continue
                version = previous["current_version"] + 1
                changed += 1
            db.execute("""
                INSERT INTO versions(announcement_id,version,fingerprint,title,text,published,attachments,evidence,captured)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (notice_id, version, fingerprint, item.title, item.text, item.published, attachments, dump(item.evidence), timestamp))
            db.execute("INSERT INTO notice_keys VALUES (?,?,?)", (notice_id, version, notice_key(item.title, item.text)))
            db.execute("UPDATE announcements SET current_version=?, last_seen=?, is_read=0, view_count=COALESCE(?,view_count) WHERE id=?",
                       (version, timestamp, item.view_count, notice_id))
            db.execute("UPDATE drafts SET status='stale' WHERE announcement_id=? AND version<?", (notice_id, version))
        next_run, retry_until, streak = source_schedule(db, source_row, bool(items), retry, transient, timestamp)
        activate = bool(connection_preview) and read_setting(db, "automatic_sources", "1") == "1"
        db.execute("""
            UPDATE sources SET last_check=?, last_success=CASE WHEN ? THEN ? ELSE last_success END,
            next_run=?, retry_until=?, failure_streak=?, error=?, preview=COALESCE(?,preview),
            tested=CASE WHEN ? IS NOT NULL THEN 1 ELSE tested END,
            status=CASE WHEN status='pending' AND ? THEN 'active' ELSE status END WHERE id=?
        """, (timestamp, bool(items), timestamp, next_run, retry_until, streak, error,
              connection_preview, connection_preview, activate, source_id))
    return {"added": added, "changed": changed, "found": len(items), "warning": error if items else None}


LIST_JOIN = """
    FROM announcements a JOIN sources s ON s.id=a.source_id
    JOIN versions v ON v.announcement_id=a.id AND v.version=a.current_version
    LEFT JOIN notice_keys k ON k.announcement_id=a.id AND k.version=v.version
    LEFT JOIN notice_reviews r ON r.announcement_id=a.id AND r.version=v.version
"""

REVIEW_FIELDS = "r.priority, r.topic, r.validity, r.published_date, r.deadline_at, r.reviewed_at, r.note"
PRIORITIES = ("P0", "P1", "P2", "P3")
VALIDITIES = ("pending", "verified", "hold")
TOPICS = ("آموزش", "استخدام و ثبت‌نام", "مالی", "حقوقی و دولتی", "تغییر خدمات", "سایر")


def topic_of(title):
    title = normalize(title)
    for topic, pattern in (
        ("مالی", r"مالیات|وام|تسهیلات|یارانه|بازنشست|بانک|مستمری"),
        ("حقوقی و دولتی", r"قضایی|وکالت|آیین نامه|گذرنامه|نظام وظیفه|اسناد رسمی"),
        ("استخدام و ثبت‌نام", r"استخدام|ثبت نام|آزمون|کارت ورود|کنکور"),
        ("آموزش", r"آموزش|راهنمایی|آشنایی|چگونه"),
        ("تغییر خدمات", r"خدمات|راهداری|سامانه|سرویس|تغییر"),
    ):
        if re.search(pattern, title):
            return topic
    return "سایر"


def suggested_priority(title):
    text = normalize(title)
    if re.search(r"فوری|آخرین فرصت", text):
        return "P0"
    if re.search(r"ثبت نام|فراخوان|مهلت", text):
        return "P1"
    return "P3" if topic_of(title) == "آموزش" else "P2"


def notice_importance(title, body):
    heading = normalize(title)
    if re.search(r"تسلیت|درگذشت|پیام تبریک|نوبت عکس|گزارش تصویری", heading):
        return 0
    lead = normalize(body[:500])
    patterns = (
        (90, r"آخرین فرصت|تمدید (?:مهلت|ثبت نام)|پایان مهلت"),
        (78, r"ثبت نام|نام نویسی|فراخوان|آگهی استخدام|آزمون استخدام|کارت ورود|مهلت|پذیرش|اعلام نتایج"),
        (63, r"تسهیلات|وام|یارانه|کالابرگ|مالیات|بخشنامه|شرایط جدید|زمان بندی آزمون|محدودیت تردد"),
    )
    for score, pattern in patterns:
        if re.search(pattern, heading):
            return score
    if re.search(r"اطلاعیه|قابل توجه|توجه توجه|اعلام", heading):
        for score, pattern in patterns:
            if re.search(pattern, lead):
                return score - 15
    status_text = heading + (" " + lead if re.search(r"اطلاعیه|اعلام|فوری", heading) else "")
    if not re.search(r"رفع (?:شد|اختلال|قطعی)|صرفه جویی|گزارش|درباره تعطیلی|بررسی", heading):
        if re.search(r"اختلال در|قطعی (?:آب|برق|گاز)|تعطیل.{0,30}(?:مدارس|ادارات|دانشگاه)|(?:مدارس|ادارات|دانشگاه).{0,30}تعطیل", status_text):
            return 65
    return 0


def curated_title_key(title, source):
    parts = re.split(r"\s+[-–—|｜]\s+", normalize(title))
    if len(parts) > 1:
        suffix = " ".join(re.findall(r"[^\W_]+", parts[-1]))
        publisher = " ".join(re.findall(r"[^\W_]+", normalize(source)))
        if len(suffix) >= 4 and f" {suffix} " in f" {publisher} ":
            parts.pop()
    words = [word for word in re.findall(r"[^\W_]+", " ".join(parts)) if word != "undefined"]
    text = " ".join(words)
    return text if len(words) >= 6 and len(text) >= 36 else None

def attach_review(item):
    topic = item.pop("topic") or topic_of(item["title"])
    published_date = item.pop("published_date") or ""
    item["editorial"] = {
        "priority": item.pop("priority") or suggested_priority(item["title"]), "topic": topic,
        "validity": item.pop("validity") or "pending", "published_date": published_date,
        "deadline_at": item.pop("deadline_at"), "reviewed_at": item.pop("reviewed_at"), "note": item.pop("note") or "",
    }
    if published_date:
        item["published"] = published_date
    return item


def joined_draft(db, draft_id):
    row = db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
    workflow = db.execute("SELECT * FROM production WHERE draft_id=?", (draft_id,)).fetchone()
    return {**dict(row), "production": dict(workflow) if workflow else None}


def brief_fields(analysis):
    if not analysis:
        return {}
    fields = {key: (analysis.get(key) or {}).get("value") for key in ("deadline", "opportunity", "fee")}
    for key in ("eligibility", "documents"):
        entries = analysis.get(key) or []
        if entries:
            fields[key] = entries[0].get("value")
    return {key: value for key, value in fields.items() if value}


def list_notices(query):
    clauses, values = ["NOT news_index(a.url)"], []
    view = query.get("view", "all")
    if view not in ("all", "featured", "popular"):
        raise AppError("نمای اطلاعیه معتبر نیست.")
    published = "publication_timestamp(COALESCE(NULLIF(r.published_date,''), v.published))"
    importance = """CASE
        WHEN r.priority='P0' THEN 110
        WHEN r.deadline_at IS NOT NULL THEN 105
        WHEN r.priority='P1' THEN 100
        ELSE notice_importance(v.title, v.text)
    END"""
    order = "ASC" if query.get("sort") == "old" else "DESC"
    ranking = f"v.captured {order}, a.id {order}"
    unique_order = "CASE r.validity WHEN 'verified' THEN 0 ELSE 1 END, a.id"
    if view != "all":
        current = now()
        clauses += [f"{published} BETWEEN ? AND ?", "COALESCE(r.validity, 'pending') <> 'hold'"]
        values += [current - RECENT_DAYS * 86400, current]
        if view == "featured":
            clauses += [f"({importance}) > 0", "(r.deadline_at IS NULL OR r.deadline_at >= ?)"]
            values.append(current)
            ranking = f"({importance}) DESC, {published} DESC, a.view_count DESC, a.id DESC"
            unique_order = f"CASE r.validity WHEN 'verified' THEN 0 ELSE 1 END, ({importance}) DESC, a.view_count DESC, a.id"
        else:
            clauses.append("a.view_count > 0")
            ranking = f"a.view_count DESC, {published} DESC, a.id DESC"
            unique_order = "a.view_count DESC, a.id"
    elif query.get("sort") == "priority":
        ranking = f"COALESCE(r.priority, suggested_priority(v.title)), {ranking}"
    term = normalize(query.get("q", "")[:160])
    if term:
        clauses.append("instr(normalize(v.title || ' ' || v.text), ?) > 0")
        values.append(term)
    filters = {"source": "a.source_id", "category": "s.category", "ai": "v.ai_state"}
    for key, column in filters.items():
        if query.get(key):
            clauses.append(f"{column} = ?")
            values.append(query[key][:100])
    if query.get("group") in SOURCE_TOPICS:
        clauses.append("source_topic(s.name, s.category) = ?")
        values.append(query["group"])
    state = query.get("status")
    if state in {"new", "read", "revised"}:
        clauses.append({"new": "a.is_read=0", "read": "a.is_read=1", "revised": "a.current_version>1"}[state])
    if query.get("priority") in PRIORITIES:
        clauses.append("COALESCE(r.priority, suggested_priority(v.title)) = ?")
        values.append(query["priority"])
    if query.get("validity") in VALIDITIES:
        clauses.append("COALESCE(r.validity, 'pending') = ?")
        values.append(query["validity"])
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
    offset = (page - 1) * 12
    limit = 12 if view == "all" else max(0, min(12, CURATED_LIMIT - offset))
    signature = "COALESCE(k.signature, v.fingerprint)"
    if view != "all":
        signature = f"COALESCE(curated_title_key(v.title, s.name), {signature})"
    matching = f"""
        WITH matching AS (
            SELECT a.id, row_number() OVER (
                PARTITION BY {signature}
                ORDER BY {unique_order}
            ) AS position {LIST_JOIN} {where}
        )
    """
    with connect() as db:
        total = db.execute(matching + "SELECT count(*) FROM matching WHERE position=1", values).fetchone()[0]
        if view != "all":
            total = min(total, CURATED_LIMIT)
        rows = db.execute(f"""
            {matching}
            SELECT a.id, a.url, a.source_id, s.name AS source, s.category, s.source_attribution, a.is_read, a.current_version, a.view_count,
            v.title, substr(v.text,1,230) AS excerpt, v.published, v.captured, v.ai_state, v.analysis, {REVIEW_FIELDS}
            {LIST_JOIN} JOIN matching m ON m.id=a.id AND m.position=1
            ORDER BY {ranking} LIMIT ? OFFSET ?
        """, (*values, limit, offset)).fetchall()
        stats = db.execute("""
            SELECT count(DISTINCT COALESCE(k.signature, v.fingerprint)) AS total,
            count(DISTINCT COALESCE(k.signature, v.fingerprint)) FILTER (WHERE a.is_read=0) AS unread,
            count(DISTINCT COALESCE(k.signature, v.fingerprint)) FILTER (WHERE a.current_version>1) AS revised,
            count(DISTINCT COALESCE(k.signature, v.fingerprint)) FILTER (WHERE v.ai_state IN ('review','failed')) AS review
        """ + LIST_JOIN + " WHERE NOT news_index(a.url)").fetchone()
        active = db.execute("SELECT count(*) FROM sources WHERE status='active'").fetchone()[0]
    result = []
    for row in rows:
        item = attach_review(dict(row))
        analysis = json.loads(item.pop("analysis") or "null")
        if analysis and analysis.get("summary"):
            item["excerpt"] = analysis["summary"]["value"]
        item["brief"] = brief_fields(analysis)
        result.append(item)
    return {"items": result, "total": total, "page": page, "view": view,
            "window_days": RECENT_DAYS if view != "all" else None,
            "stats": {**dict(stats), "active": active}}


def notice(notice_id, version=None):
    with connect() as db:
        row = db.execute(f"""
            SELECT a.*, s.name AS source, s.category, s.source_attribution, v.version, v.title, v.text, v.published, v.attachments,
            v.evidence, v.captured, v.analysis, v.ai_state, v.ai_error, v.model, {REVIEW_FIELDS}
            FROM announcements a JOIN sources s ON s.id=a.source_id
            JOIN versions v ON v.announcement_id=a.id AND v.version=COALESCE(?,a.current_version)
            LEFT JOIN notice_reviews r ON r.announcement_id=a.id AND r.version=v.version
            WHERE a.id=?
        """, (version, notice_id)).fetchone()
        if row is None:
            raise AppError("اطلاعیه یا نسخهٔ مورد نظر پیدا نشد.", 404)
        versions = db.execute("SELECT version,title,captured FROM versions WHERE announcement_id=? ORDER BY version DESC", (notice_id,)).fetchall()
        drafts = [joined_draft(db, draft["id"]) for draft in db.execute(
            "SELECT id FROM drafts WHERE announcement_id=? AND version=? ORDER BY updated DESC,id DESC", (notice_id, row["version"]),
        )]
    result = attach_review(dict(row))
    for key in ("attachments", "evidence", "analysis"):
        result[key] = json.loads(result[key] or "null")
    return {**result, "versions": [dict(v) for v in versions], "drafts": drafts}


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
        return db.execute("""
            SELECT a.id, a.current_version
        """ + LIST_JOIN + """
            WHERE v.ai_state='pending' AND NOT news_index(a.url) AND (k.signature IS NULL OR NOT EXISTS (
                SELECT 1 FROM notice_keys duplicate JOIN announcements other ON other.id=duplicate.announcement_id
                AND other.current_version=duplicate.version WHERE duplicate.signature=k.signature AND other.id<a.id AND NOT news_index(other.url)
            )) ORDER BY a.id LIMIT 1
        """).fetchone()


def create_draft(item, format_name, body, model):
    with connect(write=True) as db:
        current = db.execute("SELECT current_version FROM announcements WHERE id=?", (item["id"],)).fetchone()[0]
        row = db.execute("INSERT INTO drafts(announcement_id,version,format,body,model,status,updated) VALUES (?,?,?,?,?,?,?)",
                         (item["id"], item["version"], format_name, body, model, "draft" if current == item["version"] else "stale", now()))
        return joined_draft(db, row.lastrowid)


def unsafe_intake(body):
    sentences = re.split(r"[.\n؛!?؟]", normalize(body))
    for line in sentences:
        if (re.search(r"دایرکت|کامنت|پیام خصوصی|direct|comment", line)
                and re.search(r"کد ملی|مدارک|کارت ملی|اطلاعات بانکی|شماره کارت|رمز یک\s*بار\s*مصرف|رمز پویا|otp", line)
                and re.search(r"بفرست|ارسال|بفرمایید|وارد کنید|send", line)
                and not re.search(r"نفرست|ارسال نکن|خودداری|نفرمایید|عدم ارسال|هرگز|do not", line)):
            return True
    return False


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
        workflow = db.execute("SELECT stage, approved_at FROM production WHERE draft_id=?", (draft_id,)).fetchone()
        if workflow and workflow["stage"] == "published":
            raise AppError("متن منتشرشده ثبت شده است. برای تغییر، پیش‌نویس تازه بسازید.", 409)
        if status == "approved":
            review = db.execute("SELECT validity FROM notice_reviews WHERE announcement_id=? AND version=?", (row["announcement_id"], row["version"])).fetchone()
            if not review or review["validity"] != "verified":
                raise AppError("کارشناس ابتدا باید اعتبار همین نسخهٔ اطلاعیه را تأیید کند.", 409)
            if unsafe_intake(body):
                raise AppError("درخواست اطلاعات حساس در کامنت یا دایرکت را از متن حذف کنید.")
            if row["status"] != "approved" or body != row["body"] or not workflow or not workflow["approved_at"]:
                db.execute("""
                    INSERT INTO production(draft_id,approved_at) VALUES (?,?)
                    ON CONFLICT(draft_id) DO UPDATE SET approved_at=excluded.approved_at, stage='queued'
                """, (draft_id, now()))
        elif workflow:
            db.execute("UPDATE production SET approved_at=NULL, stage='queued' WHERE draft_id=?", (draft_id,))
        db.execute("UPDATE drafts SET body=?, status=?, updated=? WHERE id=?", (body, status, now(), draft_id))
        return joined_draft(db, draft_id)
