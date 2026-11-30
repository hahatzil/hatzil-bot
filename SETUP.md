# החציל — מדריך התקנה

כל המערכת חינמית. העלות היחידה היא מנוי Claude שכבר יש לך.

## איך זה עובד
1. **כל בוקר (Claude):** משימה מתוזמנת ב-Claude סורקת את החדשות, כותבת 6 טיוטות לפי `prompts/daily.md` ודוחפת אותן לתיקייה `posts/drafts/`.
2. **GitHub Actions (חינם ב-repo ציבורי):** מוצא תמונה (Pixabay, או Pollinations כשצריך תמונת AI), מרנדר את הפוסט לפי התבנית ושולח לך בטלגרם.
3. **אתה בטלגרם:** ✅ פרסם (נכנס לתור: עד 4 פוסטים ביום, ב-08:30, 12:30, 17:00 ו-21:00, עם לפחות שעתיים וחצי ביניהם. בתשובה לפוסט: "פרסם עכשיו" מדלג על התור, "בטל" מוציא ממנו. /queue מראה את התור, /stats את החשיפה) · 🔄 תמונה אחרת · ❌ גנוז. בתשובה (Reply) להודעה של פוסט אפשר לשלוח טקסט חדש (מחליף את הכותרת), `קפשן: ...` (מחליף את הקפשן), או תמונה משלך.
4. **פרסום:** אם חיברת אינסטגרם, הפוסט עולה אוטומטית. אם לא, הבוט שולח לך את הקובץ הסופי ואת הקפשן להעלאה ידנית.

Actions בודק את הלחיצות שלך כל ~10 דקות, ולפעמים GitHub מאחר בכמה דקות. פוסט שאישרת יעלה תוך 10–20 דקות.

## איפה מוסיפים סודות
בכל שלב שבו כתוב "הוסף Secret": ב-repo, **Settings → Secrets and variables → Actions → New repository secret**.

---

## שלב 1: בוט טלגרם (5 דקות)
1. בטלגרם, פתח צ'אט עם **@BotFather** ושלח `/newbot`. בחר שם (למשל "החציל עורך") ושם משתמש שמסתיים ב-`bot`.
2. BotFather ייתן לך **טוקן**. הוסף Secret בשם `TELEGRAM_BOT_TOKEN`.
3. פתח צ'אט עם הבוט החדש שלך ושלח לו `/start`.
4. ב-repo: **Actions → hatzil-bot → Run workflow**. אחרי דקה-שתיים הבוט ישלח לך הודעה עם ה-chat id שלך.
5. הוסף Secret בשם `TELEGRAM_CHAT_ID` עם המספר הזה. מעכשיו הבוט מגיב רק לך.

## שלב 2: Pixabay — תמונות מאגר (2 דקות, רשות)
בלי מפתח, הבוט משתמש רק בתמונות AI מ-Pollinations. עם המפתח הוא מחפש קודם תמונות אמיתיות.
1. הירשם ב-https://pixabay.com (אפשר עם גוגל).
2. כשאתה מחובר, היכנס ל-https://pixabay.com/api/docs/ וחפש בעמוד את השורה **key**. המפתח שלך מופיע שם (רצף אותיות ומספרים).
3. הוסף Secret בשם `PIXABAY_API_KEY`.

(Pexels הקפיאו הנפקת מפתחות חדשים. אם יש לך מפתח ישן, אפשר להוסיף אותו בשם `PEXELS_API_KEY`.)

## שלב 3 (רשות): Pollinations — תמונות AI
עובד גם בלי הרשמה, אבל לאט יותר ולפעמים עם סימן מים. הרשמה ב-https://enter.pollinations.ai נותנת מפתח: הוסף Secret בשם `POLLINATIONS_KEY`.

## שלב 4 (רשות): פרסום אוטומטי לאינסטגרם
זה השלב הכי מסורבל, כי Meta משנה את המסכים לעיתים קרובות. אפשר לדלג עליו ולפרסם ידנית בהתחלה. אם תיתקע, שלח לי צילום מסך.
1. העבר את חשבון האינסטגרם לחשבון **מקצועי** (Creator או Business): הגדרות → סוג חשבון.
2. חבר אותו ל**עמוד פייסבוק** (אפשר עמוד חדש וריק בשם "החציל").
3. ב-https://developers.facebook.com צור App מסוג **Business** והוסף לו את המוצר **Instagram** (גרסת "Instagram API with Facebook Login"). אין צורך ב-App Review: במצב Development האפליקציה עובדת על החשבונות שלך.
4. ב-**Graph API Explorer** בחר את האפליקציה, ובקש טוקן עם ההרשאות: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
5. המר אותו לטוקן ארוך-טווח (Access Token Debugger → Extend Access Token), ואז הרץ ב-Explorer: `me/accounts?fields=name,access_token,instagram_business_account`.
6. מהתוצאה של העמוד שלך:
   - `instagram_business_account.id` → Secret בשם `IG_USER_ID`
   - `access_token` של העמוד (טוקן עמוד שנגזר מטוקן ארוך-טווח לא פג) → Secret בשם `IG_ACCESS_TOKEN`

## שלב 5: הרשאות כתיבה ל-Actions
**Settings → Actions → General → Workflow permissions → Read and write permissions → Save.**

---

## בדיקה ראשונה
צור קובץ `posts/drafts/test-01.json` עם התוכן הזה ותעשה Commit:
```json
{"id": "test-01", "status": "new", "headline": "סטארט-אפ ישראלי גייס 40 מיליון דולר לפיתוח בינה מלאכותית שתסביר לאמא שלך מה אתה עושה בעבודה", "caption": "בגרסת הבטא כל שיחה הסתיימה בשאלה \"אז אתה מתכנת?\"", "section": "הייטק", "stock_keywords": ["startup founders", "office"], "ai_prompt": "three startup founders in hoodies posing in front of a brick wall, office"}
```
תוך כמה דקות תקבל את הפוסט בטלגרם.

## הערות
- ה-repo ציבורי, כך שטיוטות שלא אישרת גלויות למי שיגיע אליו. זה המחיר של Actions בחינם בלי הגבלת דקות.
- תמונות מ-Pixabay חינמיות לשימוש מסחרי. הבוט רושם בהודעה את שם הצלם.
- תמונות AI מסומנות אוטומטית כ"AI info" באינסטגרם.
