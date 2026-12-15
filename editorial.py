"""Human review, production tracking and aggregate publication metrics."""

from datetime import datetime, time

import storage
from crawler import CrawlError, public_url
from storage import AppError


STAGES = ("queued", "design", "editing", "ready")
CHANNELS = ("instagram", "telegram", "website", "other")
METRICS = ("views", "saves", "shares", "actions")


def date_value(data, key):
    raw = storage.field(data, key, 40)
    if not raw:
        return None
    try:
        if "T" not in raw or not 1970 <= int(raw[:4]) <= 2100:
            raise ValueError
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=storage.TEHRAN)
        return int(parsed.timestamp())
    except (ValueError, OverflowError, OSError):
        raise AppError("تاریخ و ساعت را به‌صورت معتبر وارد کنید.") from None


def save_review(notice_id, version, data):
    priority, validity, topic = (data.get(key) for key in ("priority", "validity", "topic"))
    if priority not in storage.PRIORITIES or validity not in storage.VALIDITIES or topic not in storage.TOPICS:
        raise AppError("اولویت، موضوع و وضعیت اعتبار را انتخاب کنید.")
    reviewed_at = storage.now() if validity == "verified" else None
    published = storage.field(data, "published_date", 150)
    deadline = date_value(data, "deadline_at")
    note = storage.field(data, "note", 600)
    with storage.connect(write=True) as db:
        current = db.execute("SELECT current_version FROM announcements WHERE id=?", (notice_id,)).fetchone()
        if current is None:
            raise AppError("اطلاعیه پیدا نشد.", 404)
        if version != current["current_version"]:
            raise AppError("نسخهٔ جاری اطلاعیه را برای بازبینی باز کنید.", 409)
        db.execute("""
            INSERT INTO notice_reviews(announcement_id,version,priority,topic,validity,published_date,deadline_at,reviewed_at,note)
            VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(announcement_id,version) DO UPDATE SET
            priority=excluded.priority, topic=excluded.topic, validity=excluded.validity, published_date=excluded.published_date,
            deadline_at=excluded.deadline_at, reviewed_at=excluded.reviewed_at, note=excluded.note
        """, (notice_id, version, priority, topic, validity, published, deadline, reviewed_at, note))
        if validity != "verified":
            db.execute("""
                UPDATE drafts SET status='draft', updated=? WHERE announcement_id=? AND version=? AND status='approved'
                AND NOT EXISTS (SELECT 1 FROM production p WHERE p.draft_id=drafts.id AND p.published_at IS NOT NULL)
            """, (storage.now(), notice_id, version))
            db.execute("""
                UPDATE production SET approved_at=NULL, stage='queued' WHERE published_at IS NULL
                AND draft_id IN (SELECT id FROM drafts WHERE announcement_id=? AND version=?)
            """, (notice_id, version))
    return notice_view(storage.notice(notice_id, version))


def target_time(priority, approval, planned):
    if not approval:
        return None
    if priority == "P0":
        return approval + 30 * 60
    if priority == "P1":
        return approval + 2 * 3600
    if priority == "P2":
        approval_date = datetime.fromtimestamp(approval, storage.TEHRAN).date()
        return int(datetime.combine(approval_date, time(23, 59, 59), storage.TEHRAN).timestamp())
    return planned


def draft_with_target(draft, priority):
    workflow = draft.get("production")
    if workflow:
        workflow["target_at"] = target_time(priority, workflow["approved_at"], workflow["planned_at"])
    return draft


def notice_view(item):
    for draft in item["drafts"]:
        draft_with_target(draft, item["editorial"]["priority"])
    return item


def draft_view(draft):
    item = storage.notice(draft["announcement_id"], draft["version"])
    return draft_with_target(draft, item["editorial"]["priority"])


def update_production(draft_id, data):
    action = data.get("action")
    with storage.connect(write=True) as db:
        row = db.execute("""
            SELECT d.version, d.status, d.body, a.current_version, r.validity, p.approved_at, p.published_at
            FROM drafts d JOIN announcements a ON a.id=d.announcement_id
            LEFT JOIN notice_reviews r ON r.announcement_id=a.id AND r.version=d.version
            LEFT JOIN production p ON p.draft_id=d.id WHERE d.id=?
        """, (draft_id,)).fetchone()
        if row is None:
            raise AppError("پیش‌نویس پیدا نشد.", 404)
        if action == "metrics":
            if not row["published_at"]:
                raise AppError("ابتدا انتشار را ثبت کنید.", 409)
            counts = [storage.integer(data.get(key, 0), 0, 1_000_000_000, "آمار باید عدد صحیح و غیرمنفی باشد.") for key in METRICS]
            db.execute("UPDATE production SET views=?, saves=?, shares=?, actions=?, measured_at=? WHERE draft_id=?",
                       (*counts, storage.now(), draft_id))
        else:
            if row["published_at"]:
                raise AppError("انتشار این پیش‌نویس قبلاً ثبت شده است.", 409)
            if row["version"] != row["current_version"] or row["status"] != "approved" or not row["approved_at"] or row["validity"] != "verified":
                raise AppError("اعتبار همین نسخه و پیش‌نویس باید توسط کارشناس تأیید شوند.", 409)
            if action == "stage":
                stage = data.get("stage")
                if stage not in STAGES:
                    raise AppError("مرحلهٔ تولید را انتخاب کنید.")
                db.execute("UPDATE production SET stage=? WHERE draft_id=?", (stage, draft_id))
            elif action == "plan":
                db.execute("UPDATE production SET planned_at=? WHERE draft_id=?", (date_value(data, "planned_at"), draft_id))
            elif action == "publish":
                channel = data.get("channel")
                if channel not in CHANNELS:
                    raise AppError("کانال انتشار را انتخاب کنید.")
                published = date_value(data, "published_at") or storage.now()
                if published > storage.now() or published < row["approved_at"]:
                    raise AppError("زمان انتشار باید بعد از تأیید و حداکثر زمان فعلی باشد.")
                if storage.unsafe_intake(row["body"]):
                    raise AppError("درخواست اطلاعات حساس در کامنت یا دایرکت را از متن حذف کنید.")
                raw_url = storage.field(data, "url", 2048)
                try:
                    url = public_url(raw_url) if raw_url else ""
                except CrawlError as error:
                    raise AppError(str(error)) from None
                db.execute("UPDATE production SET stage='published', published_at=?, channel=?, url=? WHERE draft_id=?",
                           (published, channel, url, draft_id))
            else:
                raise AppError("عملیات تولید محتوا معتبر نیست.")
        draft = storage.joined_draft(db, draft_id)
    return draft_view(draft)


def report():
    with storage.connect() as db:
        published = db.execute("SELECT count(*) FROM production WHERE published_at IS NOT NULL").fetchone()[0]
        queue = db.execute("""
            SELECT p.draft_id, d.announcement_id, d.format, p.stage, p.planned_at, p.approved_at, v.title,
            r.priority, r.deadline_at FROM production p JOIN drafts d ON d.id=p.draft_id
            JOIN announcements a ON a.id=d.announcement_id AND a.current_version=d.version
            JOIN versions v ON v.announcement_id=a.id AND v.version=d.version
            JOIN notice_reviews r ON r.announcement_id=a.id AND r.version=d.version
            WHERE p.published_at IS NULL AND p.approved_at IS NOT NULL AND d.status='approved' AND r.validity='verified'
            ORDER BY r.priority, p.approved_at
        """).fetchall()
        performance = [dict(row) for row in db.execute("""
            SELECT d.format, count(*) AS measured, sum(p.views) AS views,
            sum(p.saves) AS saves, sum(p.shares) AS shares, sum(p.actions) AS actions
            FROM production p JOIN drafts d ON d.id=p.draft_id
            WHERE p.published_at IS NOT NULL AND p.measured_at IS NOT NULL GROUP BY d.format
        """)]
    tasks = []
    for row in queue:
        task = dict(row)
        task["target_at"] = target_time(task["priority"], task["approved_at"], task["planned_at"])
        tasks.append(task)
    for row in performance:
        interactions = row["saves"] + row["shares"] + row["actions"]
        row["interactions"] = interactions
        row["rate"] = round(interactions * 100 / row["views"], 1) if row["views"] else None
    performance.sort(key=lambda row: (row["rate"] is not None, row["rate"] or 0, row["measured"]), reverse=True)
    return {"published": published, "production": tasks, "performance": performance}
