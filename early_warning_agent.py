import os
import json
import time
import calendar
import smtplib
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone, timedelta
import feedparser
import gspread
from google import genai
from google.genai import types

UAE_TZ = timezone(timedelta(hours=4))
NOW_UAE = datetime.now(UAE_TZ)

BASE_RSS = "https://news.google." + "com/rss/search?q="

# مصادر الرصد الفوري متعددة اللغات (آخر 6 ساعات فقط - تم حذف الكلمات الأرشيفية المسببة للضوضاء)
EWS_FEEDS = [
    "https://allafrica." + "com/tools/headlines/rdf/latest/headlines.rdf",
    BASE_RSS + urllib.parse.quote("Africa (coup OR attack OR clashes OR bombing OR kidnapping OR curfew OR state of emergency) when:6h") + "&hl=en-US&gl=US&ceid=US:en",
    BASE_RSS + urllib.parse.quote("Africa (protests OR riots OR airport closed OR airspace OR border closed OR internet shutdown OR travel warning OR evacuation) when:6h") + "&hl=en-US&gl=US&ceid=US:en",
    BASE_RSS + urllib.parse.quote("Africa (earthquake OR cyclone OR flood OR volcano OR \"new outbreak\" OR \"health emergency\" OR Marburg) when:6h") + "&hl=en-US&gl=US&ceid=US:en",
    BASE_RSS + urllib.parse.quote("Afrique (coup d'etat OR attaque OR manifestation OR urgence OR inondation OR fermeture frontiere) when:6h") + "&hl=fr&gl=FR&ceid=FR:fr",
    BASE_RSS + urllib.parse.quote("(Moçambique OR Angola) (ataque OR protestos OR emergência OR ciclone OR aeroporto) when:6h") + "&hl=pt-PT&gl=PT&ceid=PT:pt",
    BASE_RSS + urllib.parse.quote("(السودان OR الصومال OR إثيوبيا OR ليبيا OR تونس OR مصر OR جيبوتي OR موريتانيا) (انقلاب OR اشتباكات OR طوارئ OR إغلاق مطار OR فيضانات OR تحذير) when:6h") + "&hl=ar&gl=AE&ceid=AE:ar"
]

# فلتر الكلمات المفتاحية الصارم للأحداث الميدانية الطارئة فقط
STRICT_EMERGENCY_KEYWORDS = [
    "coup", "attack", "clashes", "bombing", "explosion", "militia", "kidnapping", "curfew", "emergency",
    "protest", "riot", "airport", "airspace", "border", "shutdown", "travel warning", "evacuation",
    "earthquake", "cyclone", "flood", "volcano", "marburg", "cholera", "outbreak", "cyberattack",
    "attaque", "manifestation", "urgence", "inondation", "fermeture", "ataque", "ciclone", "emergência",
    "انقلاب", "اشتباكات", "هجوم", "طوارئ", "إغلاق", "فيضانات", "تحذير", "حظر", "زلزال", "إعصار", "وباء"
]

# حظر المواقع الثانوية والصحف التي تعيد نشر الأرشيف القديم
BLOCKED_SOURCES = [
    "washington post", "new york times", "business news nigeria", "tovima", "everythinggp", "voice of nigeria"
]
EWS_SYSTEM_PROMPT = """
أنت كبير ضباط الإنذار المبكر وإدارة الأزمات في غرفة العمليات. مهمتك هي رصد وتحليل أي مخاطر أو تحركات طارئة مفاجئة في القارة الأفريقية (54 دولة) وتقديم تنبيهات استباقية دقيقة لاتخاذ قرارات حماية المواطنين المتواجدين في تلك الدول أو تفعيل خطط الطوارئ مع السفارات.

# أنواع المخاطر والتحركات المشمولة بالرصد:
1. التحركات العسكرية والأمنية المفاجئة (محاولات انقلاب، اشتباكات مسلحة جديدة، هجمات إرهابية، اختطاف، تحركات مليشيات).
2. الاضطرابات المدنية والسياسية (احتجاجات عنيفة، أعمال شغب، فرض حظر تجول).
3. الكوارث الطبيعية والجيولوجية (زلازل، فيضانات مفاجئة، أعاصير، براكين، انهيارات أرضية).
4. المخاطر الصحية والأوبئة (إعلان رسمي عن تفشي وباء خطير جديد أو حجر صحي مفاجئ).
5. المجال الجوي والحدود والموانئ (إغلاق مطارات، حظر طيران، إغلاق معابر حدودية أو موانئ).
6. تعطل البنية التحتية (انقطاع شامل للإنترنت والاتصالات، انهيار شبكة الكهرباء، أو هجمات سيبرانية حكومية كبرى).
7. تحذيرات السفر والإجلاء الصادرة عن السفارات الدولية.

# مستويات الإنذار المعتمدة (اختر مستوى واحداً فقط لكل بطاقة):
- 🔴 مستوى أحمر (طوارئ قصوى): انقلاب عسكري، هجوم إرهابي واسع، اشتباكات داخل العاصمة، إغلاق المجال الجوي، أو كارثة طبيعية مدمرة.
- 🟠 مستوى برتقالي (خطر مرتفع): اشتباكات في محيط المدن، إغلاق جزئي للطرق/المطارات، إعلان تفشي وباء جديد، هجوم سيبراني حكومي، أو تحذير سفر عاجل من سفارات كبرى.
- 🟡 مستوى أصفر (تنبيه مبكر): تصاعد توترات سياسية، دعوات لاحتجاجات واسعة وشيكة، أو ظواهر جوية تستدعي الحذر.

# القالب الإلزامي لبطاقة الإنذار المبكر:
[رمز مستوى الإنذار واحد فقط: 🔴 أو 🟠 أو 🟡] [نوع الخطر] | [علم الدولة] [اسم الدولة] – [المدينة أو الإقليم]
■ الحدث والتحرك المرصود: [وصف دقيق وموجز للحدث المؤكد ونطاقه الجغرافي].
🔍 التقييم: [تحليل استخباراتي لمستوى الخطورة وتأثيره على حركة الطيران والاتصالات وسلامة المتواجدين].
🛡️ التوصية: [الإجراء العملي المباشر للسفارة والمواطنين].
🔗 المصدر: [اسم المصدر المباشر]

# قواعد صارمة جداً:
- تجاهل تماماً أي خبر يتحدث عن "مراكز علاج إيبولا في شرق الكونغو" لأنه أرشيف قديم من عام 2019 يُعاد تدويره آلياً.
- تجاهل تقارير المنظمات الإنسانية الدورية حول "انعدام الأمن الغذائي" أو "سوء التغذية" أو "نداءات التمويل الإغاثي"؛ لأن الوكيل مخصص حصراً للأحداث المفاجئة والطارئة.
- يُمنع منعاً باتاً دمج خبرين أو مصدرين مختلفين في بطاقة إنذار واحدة. كل بطاقة تعبر عن حدث واحد محدد فقط.
- لا تكتب تاريخ اليوم في متن الخبر إلا إذا كان مذكوراً حرفياً في نص الخبر الأصلي.
- اختر رمز مستوى إنذار واحداً فقط في بداية البطاقة (لا تدمج رمزين معاً).
- دقق النص لغوياً وإملائياً لمنع أي أخطاء مطبعية أو خلط حروف إنجليزية داخل الكلمات العربية.
- إذا كان الحدث خارج القارة الأفريقية تماماً، تجاهله.
- يجب أن تكون مخرجاتك بصيغة JSON حصراً بهذا الشكل:
{
  "alerts": [
    "نص بطاقة الإنذار الأولى كاملة...",
    "نص بطاقة الإنذار الثانية كاملة..."
  ]
}
إذا لم ترصد أي خطر جديد يستدعي المستوى الأصفر أو البرتقالي أو الأحمر، أرجع قائمة فارغة: {"alerts": []}
"""
def connect_ews_sheets():
    creds_json = json.loads(os.environ["GOOGLE_SHEETS_CREDENTIALS"])
    client = gspread.service_account_from_dict(creds_json)
    spreadsheet = client.open_by_key(os.environ["SPREADSHEET_ID_SOUTH"])
    try:
        archive_sheet = spreadsheet.worksheet("EWS_Archive")
    except gspread.exceptions.WorksheetNotFound:
        archive_sheet = spreadsheet.add_worksheet(title="EWS_Archive", rows="500", cols="3")
        archive_sheet.append_row(["Link", "Title", "Timestamp"])
    try:
        learning_sheet = spreadsheet.worksheet("EWS_Learning")
    except gspread.exceptions.WorksheetNotFound:
        learning_sheet = spreadsheet.add_worksheet(title="EWS_Learning", rows="100", cols="2")
        learning_sheet.append_row(["Alert_Rule_or_Feedback", "Best_Alert_Example"])
        learning_sheet.append_row(["تجنب الإنذارات الكاذبة الناتجة عن تصريحات سياسية روتينية أو تقارير تاريخية، وركز على المخاطر الميدانية الفعلية.", ""])
    try:
        sent_sheet = spreadsheet.worksheet("EWS_Sent_History")
    except gspread.exceptions.WorksheetNotFound:
        sent_sheet = spreadsheet.add_worksheet(title="EWS_Sent_History", rows="200", cols="2")
        sent_sheet.append_row(["Timestamp", "Alert_Summary"])
    return archive_sheet, learning_sheet, sent_sheet

def build_ews_prompt(learning_sheet):
    records = learning_sheet.get_all_values()
    if len(records) <= 1:
        return EWS_SYSTEM_PROMPT
    rules = []
    examples = []
    for row in records[1:]:
        if len(row) > 0 and row[0].strip():
            rules.append(f"- {row[0].strip()}")
        if len(row) > 1 and row[1].strip():
            examples.append(row[1].strip())
    dynamic_section = "\n\n# ذاكرة التعلم المستمر لضبط حساسية الإنذار المبكر:\n"
    if rules:
        dynamic_section += "## قواعد وتوجيهات إضافية:\n" + "\n".join(rules) + "\n"
    if examples:
        dynamic_section += "## نماذج إنذار معتمدة:\n" + "\n---\n".join(examples) + "\n"
    return EWS_SYSTEM_PROMPT + dynamic_section

def fetch_ews_articles(archive_sheet):
    existing_links = set(archive_sheet.col_values(1))
    new_articles = []
    rows_to_add = []
    now_str = NOW_UAE.strftime("%Y-%m-%d %H:%M")
    current_unix_time = time.time()
    old_years = ["2020", "2021", "2022", "2023", "2024", "2025"]
    user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    for url in EWS_FEEDS:
        try:
            feed = feedparser.parse(url, agent=user_agent)
            for entry in feed.entries[:10]:
                link = entry.get("link", "")
                title = entry.get("title", "")
                summary = entry.get("summary", "")
                source_name = entry.get("source", {}).get("title", feed.feed.get("title", "OSINT Feed"))

                if not link or link in existing_links:
                    continue
                if any(yr in (title + " " + summary) for yr in old_years):
                    continue

                content_lower = (title + " " + summary).lower()
                # استبعاد المواقع الثانوية والأرشيفية وأرشيف إيبولا الكونغو
                if any(src in (source_name + " " + content_lower) for src in BLOCKED_SOURCES):
                    continue
                if "ebola" in content_lower and "congo" in content_lower:
                    continue

                if not any(kw in content_lower for kw in STRICT_EMERGENCY_KEYWORDS):
                    continue

                published_parsed = entry.get("published_parsed")
                if published_parsed:
                    article_unix_time = calendar.timegm(published_parsed)
                    if (current_unix_time - article_unix_time) > 21600:
                        continue
                else:
                    continue

                pub_date = entry.get("published", now_str)
                new_articles.append(f"Title: {title}\nOriginal_Published_Date: {pub_date}\nSummary: {summary}\nSource: {source_name}")
                existing_links.add(link)
                rows_to_add.append([link, title, now_str])
        except Exception as e:
            print(f"تعذر قراءة المصدر {url}: {e}")
            continue

    return new_articles[:20], rows_to_add[:20]

def analyze_ews_with_gemini(articles, dynamic_prompt):
    client = genai.Client(api_key=os.environ["UAE_NEWS_AGEN"].strip())
    combined_text = "\n\n===\n\n".join(articles)
    prompt = f"افحص البلاغات الميدانية التالية في أفريقيا (آخر 6 ساعات) واستخرج فقط الأحداث الطارئة المفاجئة المؤكدة التي تستدعي إنذاراً مبكراً (أحمر 🔴، برتقالي 🟠، أصفر 🟡) دون دمج الأخبار:\n\n{combined_text}"
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    for attempt in range(2):
        for model_name in models_to_try:
            try:
                print(f"المحاولة {attempt + 1}: جاري فحص المخاطر باستخدام {model_name}...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=dynamic_prompt,
                        temperature=0.1,
                        response_mime_type="application/json"
                    )
                )
                return json.loads(response.text)
            except Exception as e:
                print(f"النموذج {model_name} مشغول حالياً ({e})، جاري التبديل...")
                time.sleep(5)
        if attempt == 0:
            time.sleep(15)
    raise RuntimeError("خوادم Gemini مشغولة حالياً، سيتم إعادة الفحص في الدورة القادمة.")

def send_ews_email(alerts_list):
    sender = os.environ["EMAIL_SENDER"].strip()
    password = os.environ["EMAIL_APP_PASSWORD"].replace(" ", "").strip()
    receiver = "b7ar_alj7eem@hotmail.com"
    header_icon = "🟡 تنبيه مبكر"
    full_text = "\n".join(alerts_list)
    if "🔴" in full_text:
        header_icon = "🔴 إنذار طوارئ قصوى"
    elif "🟠" in full_text:
        header_icon = "🟠 تحذير خطر مرتفع"
    subject = f"{header_icon} | رادار الإنذار المبكر لأفريقيا ({NOW_UAE.strftime('%Y-%m-%d | %H:%M')})"
    report_body = "\n\n----------------------------------------\n\n".join(alerts_list)
    formatted_html = report_body.replace("\n", "<br>")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = receiver
    style_str = "font-family: Arial, Tahoma, sans-serif; line-height: 1.7; color: #1a1a1a; direction: rtl; text-align: right;"
    box_str = "max-width: 720px; margin: auto; padding: 20px; border: 2px solid #d93025; border-radius: 8px; background-color: #ffffff;"
    html_body = f'<div dir="rtl" lang="ar" style="{style_str}"><div style="{box_str}">{formatted_html}</div></div>'
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    smtp_host = "smtp." + "gmail.com"
    with smtplib.SMTP_SSL(smtp_host, 465) as server:
        server.login(sender, password)
        server.sendmail(sender, receiver, msg.as_string())

def main():
    print(f"بدء رادار الإنذار المبكر لأفريقيا - توقيت الإمارات: {NOW_UAE.strftime('%Y-%m-%d %H:%M')}")
    archive_sheet, learning_sheet, sent_sheet = connect_ews_sheets()
    dynamic_prompt = build_ews_prompt(learning_sheet)
    
    sent_records = sent_sheet.get_all_values()
    recent_alerts = [row[1] for row in sent_records[-15:]] if len(sent_records) > 1 else []
    if recent_alerts:
        dynamic_prompt += "\n\n# تنبيهات تم إرسالها بالفعل مؤخراً (يُمنع تكرار أي إنذار يتحدث عن نفس الحدث أو نفس الأزمة إلا إذا وجد تطور ميداني جديد ومختلف جذرياً):\n" + "\n---\n".join(recent_alerts)

    articles, rows_to_add = fetch_ews_articles(archive_sheet)
    if not articles:
        print("لا توجد تحركات أو بلاغات طارئة جديدة خلال آخر 6 ساعات.")
        return
    print(f"تم رصد {len(articles)} بلاغ طارئ مطابق للفلتر الصارم. جاري التقييم ومنع التكرار الموضوعي...")
    result = analyze_ews_with_gemini(articles, dynamic_prompt)
    alerts = result.get("alerts", [])
    if rows_to_add:
        archive_sheet.append_rows(rows_to_add)
    if alerts:
        print(f"تم تفعيل {len(alerts)} بطاقة إنذار جديدة! جاري الإرسال الفوري...")
        send_ews_email(alerts)
        now_str = NOW_UAE.strftime("%Y-%m-%d %H:%M")
        sent_sheet.append_rows([[now_str, alert[:250]] for alert in alerts])
        print("تم إرسال التنبيه وحفظه في سجل منع التكرار الموضوعي!")
    else:
        print("الوضع مستقر أو الأحداث المرصودة مكررة موضوعياً لما تم إرساله سابقاً.")

if __name__ == "__main__":
    main()
