# راهنمای استقرار در Railway (رایگان، ۲۴/۷)

این راهنما به شما کمک می‌کند ربات را در **Railway.app** مستقر کنید — پلتفرمی که:
- ✅ **کاملاً رایگان** (پلن Hobby)
- ✅ **بدون کارت اعتباری** نیاز ندارد
- ✅ **با GitHub** یک‌کلیک دیپلوی می‌شود
- ✅ **۲۴/۷ آنلاین** می‌ماند
- ✅ **لاگ‌ها و متغیرهای محیطی** در داشبورد

---

## 📋 پیش‌نیازها

1. **اکانت GitHub** (دارید ✓)
2. **توکن ربات** از [@BotFather](https://t.me/BotFather)
3. **چت‌آیدی** از [@userinfobot](https://t.me/userinfobot)

---

## 🚀 مراحل استقرار

### ۱. ریپازیتوری در GitHub بسازید

**گزینه آ (از خط فرمان):**
```bash
cd /path/to/currency_bot
git init
git add .
git commit -m "Initial commit: Currency rate bot"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/currency_bot.git
git push -u origin main
```

**گزینه ب (از وب‌سایت GitHub):**
1. به [github.com/new](https://github.com/new) بروید
2. نام: `currency-bot` (Public)
3. **Create repository**
4. فایل‌ها را **Upload files** بکشید یا کدهای بالا را کپی کنید

---

### ۲. در Railway استقرار دهید

1. به [railway.app](https://railway.app) بروید
2. **Login with GitHub** → اجازه دسترسی بدهید
3. **New Project** → **Deploy from GitHub repo**
4. ریپازیتوری `currency-bot` را انتخاب کنید → **Deploy Now**

⏳ Railway در ۱-۲ دقیقه بیلد و دیپلوی می‌کند.

---

### ۳. متغیرهای محیطی را ست کنید

در داشبورد Railway → پروژه → تب **Variables** → **New Variable** دو مورد زیر را اضافه کنید:

| نام | مقدار | مثال |
|------|-------|-------|
| `TELEGRAM_BOT_TOKEN` | توکن از @BotFather | `123456789:ABC-DEF1234ghIkl...` |
| `ALLOWED_CHAT_ID` | چت‌آیدی عددی شما | `139622962` |

> ⚠️ **نکته مهم:** در Railway نیازی به نقل‌قول (`"`) نیست. فقط مقدار را کپی کنید.

---

### ۴. لاگ‌ها را چک کنید

تب **Deployments** → آخرین دیپلوی → **View Logs**

باید ببینید:
```
INFO - Bot started successfully
INFO - Starting scheduled currency fetch...
INFO - Fetched 6 rates from 3 sources
```

---

### ۵. ربات را تست کنید

به تلگرام بروید، ربات خود را باز کنید و `/start` بزنید.

✅ **ربات فعال است!**

---

## 🔧 مدیریت ربات در Railway

| کار | راهنما |
|------|-------|
| **مشاهده لاگ‌ها** | Deployments → View Logs |
| **ریستارت ربات** | Deployments → Redeploy |
| **تغییر توکن/چت‌آیدی** | Variables → ویرایش |
| **خاموش/روشن** | Settings → Suspend / Resume |
| **مشاهده مصرف** | Usage tab (رایگان تا ۵۰۰ ساعت/ماه) |

---

## ❓ عیب‌یابی رایج

| مشکل | راه‌حل |
|--------|--------|
| ربات جواب نمی‌دهد | لاگ‌ها را چک کنید: `TELEGRAM_BOT_TOKEN` درست ست شده؟ |
| خطای `Unauthorized` | `ALLOWED_CHAT_ID` عددی درست است؟ (مثلا `139622962`) |
| نرخ‌ها صفر است | سایت‌های مأخذ ممکن است موقتاً از دسترس خارج باشند؛ صبر کنید یا دکمه 🔄 بزنید |
| دیپلوی ناموفق | `requirements.txt` وجود دارد؟ Python 3.11+ استفاده شده؟ |

---

## 💰 هزینه

**رایگان** — پلن Hobby Railway شامل ۵۰۰ ساعت اجرا در ماه است (بیش از ۲۰ روز کامل). برای ربات ۲۴/۷ کافی است.

---

## 🔄 آپدیت ربات

هر وقت کد را تغییر دادید:
```bash
git add .
git commit -m "Update: ..."
git push
```
Railway **خودکار** دیپلوی مجدد می‌کند.

---

## 📞 پشتیبانی

- لاگ‌های Railway را بررسی کنید
- Issues در GitHub باز کنید
- مستندات: [docs.railway.app](https://docs.railway.app)