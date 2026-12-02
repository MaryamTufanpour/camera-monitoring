# راهنمای سریع تست دو ویدیوی جدید با Docker

**AI Camera Monitoring — دو دوربین، CPU، YOLOv8n**

### ۱. آماده‌سازی و اجرای پروژه
از پوشه اصلی پروژه اجرا کن. نام و مسیر دو ویدیوی MP4 را مطابق فایل‌های خودت تغییر بده؛ `cp -i` برای جایگزینی تأیید می‌گیرد.

```bash
docker compose down
mkdir -p data/videos reports
cp -i ~/Downloads/video1.mp4 data/videos/camera_001.mp4
cp -i ~/Downloads/video2.mp4 data/videos/camera_002.mp4
CONFIG_FILE=config/config.cpu.yaml docker compose up --build -d pipeline
docker compose ps -a
docker compose logs -f pipeline
```

Kafka، MediaMTX، publisher1، publisher2 و pipeline باید فعال باشند؛ `prepare` و `kafka-init` با `Exited (0)` تمام شوند. خروج از نمایش لاگ با `Ctrl+C` کانتینرها را متوقف نمی‌کند. اگر Imageها آماده‌اند، `--build` لازم نیست.

### ۲. مشاهده استریم، Kafka و تصاویر خروجی
در ترمینال دیگری، از همان پوشه پروژه اجرا کن (برای خروج از پخش/Consumer از `q` یا `Ctrl+C` استفاده کن).

```bash
# RTSP (هر دستور در ترمینال جدا، در صورت نصب ffplay)
ffplay -rtsp_transport tcp rtsp://localhost:8554/camera_001
ffplay -rtsp_transport tcp rtsp://localhost:8554/camera_002
# Kafka: فهرست Topicها و مشاهده ۱۰ پیام جدید
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --list
docker compose exec pipeline python -m scripts.consume_messages --topic both --limit 10
# تصاویر ذخیره‌شده (تصاویر اجراهای قبلی هم ممکن است موجود باشند)
xdg-open outputs/frames/
```
آدرس Kafka داخل Docker: `kafka:9092`؛ روی میزبان: `localhost:29092`. برای مشاهده یک Topic، `both` را با `detections` یا `camera-status` عوض کن. `--from-beginning` پیام‌های قدیمی موجود را هم می‌خواند.

### ۳. تست یکپارچگی و Benchmark ده‌دقیقه‌ای
```bash
docker compose exec pipeline python -m scripts.check_live \
  --config config/config.cpu.yaml --expect camera_001 camera_002 --positive --timeout 90
docker compose stop pipeline
RUN="outputs/benchmarks/$(date -u +%Y%m%dT%H%M%SZ)"
docker compose run --rm --no-deps pipeline python -m scripts.benchmark \
  --config config/config.cpu.yaml --duration 600 --cameras 2 --output "$RUN"
```
اگر وجود Detection مورد انتظار نیست، `--positive` را حذف کن. Benchmark را فقط پس از موفقیت تست آغاز کن؛ سرویس‌های دیگر باید فعال بمانند. **قبل از پایان طبیعی ۶۰۰ ثانیه Ctrl+C نزن.**

### ۴. تولید گزارش و مشاهده نتایج
در همان ترمینال مرحله قبل:
```bash
python3 -m scripts.render_reports benchmark "$RUN/summary.json" "$RUN/performance_report.md"
grep -E 'duration_s|completed_requested_duration|peak_active_cameras' "$RUN/summary.json"
xdg-open "$RUN"
# پس از بررسی گزارش و افزودن تحلیل، در صورت نیاز آن را به reports کپی کن:
cp -i "$RUN/performance_report.md" reports/performance_report.md
# پایان کار
docker compose down
```

**کنترل گزارش:** `summary.json` نتایج تجمیعی و `raw.jsonl` داده‌های خام است. مدت حدود ۶۰۰ ثانیه، `completed_requested_duration: true`، فعالیت هر دو دوربین، FPS، Median/P95، RAM/GPU، Dropped Frames و خطاهای Kafka را بررسی کن. تحلیل گلوگاه و محدودیت‌ها را به گزارش اضافه کن. GPU در حالت CPU برابر `null` است؛ تأخیر از ورود فریم Decodeشده تا ACK موفق Kafka است. اجرای ناقص را آزمون اولیه بنام، نه Benchmark کامل. برای ارزیابی دقت مدل، گزارش جداگانه با Ground Truth لازم است. از `docker compose down -v` استفاده نکن؛ داده‌های Kafka حذف می‌شوند.
