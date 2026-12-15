"""OpenAPI contract for Afagh's local HTTP endpoints."""

from gapgpt import DEFAULT_MODEL, FORMATS, REASONING_EFFORT
from editorial import CHANNELS, STAGES
from storage import DEFAULT_CHECKS_PER_DAY, MAX_CHECKS_PER_DAY, PRIORITIES, TOPICS, VALIDITIES


def ref(name):
    return {"$ref": f"#/components/schemas/{name}"}


def obj(properties, required=()):
    return {"type": "object", "properties": properties, **({"required": list(required)} if required else {})}


def array(item):
    return {"type": "array", "items": item}


def choices(*values):
    return {"type": "string", "enum": values}


def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}


TEXT = {"type": "string"}
INTEGER = {"type": "integer"}
BOOL = {"type": "boolean"}
URL = {"type": "string", "format": "uri"}
IDENTIFIER = {"type": "integer", "minimum": 1}
TIMESTAMP = {"type": "integer", "description": "زمان ثبت به ثانیه از یونیکس"}
ANALYSIS_STATE = choices("pending", "analyzed", "review", "failed")
SOURCE_INPUT = {
    "name": {**TEXT, "maxLength": 100},
    "url": {**URL, "maxLength": 2048},
    "scope": {**TEXT, "maxLength": 250, "default": "/", "description": "پیشوند مسیر مجاز در همان دامنه"},
    "method": {**choices("auto", "page", "list", "feed"), "default": "auto"},
    "category": {**TEXT, "maxLength": 45},
    "interval": {**INTEGER, "minimum": 10, "maximum": 10080, "default": 60, "deprecated": True, "description": "فیلد نسخهٔ قبلی. زمان‌بندی جاری از تنظیم تعداد بررسی روزانه استفاده می‌کند."},
}
NOTICE_VERSION = {**IDENTIFIER, "maximum": 1_000_000}
AI_JOB_ID = {**TEXT, "pattern": "^[a-f0-9]{32}$"}
ASYNC_AI = {**BOOL, "default": False, "description": "شناسهٔ کار را بلافاصله برای پیگیری وضعیت برمی‌گرداند."}
DRAFT_STATUS = choices("draft", "approved", "rejected")
MODEL = {**TEXT, "maxLength": 140, "default": DEFAULT_MODEL}
KEY = {**TEXT, "format": "password", "maxLength": 512, "writeOnly": True, "description": "کلید GapGPT اختیاری است. ارسال مقدار تازه، کلید این نشست را جایگزین می‌کند."}
FREQUENCY = {**INTEGER, "minimum": 1, "maximum": MAX_CHECKS_PER_DAY, "default": DEFAULT_CHECKS_PER_DAY}

SCHEMAS = {
    "Error": obj({"error": TEXT}, ("error",)),
    "Settings": obj({
        "has_key": BOOL, "model": MODEL, "base": URL, "reasoning_effort": choices(REASONING_EFFORT),
        "automatic": BOOL, "automatic_drafts": BOOL, "automatic_sources": BOOL, "source_updates": BOOL, "checks_per_day": FREQUENCY, "editorial": BOOL,
        "ai_concurrency": IDENTIFIER,
    }),
    "SettingsUpdate": obj({
        "key": KEY, "model": MODEL, "automatic": BOOL, "automatic_drafts": BOOL, "automatic_sources": BOOL,
        "source_updates": {**BOOL, "description": "خاموش کردن بررسی و تأیید خودکار همهٔ منابع ثبت‌شدهٔ جاری."},
        "checks_per_day": FREQUENCY,
        "clear": {**BOOL, "default": False, "description": "پاک کردن کلید نشست"},
    }),
    "ConnectionTest": obj({
        "key": {**KEY, "description": "کلید اختیاری برای آزمون همین درخواست"}, "model": MODEL,
        "generate": {**BOOL, "default": False, "description": "تولید داستان کوتاه نمونه با Responses API. این درخواست ممکن است هزینه داشته باشد."},
    }),
    "ConnectionResult": obj({
        "models": array(TEXT), "model_found": BOOL, "generation_checked": BOOL,
        "output_text": {**TEXT, "maxLength": 4000, "description": "متن پاسخ نمونه در حالت تولید"},
    }),
    "SourceInput": obj(SOURCE_INPUT, ("name", "url")),
    "Source": obj({
        **SOURCE_INPUT, "id": IDENTIFIER, "status": choices("pending", "active", "paused", "archived"), "approved": BOOL,
        "tested": {**INTEGER, "enum": [0, 1]}, "running": BOOL, "queued": BOOL, "notice_count": INTEGER,
        "next_run": TIMESTAMP, "retry_until": TIMESTAMP, "cooldown_until": TIMESTAMP, "failure_streak": INTEGER,
        "last_check": nullable(TIMESTAMP),
        "last_success": nullable(TIMESTAMP), "updated": TIMESTAMP, "error": nullable(TEXT),
        "preview": nullable({**TEXT, "description": "نمونهٔ تست به‌صورت متن JSON"}),
        "source_page": TEXT, "source_evidence": TEXT, "source_attribution": TEXT, "source_group": TEXT, "source_group_name": TEXT,
    }),
    "SourcePreview": obj({"title": TEXT, "url": URL, "excerpt": TEXT, "published": TEXT, "robots": TEXT}),
    "CrawlResult": obj({"added": INTEGER, "changed": INTEGER, "found": INTEGER, "warning": nullable(TEXT)}),
    "NoticeSummary": obj({
        "id": IDENTIFIER, "url": URL, "source_id": IDENTIFIER, "source": TEXT, "category": TEXT,
        "source_attribution": TEXT,
        "is_read": {**INTEGER, "enum": [0, 1]}, "current_version": NOTICE_VERSION,
        "title": TEXT, "excerpt": TEXT, "published": TEXT, "captured": TIMESTAMP, "ai_state": ANALYSIS_STATE,
        "view_count": nullable(INTEGER),
        "brief": obj({key: TEXT for key in ("deadline", "opportunity", "eligibility", "documents", "fee")}),
        "editorial": ref("EditorialReview"),
    }),
    "NoticeList": obj({
        "items": array(ref("NoticeSummary")), "total": INTEGER, "page": INTEGER,
        "view": choices("all", "featured", "popular"), "window_days": nullable(INTEGER),
        "stats": obj({"total": INTEGER, "unread": INTEGER, "revised": INTEGER, "review": INTEGER, "active": INTEGER}),
    }),
    "Evidence": obj({"id": IDENTIFIER, "page": nullable(IDENTIFIER), "text": TEXT}),
    "Claim": obj({"value": TEXT, "evidence_ids": array(IDENTIFIER)}),
    "Analysis": obj({
        "summary": nullable(ref("Claim")), "deadline": nullable(ref("Claim")), "fee": nullable(ref("Claim")),
        "eligibility": array(ref("Claim")), "documents": array(ref("Claim")), "opportunity": nullable(ref("Claim")),
        "needs_review": BOOL, "evidence": array(ref("Evidence")),
    }),
    "Notice": obj({
        "id": IDENTIFIER, "source_id": IDENTIFIER, "url": URL, "first_seen": TIMESTAMP, "last_seen": TIMESTAMP,
        "current_version": NOTICE_VERSION, "is_read": {**INTEGER, "enum": [0, 1]}, "source": TEXT, "category": TEXT,
        "source_attribution": TEXT, "view_count": nullable(INTEGER),
        "version": NOTICE_VERSION, "title": TEXT, "text": TEXT, "published": TEXT, "captured": TIMESTAMP,
        "attachments": array(obj({"name": TEXT, "url": URL})), "evidence": array(obj({"page": IDENTIFIER, "text": TEXT})),
        "analysis": nullable(ref("Analysis")), "ai_state": ANALYSIS_STATE, "ai_error": nullable(TEXT), "model": nullable(TEXT),
        "versions": array(obj({"version": NOTICE_VERSION, "title": TEXT, "captured": TIMESTAMP})), "drafts": array(ref("Draft")),
        "editorial": ref("EditorialReview"), "ai_jobs": array(ref("AIJob")),
    }),
    "Draft": obj({
        "id": IDENTIFIER, "announcement_id": IDENTIFIER, "version": NOTICE_VERSION, "format": choices(*FORMATS),
        "body": TEXT, "model": TEXT, "status": choices(*DRAFT_STATUS["enum"], "stale"), "updated": TIMESTAMP, "production": nullable(ref("Production")),
    }),
    "DraftInput": obj({"version": NOTICE_VERSION, "format": choices(*FORMATS), "async": ASYNC_AI}, ("format",)),
    "AIJob": obj({
        "id": AI_JOB_ID, "notice_id": IDENTIFIER, "version": NOTICE_VERSION, "action": choices("analysis", "drafts"),
        "format": nullable(choices(*FORMATS)), "state": choices("queued", "running", "done", "failed"), "error": nullable(TEXT),
    }),
    "AIJobResult": {"allOf": [ref("AIJob"), obj({"result": {"anyOf": [ref("Notice"), ref("Draft"), {"type": "null"}]}})]},
    "DraftUpdate": obj({"body": {**TEXT, "maxLength": 16000}, "status": DRAFT_STATUS}, ("body", "status")),
    "EditorialReview": obj({"priority": choices(*PRIORITIES), "topic": choices(*TOPICS), "validity": choices(*VALIDITIES),
        "published_date": TEXT, "deadline_at": nullable(TIMESTAMP), "reviewed_at": nullable(TIMESTAMP), "note": TEXT}),
    "ReviewInput": obj({"version": NOTICE_VERSION, "priority": choices(*PRIORITIES), "topic": choices(*TOPICS), "validity": choices(*VALIDITIES),
        "published_date": TEXT, "deadline_at": {**TEXT, "description": "تاریخ و ساعت میلادی. در صورت نبود منطقهٔ زمانی، تهران در نظر گرفته می‌شود."}, "note": TEXT},
        ("version", "priority", "topic", "validity")),
    "Production": obj({"approved_at": nullable(TIMESTAMP), "stage": choices(*STAGES, "published"), "planned_at": nullable(TIMESTAMP),
        "target_at": nullable(TIMESTAMP), "published_at": nullable(TIMESTAMP), "channel": TEXT, "url": TEXT,
        "views": nullable(INTEGER), "saves": nullable(INTEGER), "shares": nullable(INTEGER), "actions": nullable(INTEGER), "measured_at": nullable(TIMESTAMP)}),
    "ProductionInput": obj({"action": choices("stage", "plan", "publish", "metrics"), "stage": choices(*STAGES), "planned_at": TEXT,
        "channel": choices(*CHANNELS), "url": URL, "published_at": TEXT, "views": INTEGER, "saves": INTEGER, "shares": INTEGER, "actions": INTEGER}, ("action",)),
    "EditorialReport": obj({"published": INTEGER, "production": array(obj({"draft_id": IDENTIFIER, "announcement_id": IDENTIFIER,
        "title": TEXT, "priority": choices(*PRIORITIES), "format": choices(*FORMATS), "stage": choices(*STAGES), "target_at": nullable(TIMESTAMP)})),
        "performance": array(obj({"format": choices(*FORMATS), "measured": INTEGER, "views": INTEGER, "saves": INTEGER,
            "shares": INTEGER, "actions": INTEGER, "interactions": INTEGER, "rate": nullable({"type": "number"})}))}),
}


def json_content(schema, example=None):
    return {"application/json": {"schema": schema, **({"example": example} if example is not None else {})}}


def parameter(name, schema, description, location="query"):
    return {"name": name, "in": location, "required": location == "path", "schema": schema, "description": description}


def operation(tag, summary, response, *, status=200, parameters=(), body=None, example=None, description=None):
    item = {
        "tags": [tag], "summary": summary,
        "responses": {
            str(status): {"description": "درخواست موفق بود.", "content": json_content(response)},
            "default": {"description": "شرح خطا", "content": json_content(ref("Error"))},
        },
    }
    if parameters:
        item["parameters"] = list(parameters)
    if body is not None:
        item["requestBody"] = {"required": True, "content": json_content(body, example)}
    if description:
        item["description"] = description
    return item


SETTINGS = "تنظیمات بررسی و GapGPT"
SOURCES = "منابع"
NOTICES = "اطلاعیه‌ها"
DRAFTS = "پیش‌نویس‌ها"
EDITORIAL = "بازبینی و انتشار"
SOURCE_ID = parameter("id", IDENTIFIER, "شناسهٔ منبع", "path")
NOTICE_ID = parameter("id", IDENTIFIER, "شناسهٔ اطلاعیه", "path")
SOURCE_EXAMPLE = {"name": "منبع نمونه", "url": "https://example.org/news", "method": "auto", "interval": 60}

PATHS = {
    "/api/settings": {
        "get": operation(SETTINGS, "خواندن تنظیمات جاری", ref("Settings")),
        "post": operation(SETTINGS, "ذخیرهٔ زمان‌بندی و تنظیمات GapGPT", ref("Settings"), body=ref("SettingsUpdate"), example={"checks_per_day": DEFAULT_CHECKS_PER_DAY, "model": DEFAULT_MODEL, "automatic": False}),
    },
    "/api/settings/test": {
        "post": operation(SETTINGS, "تست اتصال یا آزمون پاسخ مدل", ref("ConnectionResult"), body=ref("ConnectionTest"), example={"model": DEFAULT_MODEL, "generate": False}),
    },
    "/api/sources": {
        "get": operation(SOURCES, "فهرست منابع و وضعیت بررسی", array(ref("Source"))),
        "post": operation(SOURCES, "ثبت یک منبع جدید", ref("Source"), status=201, body=ref("SourceInput"), example=SOURCE_EXAMPLE),
    },
    "/api/sources/{id}": {
        "patch": operation(SOURCES, "ویرایش تنظیمات منبع", ref("Source"), parameters=(SOURCE_ID,), body=ref("SourceInput"), example=SOURCE_EXAMPLE),
    },
    "/api/announcements": {
        "get": operation(NOTICES, "جست‌وجو و فهرست اطلاعیه‌ها", ref("NoticeList"), parameters=(
            parameter("q", {**TEXT, "maxLength": 160}, "جست‌وجو در عنوان و متن"),
            parameter("source", IDENTIFIER, "شناسهٔ منبع"),
            parameter("group", TEXT, "شناسهٔ گروه موضوعی منابع"),
            parameter("view", {**choices("all", "featured", "popular"), "default": "all"}, "همه، منتخب یا پربازدید در سه روز اخیر"),
            parameter("category", TEXT, "دسته‌بندی منبع"),
            parameter("status", choices("new", "read", "revised"), "وضعیت اطلاعیه"),
            parameter("ai", ANALYSIS_STATE, "وضعیت تحلیل"),
            parameter("priority", choices(*PRIORITIES), "اولویت انتشار"),
            parameter("validity", choices(*VALIDITIES), "اعتبار اطلاعیه"),
            parameter("from", {**TEXT, "format": "date"}, "تاریخ میلادی آغاز بازهٔ دریافت"),
            parameter("to", {**TEXT, "format": "date"}, "تاریخ میلادی پایان بازهٔ دریافت"),
            parameter("sort", choices("old", "priority"), "قدیمی‌ترین یا اولویت انتشار"),
            parameter("page", {**IDENTIFIER, "maximum": 100000, "default": 1}, "شمارهٔ صفحه، ۱۲ اطلاعیه در هر صفحه"),
        )),
    },
    "/api/announcements/{id}": {
        "get": operation(NOTICES, "متن، تحلیل و تاریخچهٔ یک اطلاعیه", ref("Notice"), parameters=(NOTICE_ID, parameter("version", NOTICE_VERSION, "نسخهٔ اطلاعیه، پیش‌فرض نسخهٔ جاری"))),
    },
    "/api/announcements/{id}/read": {
        "patch": operation(NOTICES, "تغییر وضعیت خوانده‌شدن", obj({"ok": BOOL}), parameters=(NOTICE_ID,), body=obj({"read": BOOL}, ("read",)), example={"read": True}),
    },
    "/api/announcements/{id}/analysis": {
        "post": operation(NOTICES, "تحلیل مستند با GapGPT", ref("Notice"), parameters=(NOTICE_ID,), body=obj({"version": NOTICE_VERSION, "force": BOOL, "async": ASYNC_AI}), example={"async": True}, description="تحلیل تازه ممکن است از اعتبار API استفاده کند."),
    },
    "/api/announcements/{id}/drafts": {
        "post": operation(DRAFTS, "تولید پیش‌نویس برای نسخهٔ جاری", ref("Draft"), status=201, parameters=(NOTICE_ID,), body=ref("DraftInput"), example={"format": "telegram", "async": True}, description="این عملیات یک درخواست متنی به GapGPT می‌فرستد."),
    },
    "/api/ai/jobs": {
        "get": operation(NOTICES, "وضعیت کارهای هوش مصنوعی یک نسخه از اطلاعیه", array(ref("AIJob")), parameters=(
            {**parameter("notice_id", IDENTIFIER, "شناسهٔ اطلاعیه"), "required": True},
            {**parameter("version", NOTICE_VERSION, "نسخهٔ اطلاعیه"), "required": True},
        )),
    },
    "/api/ai/jobs/{job_id}": {
        "get": operation(NOTICES, "وضعیت و نتیجهٔ یک کار هوش مصنوعی", ref("AIJobResult"), parameters=(
            parameter("job_id", AI_JOB_ID, "شناسهٔ کار", "path"),
        )),
    },
    "/api/drafts/{id}": {
        "patch": operation(DRAFTS, "ویرایش یا تأیید پیش‌نویس", ref("Draft"), parameters=(parameter("id", IDENTIFIER, "شناسهٔ پیش‌نویس", "path"),), body=ref("DraftUpdate"), example={"body": "متن بازبینی‌شده", "status": "approved"}),
    },
    "/api/announcements/{id}/review": {
        "patch": operation(EDITORIAL, "ثبت اعتبار، موضوع و اولویت نسخهٔ جاری", ref("Notice"), parameters=(NOTICE_ID,),
                           body=ref("ReviewInput"), example={"version": 1, "priority": "P1", "topic": "استخدام و ثبت‌نام", "validity": "verified"}),
    },
    "/api/drafts/{id}/production": {
        "patch": operation(EDITORIAL, "ثبت مرحله، تقویم، انتشار انجام‌شده یا آمار", ref("Draft"),
                           parameters=(parameter("id", IDENTIFIER, "شناسهٔ پیش‌نویس", "path"),), body=ref("ProductionInput"), example={"action": "stage", "stage": "design"}),
    },
    "/api/editorial": {"get": operation(EDITORIAL, "صف تولید و گزارش عملکرد محتوا", ref("EditorialReport"))},
}

for action in ("analysis", "drafts"):
    PATHS[f"/api/announcements/{{id}}/{action}"]["post"]["responses"]["202"] = {
        "description": "کار پذیرفته شد و وضعیت آن با شناسهٔ کار قابل پیگیری است.",
        "content": json_content(obj({"job": ref("AIJob")}, ("job",))),
    }

for action, summary, response in (
    ("test", "تست اتصال و استخراج نمونه", "SourcePreview"),
    ("crawl", "بررسی منبع و ثبت اطلاعیه‌ها", "CrawlResult"),
    ("activate", "فعال کردن زمان‌بندی منبع", "Source"),
    ("pause", "توقف زمان‌بندی منبع", "Source"),
    ("archive", "بایگانی منبع", "Source"),
    ("restore", "بازیابی منبع از بایگانی", "Source"),
):
    PATHS[f"/api/sources/{{id}}/{action}"] = {
        "post": operation(SOURCES, summary, ref(response), parameters=(SOURCE_ID,), body=obj({}), example={}),
    }
    if action in ("test", "crawl"):
        PATHS[f"/api/sources/{{id}}/{action}"]["post"]["responses"]["202"] = {
            "description": "بررسی پذیرفته شد و در صف اجرا قرار گرفت.",
            "content": json_content(obj({"queued": BOOL}, ("queued",))),
        }

OPENAPI = {
    "openapi": "3.1.0",
    "info": {"title": "AfaghCrawler API", "version": "1.0.0", "description": "قرارداد API آفاق برای منابع، اطلاعیه‌ها و پیش‌نویس‌های GapGPT."},
    "servers": [{"url": "/"}],
    "tags": [{"name": name} for name in (SOURCES, NOTICES, DRAFTS, EDITORIAL, SETTINGS)],
    "paths": PATHS,
    "components": {"schemas": SCHEMAS},
}
