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
    return archive_sheet, pending_sheet, learning_sheet

def build_dynamic_prompt(learning_sheet):
    records = learning_sheet.get_all_values()
    if len(records) <= 1:
        return BASE_SYSTEM_PROMPT
    rules = []
    examples = []
    for row in records[1:]:
        if len(row) > 0 and row[0].strip():
            rules.append(f"- {row[0].strip()}")
        if len(row) > 1 and row[1].strip():
            examples.append(row[1].strip())
    dynamic_section = "\n\n# ذاكرة التعلم المستمر وتوجيهات معالي الوزير المحدثة:\n"
    if rules:
        dynamic_section += "## قواعد وتوجيهات تحريرية إضافية:\n" + "\n".join(rules) + "\n"
    if examples:
        dynamic_section += "## نماذج مرجعية معتمدة للأسلوب والتقييم:\n" + "\n---\n".join(examples) + "\n"
    return BASE_SYSTEM_PROMPT + dynamic_section

def fetch_new_articles(archive_sheet):
    existing_links = set(archive_sheet.col_values(1))
    new_articles = []
    rows_to_add = []
    now_str = NOW_UAE.strftime("%Y-%m-%d %H:%M")
    current_unix_time = time.time()
    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:10]:
            link = entry.get("link", "")
            title = entry.get("title", "")
            summary = entry.get("summary", "")
            source_name = entry.get("source", {}).get("title", "Google News")
            if not link or link in existing_links:
                continue
            published_parsed = entry.get("published_parsed")
            if published_parsed:
                article_unix_time = calendar.timegm(published_parsed)
                if (current_unix_time - article_unix_time) > 86400:
                    continue
            content_lower = (title + " " + summary).lower()
            if any(kw in content_lower for kw in TARGET_KEYWORDS):
                pub_date = entry.get("published", now_str)
                new_articles.append(f"Title: {title}\nPublished: {pub_date}\nSummary: {summary}\nLink: {link}\nSource: {source_name}")
                existing_links.add(link)
                rows_to_add.append([link, title, now_str])
    return new_articles[:15], rows_to_add[:15]

def analyze_with_gemini(articles, dynamic_system_prompt):
    client = genai.Client(api_key=os.environ["UAE_NEWS_AGEN"].strip())
    combined_text = "\n\n===\n\n".join(articles)
    prompt = f"حلل الأخبار التالية (المنشورة خلال آخر 24 ساعة فقط) وصنفها بدقة إلى عاجل جداً (urgent_news) أو عادي/متوسط (routine_news) وفق القوالب المعتمدة، مع كتابة التقييم الاستراتيجي لكل خبر:\n\n{combined_text}"
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    for attempt in range(2):
        for model_name in models_to_try:
            try:
                print(f"المحاولة {attempt + 1}: جاري التحليل باستخدام نموذج {model_name}...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=dynamic_system_prompt,
                        temperature=0.2,
                        response_mime_type="application/json"
                    )
                )
                return json.loads(response.text)
            except Exception as e:
                print(f"النموذج {model_name} مشغول حالياً ({e})، جاري التبديل...")
                time.sleep(5)
        if attempt == 0:
            print("انتظار 15 ثانية قبل إعادة المحاولة لتجاوز ضغط السيرفرات...")
            time.sleep(15)
    raise RuntimeError("خوادم Gemini تشهد ضغطاً مؤقتاً، سيعيد الوكيل المحاولة تلقائياً في الساعة القادمة.")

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
    html_tag_open = '<html dir="rtl" lang="ar"><body style="font-family: Arial, Tahoma, sans-serif; line-height: 1.7; color: #1a1a1a; direction: rtl; text-align: right;"><div style="max-width: 720px; margin: auto; padding: 20px; border: 1px solid #d0d7de; border-radius: 8px; background-color: #ffffff;">'
    html_tag_close = '</div></body></html>'
    msg.attach(MIMEText(html_tag_open + formatted_html + html_tag_close, "html", "utf-8"))
    smtp_host = "smtp." + "gmail.com"
    with smtplib.SMTP_SSL(smtp_host, 465) as server:
        server.login(sender, password)
        server.sendmail(sender, receiver, msg.as_string())

def main():
    print(f"بدء التشغيل - توقيت الإمارات: {NOW_UAE.strftime('%Y-%m-%d %H:%M')}")
    archive_sheet, pending_sheet, learning_sheet = connect_google_sheets()
    dynamic_system_prompt = build_dynamic_prompt(learning_sheet)
    articles, rows_to_add = fetch_new_articles(archive_sheet)
    urgent_items = []
    routine_items = []
    if articles:
        print(f"تم رصد {len(articles)} خبر جديد خلال آخر 24 ساعة. جاري التحليل والتقييم...")
        result = analyze_with_gemini(articles, dynamic_system_prompt)
        urgent_items = result.get("urgent_news", [])
        routine_items = result.get("routine_news", [])
        if rows_to_add:
            archive_sheet.append_rows(rows_to_add)
    else:
        print("لم يتم العثور على أخبار جديدة خلال آخر 24 ساعة.")
    if urgent_items:
        print(f"يوجد {len(urgent_items)} خبر عاجل! جاري الإرسال الفوري...")
        send_email(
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
            send_email(
                subject=f"📌 الإحاطة الدورية للجنوب الأفريقي - {NOW_UAE.strftime('%Y-%m-%d | %H:%M')}",
                news_list=all_routine_news
            )
            pending_sheet.clear()
            pending_sheet.append_row(["Timestamp", "Formatted_News"])
            print("تم إرسال النشرة الدورية وتفريغ قائمة الانتظار.")
        else:
            print("حان موعد النشرة الدورية ولكن لا توجد أخبار متراكمة.")

if __name__ == "__main__":
    main()
