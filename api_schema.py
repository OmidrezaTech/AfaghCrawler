"""OpenAPI contract for Afagh's local HTTP endpoints."""

from gapgpt import DEFAULT_MODEL, FORMATS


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
    "interval": {**INTEGER, "minimum": 10, "maximum": 10080, "default": 60, "description": "فاصلهٔ بررسی به دقیقه"},
}
NOTICE_VERSION = {**IDENTIFIER, "maximum": 1_000_000}
DRAFT_STATUS = choices("draft", "approved", "rejected")
MODEL = {**TEXT, "maxLength": 140, "default": DEFAULT_MODEL}
KEY = {**TEXT, "format": "password", "maxLength": 512, "writeOnly": True, "description": "کلید GapGPT اختیاری است. ارسال مقدار تازه، کلید این نشست را جایگزین می‌کند."}

SCHEMAS = {
    "Error": obj({"error": TEXT}, ("error",)),
    "Settings": obj({"has_key": BOOL, "model": MODEL, "base": URL, "automatic": BOOL}),
    "SettingsUpdate": obj({
        "key": KEY, "model": MODEL, "automatic": {**BOOL, "default": False},
        "clear": {**BOOL, "default": False, "description": "پاک کردن کلید نشست"},
    }),
    "ConnectionTest": obj({
        "key": {**KEY, "description": "کلید اختیاری برای آزمون همین درخواست"}, "model": MODEL,
        "generate": {**BOOL, "default": False, "description": "ارسال یک پیام کوتاه به مدل که ممکن است هزینه داشته باشد."},
    }),
    "ConnectionResult": obj({"models": array(TEXT), "model_found": BOOL, "generation_checked": BOOL}),
    "SourceInput": obj(SOURCE_INPUT, ("name", "url")),
    "Source": obj({
        **SOURCE_INPUT, "id": IDENTIFIER, "status": choices("pending", "active", "paused", "archived"),
        "tested": {**INTEGER, "enum": [0, 1]}, "running": BOOL, "notice_count": INTEGER,
        "next_run": TIMESTAMP, "retry_until": TIMESTAMP, "last_check": nullable(TIMESTAMP),
        "last_success": nullable(TIMESTAMP), "updated": TIMESTAMP, "error": nullable(TEXT),
        "preview": nullable({**TEXT, "description": "نمونهٔ تست به‌صورت متن JSON"}),
    }),
    "SourcePreview": obj({"title": TEXT, "url": URL, "excerpt": TEXT, "published": TEXT, "robots": TEXT}),
    "CrawlResult": obj({"added": INTEGER, "changed": INTEGER, "found": INTEGER, "warning": nullable(TEXT)}),
    "NoticeSummary": obj({
        "id": IDENTIFIER, "url": URL, "source_id": IDENTIFIER, "source": TEXT, "category": TEXT,
        "is_read": {**INTEGER, "enum": [0, 1]}, "current_version": NOTICE_VERSION,
        "title": TEXT, "excerpt": TEXT, "published": TEXT, "captured": TIMESTAMP, "ai_state": ANALYSIS_STATE,
    }),
    "NoticeList": obj({
        "items": array(ref("NoticeSummary")), "total": INTEGER, "page": INTEGER,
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
        "version": NOTICE_VERSION, "title": TEXT, "text": TEXT, "published": TEXT, "captured": TIMESTAMP,
        "attachments": array(obj({"name": TEXT, "url": URL})), "evidence": array(obj({"page": IDENTIFIER, "text": TEXT})),
        "analysis": nullable(ref("Analysis")), "ai_state": ANALYSIS_STATE, "ai_error": nullable(TEXT), "model": nullable(TEXT),
        "versions": array(obj({"version": NOTICE_VERSION, "title": TEXT, "captured": TIMESTAMP})), "drafts": array(ref("Draft")),
    }),
    "Draft": obj({
        "id": IDENTIFIER, "announcement_id": IDENTIFIER, "version": NOTICE_VERSION, "format": choices(*FORMATS),
        "body": TEXT, "model": TEXT, "status": choices(*DRAFT_STATUS["enum"], "stale"), "updated": TIMESTAMP,
    }),
    "DraftInput": obj({"version": NOTICE_VERSION, "format": choices(*FORMATS)}, ("format",)),
    "DraftUpdate": obj({"body": {**TEXT, "maxLength": 16000}, "status": DRAFT_STATUS}, ("body", "status")),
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


SETTINGS = "تنظیمات GapGPT"
SOURCES = "منابع"
NOTICES = "اطلاعیه‌ها"
DRAFTS = "پیش‌نویس‌ها"
SOURCE_ID = parameter("id", IDENTIFIER, "شناسهٔ منبع", "path")
NOTICE_ID = parameter("id", IDENTIFIER, "شناسهٔ اطلاعیه", "path")
SOURCE_EXAMPLE = {"name": "منبع نمونه", "url": "https://example.org/news", "method": "auto", "interval": 60}

PATHS = {
    "/api/settings": {
        "get": operation(SETTINGS, "خواندن تنظیمات جاری", ref("Settings")),
        "post": operation(SETTINGS, "ذخیرهٔ تنظیمات GapGPT", ref("Settings"), body=ref("SettingsUpdate"), example={"model": DEFAULT_MODEL, "automatic": False}),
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
            parameter("category", TEXT, "دسته‌بندی منبع"),
            parameter("status", choices("new", "read", "revised"), "وضعیت اطلاعیه"),
            parameter("ai", ANALYSIS_STATE, "وضعیت تحلیل"),
            parameter("from", {**TEXT, "format": "date"}, "تاریخ میلادی آغاز بازهٔ دریافت"),
            parameter("to", {**TEXT, "format": "date"}, "تاریخ میلادی پایان بازهٔ دریافت"),
            parameter("sort", choices("old"), "برای ترتیب صعودی، old را بفرستید."),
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
        "post": operation(NOTICES, "تحلیل مستند با GapGPT", ref("Notice"), parameters=(NOTICE_ID,), body=obj({"version": NOTICE_VERSION, "force": BOOL}), example={}, description="تحلیل تازه ممکن است از اعتبار API استفاده کند."),
    },
    "/api/announcements/{id}/drafts": {
        "post": operation(DRAFTS, "تولید پیش‌نویس برای نسخهٔ جاری", ref("Draft"), status=201, parameters=(NOTICE_ID,), body=ref("DraftInput"), example={"format": "telegram"}, description="این عملیات یک درخواست متنی به GapGPT می‌فرستد."),
    },
    "/api/drafts/{id}": {
        "patch": operation(DRAFTS, "ویرایش یا تأیید پیش‌نویس", ref("Draft"), parameters=(parameter("id", IDENTIFIER, "شناسهٔ پیش‌نویس", "path"),), body=ref("DraftUpdate"), example={"body": "متن بازبینی‌شده", "status": "approved"}),
    },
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

OPENAPI = {
    "openapi": "3.1.0",
    "info": {"title": "AfaghCrawler API", "version": "1.0.0", "description": "قرارداد API آفاق برای منابع، اطلاعیه‌ها و پیش‌نویس‌های GapGPT."},
    "servers": [{"url": "/"}],
    "tags": [{"name": name} for name in (SOURCES, NOTICES, DRAFTS, SETTINGS)],
    "paths": PATHS,
    "components": {"schemas": SCHEMAS},
}
