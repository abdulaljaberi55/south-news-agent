import os
import json
import time
import textwrap
import smtplib
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone, timedelta
import requests
import feedparser
import gspread
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types

UAE_TZ = timezone(timedelta(hours=4))
NOW_UAE = datetime.now(UAE_TZ)
WEEKDAY = NOW_UAE.weekday()

WEEKLY_THEMES = {
    0: "الدبلوماسية الاقتصادية وبناء الشراكات التنموية (Economic Diplomacy & Strategic Partnerships)",
    1: "التحولات الجيوسياسية والفرص الصاعدة في أفريقيا (Geopolitical Shifts & Emerging Opportunities in Africa)",
    2: "الذكاء الاصطناعي والسيادة الرقمية في العلاقات الدولية (AI & Tech Diplomacy in International Relations)",
    3: "الجيواقتصاد وأمن الطاقة وسلاسل إمداد المعادن الحيوية (Geoeconomics, Energy Security & Critical Minerals)",
    4: "قراءة ما وراء الأحداث واستشراف المستقبل (Second-Order Geopolitical Thinking)"
}

TODAY_THEME = WEEKLY_THEMES.get(WEEKDAY, WEEKLY_THEMES[0])

BASE_RSS = "https://news.google." + "com/rss/search?q="
CONTEXT_FEED = BASE_RSS + urllib.parse.quote("(geopolitics OR diplomacy OR global trade OR energy transition OR Africa economy) when:1d") + "&hl=en-US&gl=US&ceid=US:en"

LINKEDIN_SYSTEM_PROMPT = """
أنت مستشار استراتيجي وكاتب محتوى قيادي (Thought Leader) متخصص في الشؤون السياسية، الجيواقتصاد، والدبلوماسية الدولية على منصة LinkedIn.
مهمتك هي كتابة منشور يومي ثنائي اللغة (عربي + إنجليزي) يعكس رؤية تحليلية رصينة، متزنة، ومستشرفة للمستقبل، بعيدة تماماً عن السرد الإخباري التقليدي أو الجدل الحزبي.

# قواعد الطول والهيكل الإلزامية:
- إجمالي طول المنشور بالكامل (العربي + الإنجليزي معاً) يجب أن يتراوح بين 200 إلى 260 كلمة (حوالي 110–130 كلمة لكل لغة).
- يُمنع منعاً باتاً استخدام علامات الماركداون مثل النجوم (** أو *) لأن LinkedIn لا يدعمها. استخدم الرموز التعبيرية الهادئة فقط (🌍، 🔹، 💡، 📌).

# القالب الإلزامي للمنشور:

[سطر 1-2: خطاف فكري باللغة العربية يطرح مفارقة سياسية-اقتصادية أو سؤالاً استراتيجياً جذاباً]

[سطر 3-4: سياق تحليلي موجز يربط الفكرة بالواقع الدولي الراهن]

🔹 [البعد الأول: التحليل السياسي أو الاستراتيجي]
🔹 [البعد الثاني: الأثر الاقتصادي أو الجيواقتصادي]
🔹 [البعد الثالث: النظرة المستقبلية وصناعة القرار]

💡 [خلاصة تنفيذية في سطر واحد]
[سؤال نقاش ذكي ومفتوح يحفز الخبراء على التعليق]

---

[Hook: 2 sharp, executive lines in English capturing the same strategic insight]

[Brief analytical context in 2 lines]

🔹 [Dimension 1: Political/Strategic angle]
🔹 [Dimension 2: Geoeconomic impact]
🔹 [Dimension 3: Forward-looking takeaway]

💡 [One-line executive conclusion]
[Thought-provoking question for international network engagement]

#الجيوسياسة #الدبلوماسية_الاقتصادية #Geopolitics #StrategicAnalysis

# ضوابط الأمان الدبلوماسي:
- التزم بالموضوعية والاتزان الدبلوماسي الرفيع، ولا تكشف أي تفاصيل سرية أو داخلية، بل حول الاتجاهات العامة إلى رؤى فكرية قيادية.
- أرجع المخرج بصيغة JSON حصراً بهذا الشكل:
{
  "post_text": "نص المنشور الثنائي اللغة كاملاً وجاهزاً للنشر",
  "card_quote": "اقتباس استراتيجي مركز باللغة الإنجليزية من 12 إلى 18 كلمة لوضعه على البطاقة البصرية المرفقة",
  "first_comment": "تعليق أول تحليلي ثنائي اللغة (سطر عربي + سطر إنجليزي) يطرح زاوية نقاش إضافية لتنشيط التفاعل",
  "topic_summary": "ملخص عنوان الفكرة في 5 كلمات لحفظه في سجل منع التكرار"
}
"""
def send_notification_email(subject, body_text):
    sender = os.environ["EMAIL_SENDER"].strip()
    password = os.environ["EMAIL_APP_PASSWORD"].replace(" ", "").strip()
    receiver = "b7ar_alj7eem@hotmail.com"
    formatted_html = body_text.replace("\n", "<br>")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = receiver
    style_str = "font-family: Arial, Tahoma, sans-serif; line-height: 1.7; color: #1a1a1a; direction: rtl; text-align: right;"
    box_str = "max-width: 720px; margin: auto; padding: 20px; border: 1px solid #0a66c2; border-radius: 8px; background-color: #ffffff;"
    html_body = f'<div dir="rtl" lang="ar" style="{style_str}"><div style="{box_str}">{formatted_html}</div></div>'
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    smtp_host = "smtp." + "gmail.com"
    with smtplib.SMTP_SSL(smtp_host, 465) as server:
        server.login(sender, password)
        server.sendmail(sender, receiver, msg.as_string())

def connect_linkedin_sheets():
    creds_json = json.loads(os.environ["GOOGLE_SHEETS_CREDENTIALS"])
    client = gspread.service_account_from_dict(creds_json)
    spreadsheet = client.open_by_key(os.environ["SPREADSHEET_ID_SOUTH"])
    
    archive_sheet = spreadsheet.sheet1
    
    try:
        history_sheet = spreadsheet.worksheet("LinkedIn_History")
    except gspread.exceptions.WorksheetNotFound:
        history_sheet = spreadsheet.add_worksheet(title="LinkedIn_History", rows="300", cols="3")
        history_sheet.append_row(["Date", "Topic_Summary", "Published_Post"])
        
    try:
        learning_sheet = spreadsheet.worksheet("LinkedIn_Learning")
    except gspread.exceptions.WorksheetNotFound:
        learning_sheet = spreadsheet.add_worksheet(title="LinkedIn_Learning", rows="100", cols="3")
        learning_sheet.append_row(["Style_Rule_or_Topic_Focus", "Preferred_Post_Example", "Publish_Mode (AUTO or REVIEW)"])
        learning_sheet.append_row(["ركز على ربط التحولات الجيوسياسية بفرص التنمية المستدامة والشراكات الاقتصادية الذكية.", "", "AUTO"])
        
    try:
        config_sheet = spreadsheet.worksheet("LinkedIn_Config")
    except gspread.exceptions.WorksheetNotFound:
        config_sheet = spreadsheet.add_worksheet(title="LinkedIn_Config", rows="10", cols="2")
        config_sheet.append_row(["Key", "Value"])
        config_sheet.append_row(["Token_Created_Date", NOW_UAE.strftime("%Y-%m-%d")])
        
    return archive_sheet, history_sheet, learning_sheet, config_sheet

def check_token_expiry(config_sheet):
    records = config_sheet.get_all_values()
    if len(records) > 1 and len(records[1]) > 1:
        try:
            created_dt = datetime.strptime(records[1][1].strip(), "%Y-%m-%d").replace(tzinfo=UAE_TZ)
            days_elapsed = (NOW_UAE - created_dt).days
            if days_elapsed in (55, 58, 59):
                send_notification_email(
                    subject=f"⚠️ تنبيه: مفتاح LinkedIn سينتهي خلال {60 - days_elapsed} أيام",
                    body_text=(
                        f"مرحباً،\n\nمرّ {days_elapsed} يوماً على تفعيل مفتاح LINKEDIN_ACCESS_TOKEN الخاص بوكيل النشر.\n"
                        "يرجى تجديد المفتاح من بوابة مطوري LinkedIn وتحديثه في GitHub Secrets، ثم تحديث التاريخ في ورقة LinkedIn_Config لضمان استمرار النشر بدون انقطاع."
                    )
                )
        except ValueError:
            pass

def get_combined_inspiration(archive_sheet):
    # 1. الاستلهام من أرشيف وكلائك الخاصين (أحدث 8 تطورات مرصودة)
    private_insights = []
    try:
        records = archive_sheet.get_all_values()
        if len(records) > 1:
            private_insights = [r[1] for r in records[-8:] if len(r) > 1]
    except Exception:
        pass
        
    # 2. الاستلهام من الأخبار الجيوسياسية العالمية
    global_headlines = []
    try:
        feed = feedparser.parse(CONTEXT_FEED)
        global_headlines = [entry.get("title", "") for entry in feed.entries[:5]]
    except Exception:
        pass
        
    combined = "### تحولات مرصودة في رادارنا الخاص:\n" + "\n".join(private_insights)
    combined += "\n\n### عناوين عالمية عامة:\n" + "\n".join(global_headlines)
    return combined
def create_insight_card(quote_text, filename="insight_card.png"):
    width, height = 1200, 628
    # خلفية كحلية دبلوماسية داكنة
    img = Image.new("RGB", (width, height), color=(13, 27, 42))
    draw = ImageDraw.Draw(img)
    
    # إطار ذهبي أنيق
    gold_color = (212, 175, 55)
    draw.rectangle([30, 30, width - 30, height - 30], outline=gold_color, width=3)
    draw.rectangle([42, 42, width - 42, height - 42], outline=(65, 90, 119), width=1)
    
    # تحميل الخطوط الافتراضية في لينكس
    try:
        title_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
        quote_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 38)
        footer_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except Exception:
        title_font = quote_font = footer_font = ImageFont.load_default()
        
    # العنوان العلوي للبطاقة
    draw.text((80, 75), "STRATEGIC PERSPECTIVES  |  GEOPOLITICS & DIPLOMACY", fill=gold_color, font=title_font)
    draw.line([(80, 120), (width - 80, 120)], fill=(65, 90, 119), width=2)
    
    # تنسيق الاقتباس في منتصف البطاقة
    wrapped_lines = textwrap.wrap(f'"{quote_text}"', width=46)
    y_text = 185
    for line in wrapped_lines[:6]:
        draw.text((80, y_text), line, fill=(240, 244, 248), font=quote_font)
        y_text += 56
        
    # التذييل السفلي
    draw.line([(80, height - 110), (width - 80, height - 110)], fill=(65, 90, 119), width=2)
    draw.text((80, height - 85), f"Executive Briefing  •  {NOW_UAE.strftime('%B %Y')}", fill=(169, 188, 208), font=footer_font)
    
    img.save(filename)
    return filename

def build_linkedin_prompt(learning_sheet, history_sheet):
    prompt_text = LINKEDIN_SYSTEM_PROMPT
    publish_mode = "AUTO"
    l_records = learning_sheet.get_all_values()
    if len(l_records) > 1:
        rules = [f"- {r[0].strip()}" for r in l_records[1:] if len(r) > 0 and r[0].strip()]
        if rules:
            prompt_text += "\n\n# توجيهات أسلوبية إضافية من صاحب الحساب:\n" + "\n".join(rules)
        if len(l_records[1]) > 2 and l_records[1][2].strip().upper() == "REVIEW":
            publish_mode = "REVIEW"
            
    h_records = history_sheet.get_all_values()
    if len(h_records) > 1:
        past_topics = [f"- {r[1]}" for r in h_records[-15:] if len(r) > 1]
        if past_topics:
            prompt_text += "\n\n# مواضيع تم نشرها مؤخراً (يُمنع تكرارها، ابتكر زاوية تحليلية جديدة تماماً):\n" + "\n".join(past_topics)
            
    return prompt_text, publish_mode

def generate_linkedin_content(system_prompt, inspiration_text):
    client = genai.Client(api_key=os.environ["UAE_NEWS_AGEN"].strip())
    user_prompt = (
        f"محور اليوم المحدد هو: {TODAY_THEME}\n\n"
        f"استلهم من المعطيات التالية فكرة قيادية عميقة دون سرد أخبار مباشرة:\n{inspiration_text}\n\n"
        "اكتب منشور LinkedIn ثنائي اللغة (عربي + إنجليزي) مع اقتباس البطاقة البصرية والتعليق الأول وفق القالب المحدد."
    )
    models_to_try = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    for attempt in range(2):
        for model_name in models_to_try:
            try:
                print(f"المحاولة {attempt + 1}: جاري صياغة المحتوى باستخدام {model_name}...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.4,
                        response_mime_type="application/json"
                    )
                )
                return json.loads(response.text)
            except Exception as e:
                print(f"النموذج {model_name} مشغول ({e})، جاري التبديل...")
                time.sleep(5)
        if attempt == 0:
            time.sleep(15)
    raise RuntimeError("تعذر توليد منشور LinkedIn بسبب ضغط الخوادم.")
def publish_post_with_image_and_comment(post_text, image_path, first_comment):
    access_token = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0"
    }
    
    # 1. استخراج معرف الحساب الشخصي
    userinfo_url = "https://api.linkedin." + "com/v2/userinfo"
    user_resp = requests.get(userinfo_url, headers=headers)
    if user_resp.status_code != 200:
        send_notification_email("⚠️ تنبيه عاجل: توكن LinkedIn منتهي الصلاحية", f"فشل الاتصال بحساب LinkedIn، يرجى تجديد LINKEDIN_ACCESS_TOKEN فوراً.\nالتفاصيل: {user_resp.text}")
        raise RuntimeError(f"فشل التحقق من حساب LinkedIn: {user_resp.text}")
    person_id = user_resp.json().get("sub")
    author_urn = f"urn:li:person:{person_id}"
    
    # 2. تسجيل رفع الصورة والحصول على رابط الرفع
    register_url = "https://api.linkedin." + "com/v2/assets?action=registerUpload"
    register_payload = {
        "registerUploadRequest": {
            "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
            "owner": author_urn,
            "serviceRelationships": [{"relationshipType": "OWNER", "identifier": "urn:li:userGeneratedContent"}]
        }
    }
    reg_resp = requests.post(register_url, headers=headers, json=register_payload)
    asset_urn = None
    if reg_resp.status_code == 200:
        reg_data = reg_resp.json()["value"]
        upload_url = reg_data["uploadMechanism"]["com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"]["uploadUrl"]
        asset_urn = reg_data["asset"]
        with open(image_path, "rb") as img_file:
            upload_headers = {"Authorization": f"Bearer {access_token}"}
            up_resp = requests.put(upload_url, headers=upload_headers, data=img_file)
            if up_resp.status_code not in (200, 201):
                asset_urn = None

    # 3. نشر المنشور (مع الصورة إذا تم رفعها بنجاح)
    specific_content = {
        "com.linkedin.ugc.ShareContent": {
            "shareCommentary": {"text": post_text},
            "shareMediaCategory": "IMAGE" if asset_urn else "NONE"
        }
    }
    if asset_urn:
        specific_content["com.linkedin.ugc.ShareContent"]["media"] = [{
            "status": "READY",
            "media": asset_urn,
            "title": {"text": "Strategic Perspective"}
        }]
        
    post_payload = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": specific_content,
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}
    }
    
    posts_url = "https://api.linkedin." + "com/v2/ugcPosts"
    pub_resp = requests.post(posts_url, headers=headers, json=post_payload)
    if pub_resp.status_code not in (200, 201):
        raise RuntimeError(f"فشل النشر على LinkedIn: {pub_resp.text}")
        
    post_urn = pub_resp.json().get("id")
    print(f"تم نشر المنشور والبطاقة البصرية بنجاح! (ID: {post_urn})")
    
    # 4. إضافة التعليق الأول التلقائي لتعزيز التفاعل
    if post_urn and first_comment:
        time.sleep(3)
        encoded_urn = urllib.parse.quote(post_urn)
        comment_url = f"https://linkedin.com{encoded_urn}/comments"
        comment_payload = {
            "actor": author_urn,
            "message": {"text": first_comment}
        }
        c_resp = requests.post(comment_url, headers=headers, json=comment_payload)
        if c_resp.status_code in (200, 201):
            print("تم إضافة التعليق الأول التلقائي بنجاح!")

def main():
    print(f"بدء وكيل النشر على LinkedIn - توقيت الإمارات: {NOW_UAE.strftime('%Y-%m-%d %H:%M')}")
    archive_sheet, history_sheet, learning_sheet, config_sheet = connect_linkedin_sheets()
    check_token_expiry(config_sheet)
    
    dynamic_prompt, publish_mode = build_linkedin_prompt(learning_sheet, history_sheet)
    inspiration = get_combined_inspiration(archive_sheet)
    
    result = generate_linkedin_content(dynamic_prompt, inspiration)
    post_text = result.get("post_text", "").strip()
    card_quote = result.get("card_quote", "Strategic foresight shapes tomorrow's diplomacy.").strip()
    first_comment = result.get("first_comment", "").strip()
    topic_summary = result.get("topic_summary", TODAY_THEME)
    
    if not post_text:
        raise RuntimeError("لم يتم توليد نص صالح للنشر.")
        
    if publish_mode == "REVIEW":
        print("وضع المراجعة (REVIEW) مفعّل: جاري إرسال المسودة إلى البريد الإلكتروني...")
        send_notification_email(
            subject=f"📝 مسودة LinkedIn للمراجعة ({NOW_UAE.strftime('%Y-%m-%d')})",
            body_text=f"وضع المراجعة مفعّل في ورقة LinkedIn_Learning.\n\n### نص المنشور:\n{post_text}\n\n### التعليق الأول:\n{first_comment}"
        )
        print("تم إرسال المسودة للمراجعة بنجاح.")
        return
        
    image_path = create_insight_card(card_quote)
    publish_post_with_image_and_comment(post_text, image_path, first_comment)
    
    now_str = NOW_UAE.strftime("%Y-%m-%d %H:%M")
    history_sheet.append_rows([[now_str, topic_summary, post_text]])
    print("تم حفظ المنشور في أرشيف LinkedIn_History بنجاح.")

if __name__ == "__main__":
    main()
