# خزندهٔ آفاق

آفاق یک برنامهٔ محلی فارسی برای جمع‌آوری، جست‌وجو و بررسی اطلاعیه‌های عمومی است. دو صفحه دارد. در «منابع» نشانی‌ها را ثبت و زمان‌بندی می‌کنید. در «اطلاعیه‌ها» متن مرجع، پیوست‌ها، اصلاحیه‌ها و پیش‌نویس‌ها را می‌بینید.

## اجرا در ویندوز

با Python 3.10 یا جدیدتر، روی `start.cmd` دوبار کلیک کنید. برنامه مرورگر پیش‌فرض را باز می‌کند. مسیر دستی همان `python app.py` و ورود به [آفاق روی همین دستگاه](http://127.0.0.1:8060/announcements) است. تا زمانی که پنجرهٔ اجرا باز است، بررسی‌های زمان‌بندی‌شده ادامه دارند.

## اولین منبع و کلید GapGPT

1. در «منابع» نام و نشانی عمومی صفحهٔ اطلاعیه‌ها، یک اطلاعیه، خوراک RSS یا Atom، یا نقشهٔ مستقیم نشانی‌ها را وارد کنید. اگر تشخیص خودکار نتیجهٔ دلخواه را نداد، نوع منبع را دستی انتخاب کنید.
2. «تست اتصال» را بزنید و نمونهٔ متن را بررسی کنید. با «تأیید و فعال‌سازی»، نخستین بررسی زمان‌بندی می‌شود. از «بررسی اکنون» نیز می‌توانید استفاده کنید.
3. برای تحلیل یا پیش‌نویس، «تنظیمات GapGPT» را باز کنید و مقدار کلید را وارد کنید. از «تست اتصال» برای بررسی اعتبار کلید و دریافت فهرست مدل‌ها استفاده کنید. «آزمون مدل» یک درخواست کوتاه متنی می‌فرستد و ممکن است هزینه داشته باشد.
4. از جزئیات اطلاعیه، تحلیل مستند یا پیش‌نویس را بسازید. پس از تطبیق با منبع اصلی، متن را ویرایش، تأیید یا کپی کنید.

کلیدی که در رابط وارد می‌کنید تا پایان همان اجرا در حافظهٔ سرور نگه داشته می‌شود. برای بارگذاری کلید در هر اجرا، از `GAPGPT_API_KEY` در محیط یا فایل محلی `.env` بر اساس `.env.example` استفاده کنید. مدل پیش‌فرض `gapgpt-deepseek-v4.1-flash` است و در تنظیمات برنامه قابل تغییر است. [راهنمای مدل در GapGPT](https://aigap.app/platform-v2/docs/use-cases/cursor)

برای سازمان‌هایی که درگاه خدماتشان صفحهٔ ورود دارد، نشانی عمومی بخش اخبار یا خوراک رسمی را ثبت کنید. نتیجهٔ تست کنار منبع نمایش داده می‌شود. وضعیت «آمادهٔ فعال‌سازی» یعنی آفاق نمونهٔ اطلاعیه را خوانده است.

## منو و مستندات API

منوی همبرگری کنار نشان آفاق، اطلاعیه‌ها، منابع، تنظیمات GapGPT و مستندات API را باز می‌کند. در [Swagger UI](http://127.0.0.1:8060/docs)، عملیات را باز کنید و «Try it out» را بزنید تا درخواست از مرورگر به همین برنامه فرستاده شود. قرارداد کامل در [OpenAPI JSON](http://127.0.0.1:8060/openapi.json) در دسترس است.

فایل‌های Swagger UI نسخهٔ `5.35.1` و مجوزهای آن‌ها در `static/swagger` قرار دارند و به‌صورت محلی ارائه می‌شوند. [راهنمای نصب Swagger UI](https://swagger.io/docs/open-source-tools/swagger-ui/usage/installation/)

## ذخیره‌سازی و دامنهٔ نسخهٔ محلی

- داده‌ها در `data/afagh.sqlite3` می‌مانند. برای تهیهٔ کپی پشتیبان، ابتدا برنامه را ببندید و سپس پوشهٔ `data` را کپی کنید.
- اجرا روی `127.0.0.1` و برای یک کاربر روی همان دستگاه است. راه‌اندازی چندکاربره و انتشار در اینترنت نیاز به استقرار جداگانه دارد.
- جمع‌آوری منابع روشن با HTML ثابت، RSS، Atom، نقشهٔ مستقیم نشانی‌ها و PDF متنی کار می‌کند. کشف پیوندها محدود به دامنه و پیشوند مسیر انتخابی است. پیوند پیوست‌ها در جزئیات به فایل رسمی می‌رسد.
- برای استخراج متن PDF در محیطی که PyMuPDF نصب نیست، `python -m pip install pypdf` را اجرا کنید. PDF اسکن‌شده و صفحه‌ای که برای نمایش متن به JavaScript نیاز دارد به استخراج جداگانه نیاز دارند.
- تحلیل خودکار در حالت اولیه خاموش است. در صورت فعال بودن، متن عمومی نسخه‌های تازه برای تحلیل به GapGPT فرستاده می‌شود. تولید پیش‌نویس با درخواست شما انجام می‌شود و کپی متن برای انتشار دستی در دسترس است. [شرایط استفادهٔ GapGPT](https://aigap.app/rules)

فونت وزیرمتن با مجوز SIL OFL همراه برنامه است. تصویر رادار در `static/radar.png` برای آفاق با ابزار داخلی imagegen ساخته شده است.

<details>
<summary>پرامپت تولید تصویر سربرگ</summary>

> Create a wide landscape bitmap hero illustration for Afagh, a Persian dashboard which monitors public announcements. Visual: premium dark midnight-blue digital terrain with realistic illuminated turquoise radar scanning rings drawn onto fine 3D oceanic topographic contour lines, and a handful of subtle light points. Cinematic restrained professional look, near-black indigo background (#10243d), teal highlights (#5ce5cf), sophisticated delicate lines. The radar and brightest texture should sit left-of-center, fade naturally to smooth very dark navy on the right so Persian copy can be layered there. Place everything in a shallow horizontal band suitable for cropping to a 4:1 banner. No text, numbers, labels, watermarks or UI chrome. Render as one edge-to-edge atmospheric artwork.

</details>
