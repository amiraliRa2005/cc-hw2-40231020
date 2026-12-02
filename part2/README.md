# صف نوبت آزمایشگاه

فرمان‌های اجرایی این بخش از پوشهٔ `part2/` هستند. قسمت‌های اصلی با Python استاندارد و Docker اجرا می‌شوند. پورت میزبان از فایل محلی `.env` خوانده می‌شود.

```bash
cp .env.example .env
python -m pip install -r requirements-dev.txt
pytest
docker build -t lab-queue:local .
docker run --rm -d --name lab-queue-health -p 8000:8000 lab-queue:local
curl -fsS http://localhost:8000/health
docker stop lab-queue-health
```

## تک‌نمونه، Postman و ماندگاری فایل

```bash
docker compose -p hw2-single -f compose.single.yaml up -d --build
docker compose -p hw2-single -f compose.single.yaml ps
docker ps -a --filter label=com.docker.compose.project=hw2-single
docker stats --no-stream $(docker compose -p hw2-single -f compose.single.yaml ps -q app)
docker inspect --format '{{json .Mounts}}' $(docker compose -p hw2-single -f compose.single.yaml ps -q app)
```

`postman/lab-queue.postman_collection.json` را Import کنید. اگر `APP_PORT` تغییر کرده باشد، فقط `baseUrl` را تغییر دهید. به‌ترتیب health، دو یا چند join و یک next بفرستید تا اسم باقی مانده باشد.

```bash
docker compose -p hw2-single -f compose.single.yaml exec app cat /data/queue.txt
docker compose -p hw2-single -f compose.single.yaml rm -sf app
docker compose -p hw2-single -f compose.single.yaml up -d app
docker compose -p hw2-single -f compose.single.yaml exec app cat /data/queue.txt
printf '\n# Compose rebuild test\n' >> app/server.py
docker compose -p hw2-single -f compose.single.yaml up -d --build
git restore app/server.py
docker compose -p hw2-single -f compose.single.yaml down
```

## سه نمونهٔ فایل‌محور پشت Nginx

```bash
docker compose -p hw2-file up -d --build --scale app=3
docker compose -p hw2-file ps
python tools/concurrent_join.py --url http://localhost:8000 --drain
python tools/concurrent_next.py --url http://localhost:8000
docker compose -p hw2-file logs --no-log-prefix proxy | sed -n 's/.*upstream=//p' | sort | uniq -c
docker compose -p hw2-file down
```

برای نسخهٔ قبل از قفل، شناسهٔ commit را با `git log --all --oneline --grep='Scale the original unlocked queue behind nginx'` پیدا کنید و از ریشهٔ مخزن `git worktree add --detach ../hw2-unlocked SHA` بزنید. در مسیر `../hw2-unlocked/part2` یک `.env` جدا بسازید و همین آزمایش join را با نام پروژهٔ `hw2-unlocked` اجرا کنید. هر بار از یک صف خالی و آزمایشی شروع کنید. هنگام اجرای هم‌زمان دو محیط، پورت میزبان متفاوت انتخاب کنید. اگر نیاز به بزرگ‌کردن پنجرهٔ رقابت بود، فقط در worktree قدیمی پیش از نوشتن، پس از محاسبهٔ ticket، موقتاً تأخیر ۲۰ میلی‌ثانیه بگذارید و در گزارش ثبت کنید.

## Redis · بخش امتیازی

در `.env` مقدار خصوصی `REDIS_PASSWORD` را تنظیم کنید. `REDIS_HOST=db` نام سرویس در شبکهٔ داخلی است و پورت Redis به میزبان وصل نمی‌شود. پروژهٔ فایل‌محور از قبل روی همان پورت متوقف شده باشد.

```bash
docker compose -p hw2-redis -f compose.redis.yaml up -d --build --scale app=3
docker compose -p hw2-redis -f compose.redis.yaml ps
python tools/concurrent_join.py --url http://localhost:8000 --drain
python tools/concurrent_next.py --url http://localhost:8000
curl -i -sS -X POST -H 'Content-Type: application/json' --data '{"name":""}' http://localhost:8000/join

curl -fsS -X POST -H 'Content-Type: application/json' --data '{"name":"kept-A"}' http://localhost:8000/join
curl -fsS -X POST -H 'Content-Type: application/json' --data '{"name":"kept-B"}' http://localhost:8000/join
docker compose -p hw2-redis -f compose.redis.yaml exec db sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli LRANGE lab-queue 0 -1'
docker compose -p hw2-redis -f compose.redis.yaml rm -sf db
docker compose -p hw2-redis -f compose.redis.yaml up -d --wait db
docker compose -p hw2-redis -f compose.redis.yaml exec db sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli LRANGE lab-queue 0 -1'
curl -i -sS -X POST http://localhost:8000/next
curl -i -sS -X POST http://localhost:8000/next
curl -i -sS -X POST http://localhost:8000/next
```

`RPUSH` همان طول پس از درج را برمی‌گرداند. `LPOP` حذف و دریافت عضو اول را اتمیک انجام می‌دهد. AOF روی `redis-data` با `appendfsync always` درخواست‌های تأییدشده را در هر نوبت به دیسک می‌نویسد. این تنظیم یک نسخهٔ پشتیبان مستقل فراهم نمی‌کند و در صورت حذف volume یا خرابی ذخیره‌ساز، داده می‌تواند از دست برود. پس از timeout برای join یا next، همان درخواست را تکرار نکنید چون اثر احتمالی فرمان مشخص نیست.

## Prometheus · بخش امتیازی

```bash
docker compose -p hw2-redis -f compose.redis.yaml -f compose.monitor.yaml up -d --build --scale app=3
python tools/monitor_load.py --url http://localhost:8000
```

در `http://localhost:9090/targets` سه app و یک exporter را بررسی کنید. تغییر وضعیت Redis را جداگانه با `redis_up{job="db"}` ببینید.

| اندازه‌گیری | عبارت PromQL |
| --- | --- |
| نرخ درخواست | `sum(rate(http_requests_total{job="app",route!="/metrics"}[1m]))` |
| نرخ خطا به تفکیک وضعیت | `sum by (status) (rate(http_errors_total{job="app"}[1m]))` |
| میانگین تأخیر | `sum(rate(http_request_duration_seconds_sum{job="app",route!="/metrics"}[1m])) / sum(rate(http_request_duration_seconds_count{job="app",route!="/metrics"}[1m]))` |
| صدک ۹۵ | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{job="app",route!="/metrics"}[1m])))` |
| طول مشترک صف | `max(lab_queue_length{job="app"})` |
| مدت میانگین عملیات Redis | `sum by (operation) (rate(db_operation_duration_seconds_sum{job="app"}[1m])) / sum by (operation) (rate(db_operation_duration_seconds_count{job="app"}[1m]))` |
| سلامت scrape و اتصال | `up{job="db"}` و `redis_up{job="db"}` |
| حافظه و نرخ دستورها | `redis_memory_used_bytes{job="db"}` و `rate(redis_commands_processed_total{job="db"}[1m])` |

در آزمایش خرابی، با دستورهای زیر Redis را موقتاً متوقف کنید و دست‌کم دو دورهٔ scrape صبر کنید تا افت و بازگشت قابل مشاهده باشد. API در زمان قطعی برای عملیات صف پاسخ 503 می‌دهد و health همچنان سلامت فرایند HTTP را نشان می‌دهد.

```bash
docker compose -p hw2-redis -f compose.redis.yaml -f compose.monitor.yaml stop db
curl -i -sS -X POST http://localhost:8000/next
# Wait for two scrape periods and record target + Redis metrics.
docker compose -p hw2-redis -f compose.redis.yaml -f compose.monitor.yaml start --wait db
curl -i -sS -X POST -H 'Content-Type: application/json' --data '{"name":"recovery"}' http://localhost:8000/join
curl -i -sS -X POST http://localhost:8000/next
docker compose -p hw2-redis -f compose.redis.yaml -f compose.monitor.yaml down
```

## انتشار و بازگشت

در مخزن عمومی با branch اصلی `main`، در Settings → Pages گزینهٔ GitHub Actions را انتخاب کنید. بعد از نخستین اجرای موفق CI دسترسی بستهٔ GHCR مربوط به `lab-queue` را Public کنید. برای مشاهدهٔ هر دو انتشار، ابتدا commit قبل از تغییر جمله را بفرستید و تا پایان انتشار صبر کنید. سپس branch `update-pages-sentence` را بفرستید، Pull Request باز کنید و پس از موفقیت lint، test و build آن را merge کنید. پیش از بازگشت، tag و جملهٔ جدید را ثبت کنید. در Actions → Deploy a Git tag → Run workflow مقدار tag نسخهٔ اول را وارد کنید. همان URL باید جملهٔ قدیمی را با tag نسخهٔ اول نشان دهد.
