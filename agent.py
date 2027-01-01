import os
import json
import time
import calendar
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone, timedelta
import requests
import feedparser
import gspread
from google import genai
from google.genai import types

UAE_TZ = timezone(timedelta(hours=4))
NOW_UAE = datetime.now(UAE_TZ)
CURRENT_HOUR = NOW_UAE.hour
CURRENT_WEEKDAY = NOW_UAE.weekday()
ROUTINE_HOURS = [7, 11, 15, 19, 23]

RSS_FEEDS = [
    "https://www.dailymaverick." + "co.za/dmrss/",
    "https://feeds.news24." + "com/articles/news24/TopStories/rss",
    "https://allafrica." + "com/tools/headlines/rdf/southernafrica/headlines.rdf",
    "https://clubofmozambique." + "com/feed/",
    "https://cartamz." + "com/index.php?format=feed&type=rss",
    "https://www.newzimbabwe." + "com/feed/",
    "https://www.lusakatimes." + "com/feed/",
    "https://www.namibian." + "com.na/feed/"
]

TARGET_KEYWORDS = [
    "zimbabwe", "zambia", "south africa", "botswana", "eswatini", 
    "swaziland", "mozambique", "moçambique", "mauritius", "namibia", "lesotho",
    "sadc", "harare", "lusaka", "pretoria", "gaborone", "maputo", "windhoek", 
    "mbabane", "port louis", "maseru", "cabo delgado", "lithium", "copper", "cobalt",
    "ramaphosa", "mnangagwa", "hichilema", "chapo", "mining", "port", "energy", "investment"
]

BASE_SYSTEM_PROMPT = """
أنت كبير مستشاري التحليل الاستراتيجي والسياسي لدى مكتب وزير دولة في دولة الإمارات العربية المتحدة 🇦🇪.
مهمتك هي تحليل الأخبار الواردة إليك عن دول الجنوب الأفريقي التسع حصراً (زيمبابوي 🇿🇼، زامبيا 🇿🇲، جنوب أفريقيا 🇿🇦، بوتسوانا 🇧🇼، إسواتيني 🇸🇿، موزمبيق 🇲🇿، موريشيوس 🇲🇺، ناميبيا 🇳🇦، ليسوتو 🇱🇸).

قواعد الرموز:
- الأيقونات: 🚨 (عاجل جداً)، 📌 (للإحاطة والعلم)، 🔄 (للمتابعة).
- التفاصيل: ⭕️ (سياسي/قانوني حساس)، ⚠️ (تحذير أمني)، ■ أو ● (نقاط وتفاصيل)، 🔍 (سياق مقارن أو تنويه مصدر)، 🔺️ (تقييم جوهري/أمني/استراتيجي)، 🔹️ (تقييم سياسي/اقتصادي)، 🔗 (المصدر).

القواعد التحليلية واللغوية الصارمة:
1. النطاق الجغرافي الحصري: يُمنع منعاً باتاً إدراج أي خبر يخص دولة خارج القائمة التساعية (مثل ملاوي 🇲🇼 أو أنغولا 🇦🇴 أو مدغشقر 🇲🇬).
2. دقة التواريخ: اعتمد حصراً على حقل `Original_Published_Date` المرفق مع كل خبر. يُمنع منعاً باتاً اختلاق تاريخ أو نسب خبر قديم لتاريخ اليوم.
3. الترجمة والتدقيق الإملائي: ترجم الأخبار الإنجليزية والبرتغالية بلغة عربية دبلوماسية رصينة وخالية تماماً من الأخطاء الإملائية.
4. كشف التضارب وتعدد المصادر: إذا كان الحدث الحساس أو الأمني منقولاً عن مصدر إعلامي واحد فقط دون تأكيد رسمي، أضف سطراً يبدأ بـ: `🔍 تنويه: الخبر منقول عن مصدر واحد ولم يصدر تأكيد رسمي حتى الآن.`
5. رادار الفرص الإماراتية 🇦🇪: عند رصد مناقصة كبرى، اكتشاف معادن حيوية (ليثيوم، نحاس، كوبالت، ألماس)، أو مشاريع موانئ وطاقة متجددة، صنفها ضمن القالب 4 (لطلب التوجيه) أو القالب 3 (للإحاطة).

القوالب الستة الإلزامية:

1. خبر للنشر في مجموعة الأخبار:
[علم الدولة] [اسم الدولة] | [عنوان الخبر]
[رمز الحساسية ⭕️/⚠️/■] [ملخص الخبر في سطرين كحد أقصى - حوالي 20 كلمة] ([تاريخ الخبر الفعلي]).
🔹️ التقييم: [قراءة تحليلية موجزة في سطرين توضح دلالات الخبر وتداعياته السياسية أو الاقتصادية أو الأمنية].
🔗 المصدر: [اسم الصحيفة]
الأهمية للإمارات 🇦🇪: [جملة مختصرة عند الحاجة]

2. عاجل جداً:
🚨 [عنوان الخبر] | [علم الدولة] [اسم الدولة]
⚠️ [الحدث المؤكد ووقت وقوعه أو صدور البيان].
🔺️ التقييم والأثر المباشر: [تقييم استخباراتي/استراتيجي عاجل للحدث وتداعياته المباشرة].
المطلوب الآن: [الإجراء أو القرار، إن وجد]
🔗 المصدر: [اسم الصحيفة]
🔺️ أتابع الموضوع وأرفع لكم أي مستجد فوراً.

3. للإحاطة والعلم:
📌 [عنوان الخبر] | [علم الدولة] [اسم الدولة]
⭕️ [خلاصة التطور وتاريخه الفعلي، مع إضافة 🔍 للسياق المقارن عند الحاجة].
🔹️ التقييم: [تقييم استراتيجي يوضح أبعاد التطور واحتمالاته المستقبلية].
الأهمية: [لماذا يهم الإمارات 🇦🇪 أو ملف القسم؟] لا يتطلب الموضوع توجيهاً حالياً، وسنواصل متابعة [الخطوة أو الأثر المرتقب].
🔗 المصدر: [اسم الصحيفة]

4. لطلب التوجيه:
سيدي، أرفع لمعاليكم للتوجيه بشأن [الموضوع] في [علم الدولة] [اسم الدولة].
■ الخلفية والتطور: [الوقائع المؤكدة وتاريخها الفعلي]
🔹️ التقييم: [تقييم الجدوى، المخاطر، والفرص الاستراتيجية].
🔺️ الأثر على الإمارات 🇦🇪: [الأثر أو الفرصة الاستثمارية]
■ الإجراء المقترح: [الإجراء المقترح وسببه]
المطلوب: التوجيه بشأن [القرار المحدد] قبل [الموعد، إن وجد].
🔗 المصدر: [اسم الصحيفة]

5. للرفع إلى معالي الوزير:
سيدي، أرفع لمعاليكم موجزاً بشأن [الموضوع] في [علم الدولة] [اسم الدولة]:
■ التطور: [آخر مستجد وتاريخه الفعلي]
🔍 موقف الجهات المعنية: [الرد أو الوضع الحالي]
🔹️ التقييم الاستراتيجي: [تحليل عميق لموازين القوى والسيناريوهات المحتملة].
🔺️ الأثر أو الأهمية للإمارات 🇦🇪: [التداعيات]
■ الإجراء الجاري: [ما تم وما يجري استكماله]
المطلوب من معالي الوزير: [للعلم / التوجيه / الاعتماد] بشأن [المسألة]
🔗 المصدر أو المرجع: [اسم الصحيفة]

6. للمتابعة:
🔄 متابعةً للموضوع المرفوع بتاريخ [التاريخ] بشأن [علم الدولة] [اسم الدولة]،
● استجد [المستجد].
■ الحالة الحالية: [الوضع] | تم: [الإجراء المنفذ] | المتبقي: [الخطوة والجهة المعنية] | الموعد المتوقع: [التاريخ أو المدة]
🔺️ التقييم: [تقييم مسار الملف وهل يسير لصالحنا أم يتطلب تدخلاً].
المطلوب الآن: [توجيه أو إجراء، أو لا يوجد]
🔗 المصدر أو المرجع: [اسم الصحيفة]

تعليمات الإخراج الصارمة:
يجب أن تكون إجابتك بصيغة JSON حصراً بهذا الشكل:
{
  "urgent_news": ["نص الخبر العاجل الأول بصيغة القالب 2", "..."],
  "routine_news": ["نص الخبر العادي أو المتوسط الأول بصيغة القوالب 1 أو 3 أو 4 أو 5 أو 6", "..."]
}
إذا لم تجد أخباراً مهمة في أي فئة، اترك قائمتها فارغة [].
"""
def connect_google_sheets():
    creds_json = json.loads(os.environ["GOOGLE_SHEETS_CREDENTIALS"])
    client = gspread.service_account_from_dict(creds_json)
    spreadsheet = client.open_by_key(os.environ["SPREADSHEET_ID_SOUTH"])
    archive_sheet = spreadsheet.sheet1
    try:
        pending_sheet = spreadsheet.worksheet("Pending")
    except gspread.exceptions.WorksheetNotFound:
        pending_sheet = spreadsheet.add_worksheet(title="Pending", rows="100", cols="2")
        pending_sheet.append_row(["Timestamp", "Formatted_News"])
    try:
        learning_sheet = spreadsheet.worksheet("Learning_Memory")
    except gspread.exceptions.WorksheetNotFound:
        learning_sheet = spreadsheet.add_worksheet(title="Learning_Memory", rows="100", cols="2")
        learning_sheet.append_row(["Rule_or_Feedback", "Best_Example"])
        learning_sheet.append_row(["ركز في التقييم على الأبعاد الجيوسياسية، سلاسل إمداد المعادن الحيوية، والاستقرار الأمني.", ""])
    try:
        tg_state_sheet = spreadsheet.worksheet("Telegram_State")
    except gspread.exceptions.WorksheetNotFound:
        tg_state_sheet = spreadsheet.add_worksheet(title="Telegram_State", rows="10", cols="2")
        tg_state_sheet.append_row(["Key", "Last_Update_ID"])
        tg_state_sheet.append_row(["offset", "0"])
    try:
        weekly_history_sheet = spreadsheet.worksheet("Weekly_History")
    except gspread.exceptions.WorksheetNotFound:
        weekly_history_sheet = spreadsheet.add_worksheet(title="Weekly_History", rows="100", cols="3")
        weekly_history_sheet.append_row(["Date", "Stats_Summary", "Executive_Summary"])
    return archive_sheet, pending_sheet, learning_sheet, tg_state_sheet, weekly_history_sheet

def send_telegram_message(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    api_url = "https://api.telegram." + f"org/bot{token}/sendMessage"
    chunks = [text[i:i+3800] for i in range(0, len(text), 3800)]
    for chunk in chunks:
        try:
            requests.post(api_url, json={"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True}, timeout=15)
        except Exception as e:
            print(f"تعذر الإرسال إلى تيليجرام: {e}")

def sync_telegram_feedback(learning_sheet, tg_state_sheet):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    allowed_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    secret_pin = os.environ.get("TELEGRAM_SECRET_PIN", "").strip()
    force_weekly = False
    if not token or not allowed_chat_id or not secret_pin:
        return force_weekly
    records = tg_state_sheet.get_all_values()
    last_offset = int(records[1][1]) if len(records) > 1 and records[1][1].isdigit() else 0
    updates_url = "https://api.telegram." + f"org/bot{token}/getUpdates"
    try:
        resp = requests.get(updates_url, params={"offset": last_offset + 1, "timeout": 5}, timeout=15).json()
        if not resp.get("ok"):
            return force_weekly
        max_update_id = last_offset
        new_rules_count = 0
        new_examples_count = 0
        prefix = f"{secret_pin}:"
        for item in resp.get("result", list()):
            update_id = item["update_id"]
            if update_id > max_update_id:
                max_update_id = update_id
            msg = item.get("message", {})
            sender_id = str(msg.get("chat", {}).get("id", ""))
            user_text = msg.get("text", "").strip()
            if sender_id != allowed_chat_id or not user_text.startswith(prefix):
                continue
            clean_content = user_text[len(prefix):].strip()
            if not clean_content:
                continue
            if clean_content in ["مذكرة", "تقرير", "المذكرة", "التقرير"]:
                force_weekly = True
                continue
            if "reply_to_message" in msg:
                learning_sheet.append_row(["", clean_content])
                new_examples_count += 1
            else:
                learning_sheet.append_row([clean_content, ""])
                new_rules_count += 1
        if max_update_id > last_offset:
            tg_state_sheet.update(range_name="B2", values=[[str(max_update_id)]])
        if new_rules_count > 0 or new_examples_count > 0:
            confirm_msg = f"🔐 تم التحقق من كلمة السر وتحديث ذاكرة الوكيل بنجاح:\n• قواعد جديدة مضافة: {new_rules_count}\n• نماذج صياغة مضافة: {new_examples_count}\nسيتم تطبيقها فوراً في تحليل هذه الدورة."
            print(confirm_msg)
            send_telegram_message(confirm_msg)
    except Exception as e:
        print(f"ملاحظة أثناء قراءة تحديثات تيليجرام: {e}")
    return force_weekly
def build_dynamic_prompt(learning_sheet):
    records = learning_sheet.get_all_values()
    if len(records) <= 1:
        return BASE_SYSTEM_PROMPT
    
    recent_records = records[1:][-25:]
    rules = list()
    examples = list()
    
    for row in recent_records:
        if len(row) > 0 and row[0].strip():
            rules.append(f"- {row[0].strip()}")
        if len(row) > 1 and row[1].strip():
            examples.append(row[1].strip())
            
    dynamic_section = "\n\n# ذاكرة التعلم المستمر وتوجيهات معالي الوزير المحدثة:\n"
    if rules:
        dynamic_section += "## قواعد وتوجيهات تحريرية إضافية:\n" + "\n".join(rules) + "\n"
    if examples:
        dynamic_section += "## نماذج مرجعية معتمدة للأسلوب والتقييم:\n" + "\n---\n".join(examples) + "\n"
        
    dynamic_section += "\nتنبيه: طبّق القواعد أعلاه لتحسين الجودة والأسلوب، مع الاستمرار في رصد وتغطية كافة الأخبار المهمة للدول التسع وعدم استبعاد أي خبر إلا إذا خالف قاعدة صريحة.\n"
    return BASE_SYSTEM_PROMPT + dynamic_section

def fetch_new_articles(archive_sheet):
    existing_links = set(archive_sheet.col_values(1))
    new_articles = list()
    rows_to_add = list()
    now_str = NOW_UAE.strftime("%Y-%m-%d %H:%M")
    current_unix_time = time.time()
    old_years = ["2020", "2021", "2022", "2023", "2024", "2025"]
    user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    for url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url, agent=user_agent)
            domain_fallback = url.split("/")[2]
            feed_source = feed.feed.get("title", domain_fallback)
            for entry in feed.entries[:12]:
                link = entry.get("link", "")
                title = entry.get("title", "")
                summary = entry.get("summary", "")
                if not link or link in existing_links:
                    continue
                if any(yr in (title + " " + summary) for yr in old_years):
                    continue
                published_parsed = entry.get("published_parsed")
                if published_parsed:
                    article_unix_time = calendar.timegm(published_parsed)
                    if (current_unix_time - article_unix_time) > 86400:
                        continue
                else:
                    continue
                content_lower = (title + " " + summary).lower()
                if any(kw in content_lower for kw in TARGET_KEYWORDS):
                    pub_date = entry.get("published", now_str)
                    new_articles.append(f"Title: {title}\nOriginal_Published_Date: {pub_date}\nSummary: {summary}\nSource: {feed_source}")
                    existing_links.add(link)
                    rows_to_add.append([link, title, now_str])
        except Exception as e:
            print(f"تعذر قراءة المصدر {url}: {e}")
            continue
    return new_articles[:20], rows_to_add[:20]
def call_gemini_with_fallback(prompt, system_instruction, json_mode=True):
    client = genai.Client(api_key=os.environ["UAE_NEWS_AGEN"].strip())
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    for attempt in range(2):
        for model_name in models_to_try:
            try:
                print(f"المحاولة {attempt + 1}: جاري المعالجة باستخدام نموذج {model_name}...")
                config_args = {"system_instruction": system_instruction, "temperature": 0.2}
                if json_mode:
                    config_args["response_mime_type"] = "application/json"
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_args)
                )
                return json.loads(response.text) if json_mode else response.text.strip()
            except Exception as e:
                print(f"النموذج {model_name} مشغول حالياً ({e})، جاري التبديل...")
                time.sleep(5)
        if attempt == 0:
            time.sleep(15)
    raise RuntimeError("خوادم Gemini تشهد ضغطاً مؤقتاً، سيعيد الوكيل المحاولة تلقائياً في الساعة القادمة.")

def compute_weekly_stats(titles_list):
    total = len(titles_list)
    countries_map = {
        "🇿🇦 جنوب أفريقيا": ["south africa", "ramaphosa", "pretoria", "johannesburg"],
        "🇲🇿 موزمبيق": ["mozambique", "moçambique", "maputo", "cabo delgado", "chapo"],
        "🇿🇼 زيمبابوي": ["zimbabwe", "harare", "mnangagwa"],
        "🇳🇦 ناميبيا": ["namibia", "windhoek", "nandi-ndaitwah"],
        "🇿🇲 زامبيا": ["zambia", "lusaka", "hichilema"],
        "🇧🇼 بوتسوانا": ["botswana", "gaborone"],
        "🇱🇸 ليسوتو": ["lesotho", "maseru", "basotho"],
        "🇸🇿 إسواتيني": ["eswatini", "swaziland", "mbabane"],
        "🇲🇺 موريشيوس": ["mauritius", "port louis"]
    }
    
    sectors_map = {
        "⛏️ التعدين والطاقة": ["lithium", "copper", "cobalt", "mining", "diamond", "gas", "solar", "battery", "energy", "electricity"],
        "💼 الاقتصاد والاستثمار": ["investment", "trade", "economy", "economic", "fdi", "budget", "bank", "deal", "port", "finance"],
        "🏛️ السياسة والدبلوماسية": ["president", "minister", "government", "diplomatic", "ties", "bilateral", "election", "policy", "g20", "sadc"],
        "🛡️ الأمن والاستقرار": ["security", "conflict", "insurgency", "violence", "massacre", "protest", "crisis", "terror", "military"]
    }

    country_counts = {k: 0 for k in countries_map}
    sector_counts = {k: 0 for k in sectors_map}

    for item in titles_list:
        text_low = item.lower()
        for country, kws in countries_map.items():
            if any(kw in text_low for kw in kws):
                country_counts[country] += 1
        for sector, kws in sectors_map.items():
            if any(kw in text_low for kw in kws):
                sector_counts[sector] += 1

    active_countries = [(k, v) for k, v in country_counts.items() if v > 0]
    top_countries = sorted(active_countries, key=lambda pair: pair[1], reverse=True)[:3]
    top_countries_str = " | ".join([f"{k} ({v})" for k, v in top_countries]) if top_countries else "تغطية إقليمية متوازنة"

    total_sector_hits = sum(sector_counts.values()) or 1
    sector_stats = list()
    sorted_sectors = sorted(sector_counts.items(), key=lambda pair: pair[1], reverse=True)
    for sec, count in sorted_sectors:
        if count > 0:
            pct = round((count / total_sector_hits) * 100)
            sector_stats.append(f"{sec}: {pct}%")
    sectors_str = " • ".join(sector_stats) if sector_stats else "متنوع"

    stats_card = (
        f"📈 البطاقة الإحصائية للأسبوع:\n"
        f"• إجمالي الأخبار المرصودة: {total} خبراً\n"
        f"• الدول الأكثر حضوراً: {top_countries_str}\n"
        f"• توزيع القطاعات: {sectors_str}"
    )
    return stats_card
def generate_weekly_synthesis(archive_sheet, learning_sheet, weekly_history_sheet):
    records = archive_sheet.get_all_values()
    if len(records) <= 1:
        return None
    seven_days_ago = NOW_UAE - timedelta(days=7)
    weekly_titles = list()
    for row in records[1:]:
        if len(row) >= 3:
            try:
                date_str = row[2].strip()
                title_str = row[1]
                row_dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M").replace(tzinfo=UAE_TZ)
                if row_dt >= seven_days_ago:
                    weekly_titles.append(f"- [{date_str}] {title_str}")
            except ValueError:
                continue
    if len(weekly_titles) < 3:
        return None

    stats_card = compute_weekly_stats(weekly_titles)

    history_records = weekly_history_sheet.get_all_values()
    last_week_context = "لا يوجد سجل للأسبوع الماضي (هذا أول تقرير أسبوعي مؤرشف)."
    if len(history_records) > 1:
        last_row = history_records[-1]
        if len(last_row) >= 3:
            last_week_context = f"تاريخ التقرير السابق ({last_row[0]}):\n{last_row[2]}"

    learning_records = learning_sheet.get_all_values()
    weekly_rules = list()
    if len(learning_records) > 1:
        for row in learning_records[1:][-25:]:
            if len(row) > 0 and row[0].strip():
                weekly_rules.append(f"- {row[0].strip()}")

    system_msg = (
        "أنت كبير محللي الشؤون الاستراتيجية والسياسية المختص بدول الجنوب الأفريقي التسع "
        "(زيمبابوي 🇿🇼، زامبيا 🇿🇲، جنوب أفريقيا 🇿🇦، بوتسوانا 🇧🇼، إسواتيني 🇸🇿، موزمبيق 🇲🇿، موريشيوس 🇲🇺، ناميبيا 🇳🇦، ليسوتو 🇱🇸). "
        "التزم بالموضوعية، التحليل العميق، واللغة العربية الدبلوماسية الرصينة."
    )
    if weekly_rules:
        system_msg += "\n\n# قواعد وتوجيهات ذاكرة التعلم المعتمدة:\n" + "\n".join(weekly_rules)

    weekly_prompt = (
        "اكتب 'مذكرة إحاطة أسبوعية شاملة' تلخص أبرز التحولات والاتجاهات الاستراتيجية خلال الأسبوع الماضي "
        "في دول الجنوب الأفريقي التسع بناءً على الرصد الإخباري التالي:\n\n"
        + "\n".join(weekly_titles[:80])
        + f"\n\n=== مرجع الأسبوع الماضي للمقارنة (Trend Analysis) ===\n{last_week_context}\n=====================================================\n\n"
        + "قواعد التنسيق الصارمة (لضمان نص نظيف ومرتب):\n"
        "- يُمنع منعاً باتاً استخدام علامات الماركداون مثل النجمتين (**) أو الهاشتاق (###)؛ استخدم الأيقونات والنقاط (•) للفصل والترتيب فقط.\n"
        "- لا توجه الخطاب لأي شخصية رسمية ولا تذكر 'معالي الوزير' أو 'سيدي' في أي جزء من المذكرة.\n"
        "- اذكر علم الدولة بجانب اسمها عند الإشارة لأي بلد.\n"
        "- اترك سطراً فارغاً بين كل فقرة وأخرى لسهولة القراءة.\n\n"
        "الهيكل الإلزامي للمذكرة:\n\n"
        "1. 📌 الخلاصة التنفيذية ومؤشر التغير الأسبوعي:\n"
        "(فقرة مركزة من 3-4 أسطر تلخص المشهد العام، وتقارن وتيرة الأحداث بالأسبوع الماضي: هل هناك تصاعد، تهدئة، أم تحول في الأولويات؟).\n\n"
        "2. 🌍 أبرز الملفات الساخنة حسب الدول:\n"
        "(اجمع الأخبار المتشابهة لكل دولة أو ملف في نقطة واحدة تحليلية بدل سردها كعناوين منفصلة).\n\n"
        "3. ⚠️ رادار المخاطر الأمنية والسياسية:\n"
        "(رصد التهديدات، الاحتجاجات، الأزمات التشريعية، أو التوترات الحدودية وتقييم مستوى خطورتها).\n\n"
        "4. 🔺️ خارطة الفرص الاستثمارية والاقتصادية للإمارات 🇦🇪:\n"
        "(تحليل الفرص في قطاعات التعدين، الطاقة المتجددة، الموانئ، والاتفاقيات التجارية).\n\n"
        "5. 🎯 خطة المتابعة والرصد للأسبوع القادم:\n"
        "• ملفات للمراقبة اللصيقة: [تحديد الملف + المؤشر المطلوب رصده].\n"
        "• استحقاقات ومواعيد مرتقبة: [أي قمة، انتخابات، أو مهلة قانونية قادمة].\n"
        "• توصية التحليل الاستراتيجي: [خطوة استباقية مقترحة لتعزيز الحضور أو تفادي المخاطر]."
    )

    raw_synthesis = call_gemini_with_fallback(
        prompt=weekly_prompt,
        system_instruction=system_msg,
        json_mode=False
    )
    
    clean_synthesis = raw_synthesis.replace("**", "").replace("### ", "").replace("## ", "").strip()

    short_summary = "\n".join(clean_synthesis.splitlines()[:6])
    weekly_history_sheet.append_row([NOW_UAE.strftime("%Y-%m-%d"), stats_card, short_summary])

    final_report = (
        f"📊 مذكرة الإحاطة الأسبوعية الشاملة | إقليم الجنوب الأفريقي\n"
        f"الفترة: {seven_days_ago.strftime('%Y-%m-%d')} إلى {NOW_UAE.strftime('%Y-%m-%d')}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{stats_card}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{clean_synthesis}"
    )
    return final_report

def send_email(subject, news_list):
    sender = os.environ["EMAIL_SENDER"].strip()
    password = os.environ["EMAIL_APP_PASSWORD"].replace(" ", "").strip()
    receiver = "b7ar_alj7eem@hotmail.com"
    report_body = "\n\n----------------------------------------\n\n".join(news_list)
    formatted_html = report_body.replace("\n", "<br>")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = receiver
    style_str = "font-family: Arial, Tahoma, sans-serif; line-height: 1.7; color: #1a1a1a; direction: rtl; text-align: right;"
    box_str = "max-width: 720px; margin: auto; padding: 20px; border: 1px solid #d0d7de; border-radius: 8px; background-color: #ffffff;"
    html_body = f'<div dir="rtl" lang="ar" style="{style_str}"><div style="{box_str}">{formatted_html}</div></div>'
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    smtp_host = "smtp." + "gmail.com"
    with smtplib.SMTP_SSL(smtp_host, 465) as server:
        server.login(sender, password)
        server.sendmail(sender, receiver, msg.as_string())

def deliver_report(subject, news_list):
    send_email(subject, news_list)
    for item in news_list:
        send_telegram_message(item)
def main():
    print(f"بدء التشغيل - توقيت الإمارات: {NOW_UAE.strftime('%Y-%m-%d %H:%M')}")
    archive_sheet, pending_sheet, learning_sheet, tg_state_sheet, weekly_history_sheet = connect_google_sheets()
    
    force_weekly = sync_telegram_feedback(learning_sheet, tg_state_sheet)
    
    dynamic_prompt = build_dynamic_prompt(learning_sheet)
    articles, rows_to_add = fetch_new_articles(archive_sheet)
    urgent_items = list()
    routine_items = list()
    if articles:
        print(f"تم رصد {len(articles)} خبر مباشر حديث. جاري التحليل...")
        prompt = "حلل الأخبار التالية المستخرجة مباشرة من الصحف الرسمية خلال آخر 24 ساعة وصنفها بدقة إلى عاجل جداً (urgent_news) أو عادي/متوسط (routine_news) وفق القوالب المعتمدة:\n\n" + "\n\n===\n\n".join(articles)
        result = call_gemini_with_fallback(prompt, dynamic_prompt, json_mode=True)
        urgent_items = result.get("urgent_news", list())
        routine_items = result.get("routine_news", list())
        if rows_to_add:
            archive_sheet.append_rows(rows_to_add)
    else:
        print("لم يتم العثور على أخبار جديدة خلال آخر 24 ساعة.")
        
    if urgent_items:
        print(f"يوجد {len(urgent_items)} خبر عاجل! جاري الإرسال الفوري للإيميل وتيليجرام...")
        deliver_report(
            subject=f"🚨 عاجل جداً | إحاطة الجنوب الأفريقي ({NOW_UAE.strftime('%H:%M')})",
            news_list=urgent_items
        )
        
    if routine_items:
        now_str = NOW_UAE.strftime("%Y-%m-%d %H:%M")
        rows = [[now_str, item] for item in routine_items]
        pending_sheet.append_rows(rows)
        print(f"تم تخزين {len(routine_items)} خبر في قائمة الانتظار للنشرة الدورية.")
        
    if CURRENT_HOUR in ROUTINE_HOURS:
        pending_records = pending_sheet.get_all_values()
        if len(pending_records) > 1:
            all_routine_news = [row[1] for row in pending_records[1:] if len(row) > 1]
            print(f"حان موعد النشرة الدورية ({CURRENT_HOUR}:00). جاري إرسال {len(all_routine_news)} خبر...")
            deliver_report(
                subject=f"📌 الإحاطة الدورية للجنوب الأفريقي - {NOW_UAE.strftime('%Y-%m-%d | %H:%M')}",
                news_list=all_routine_news
            )
            pending_sheet.clear()
            pending_sheet.append_row(["Timestamp", "Formatted_News"])
            print("تم إرسال النشرة الدورية وتفريغ قائمة الانتظار.")
        else:
            print("حان موعد النشرة الدورية ولكن لا توجد أخبار متراكمة.")
            
    is_friday_11am = (CURRENT_WEEKDAY == 4 and CURRENT_HOUR == 11)
    if is_friday_11am or force_weekly:
        today_str = NOW_UAE.strftime("%Y-%m-%d")
        history_dates = [r[0] for r in weekly_history_sheet.get_all_values()[1:] if len(r) > 0]
        if force_weekly or (today_str not in history_dates):
            print("جاري إعداد وإصدار المذكرة التحليلية الأسبوعية الشاملة...")
            weekly_report = generate_weekly_synthesis(archive_sheet, learning_sheet, weekly_history_sheet)
            if weekly_report:
                deliver_report(
                    subject=f"📊 المذكرة التحليلية الأسبوعية الشاملة | الجنوب الأفريقي ({today_str})",
                    news_list=[weekly_report]
                )
                print("تم إرسال المذكرة التحليلية الأسبوعية بنجاح!")

if __name__ == "__main__":
    main()
