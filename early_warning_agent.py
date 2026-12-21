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
        learning_sheet.append_row(["تجاهل التقارير الوثائقية أو الإحصائيات التاريخية القديمة التي يُعاد نشرها، وركز فقط على الأحداث الطارئة التي وقعت فعلياً اليوم.", ""])
    try:
        sent_sheet = spreadsheet.worksheet("EWS_Sent_History")
    except gspread.exceptions.WorksheetNotFound:
        sent_sheet = spreadsheet.add_worksheet(title="EWS_Sent_History", rows="200", cols="2")
        sent_sheet.append_row(["Timestamp", "Alert_Summary"])
    return archive_sheet, learning_sheet, sent_sheet
def main():
    print(f"بدء رادار الإنذار المبكر لأفريقيا - توقيت الإمارات: {NOW_UAE.strftime('%Y-%m-%d %H:%M')}")
    archive_sheet, learning_sheet, sent_sheet = connect_ews_sheets()
    dynamic_prompt = build_ews_prompt(learning_sheet)
    
    # جلب آخر 15 إنذار تم إرسالها سابقاً لمنع تكرار نفس الحدث من مصادر مختلفة
    sent_records = sent_sheet.get_all_values()
    recent_alerts = [row[1] for row in sent_records[-15:]] if len(sent_records) > 1 else []
    if recent_alerts:
        dynamic_prompt += "\n\n# تنبيهات تم إرسالها بالفعل مؤخراً (يُمنع تكرار أي إنذار يتحدث عن نفس الحدث أو نفس الأزمة إلا إذا وجد تطور ميداني جديد ومختلف جذرياً):\n" + "\n---\n".join(recent_alerts)

    articles, rows_to_add = fetch_ews_articles(archive_sheet)
    if not articles:
        print("لا توجد تحركات أو بلاغات جديدة خلال آخر 6 ساعات.")
        return
    print(f"تم رصد {len(articles)} بلاغ ميداني. جاري التقييم ومنع التكرار الموضوعي...")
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
