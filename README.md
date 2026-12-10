# Portfolio Telegram bot

Ilovalaringiz, saytlaringiz va videolaringizni Telegram botda tugmalar orqali ko'rsatadigan bot.
Admin kabineti orqali yangi kontentni bot ichidan qo'shasiz: nom, tavsif, rasm/video va havola.

Python 3.9+ va `psycopg` (PostgreSQL uchun). Lokal sinovda SQLite ishlatiladi va hech narsa o'rnatish shart emas.

## Imkoniyatlar

- Bosh menyu: 📱 Ilovalar, 🌐 Saytlar, 🎬 Videolar, 👤 Men haqimda, 📩 Aloqa
- Har bir kontent: sarlavha, tavsif, rasm/video/fayl va "🔗 Ochish" tugmasi
- Ilovalar bo'limida .apk faylini to'g'ridan-to'g'ri yuklash va foydalanuvchiga Telegram fayli sifatida berish
- Admin kabineti (`/admin`):
  - ➕ Yangi qo'shish (bo'lim → nom → tavsif → media → havola)
  - 📋 Kontentlar ro'yxati, tahrirlash va tasdiqlab o'chirish
  - 📣 Hammaga xabar yuborish
  - 📊 Statistika
  - 📋 Kontentlarni bo'limlar bo'yicha ko'rish (ilova, sayt, video)
  - 🖼 Rasmlar, 🎬 videofayllar va 📎 APK/boshqa fayllar uchun alohida ro'yxatlar
  - 🗑 O'chirishdan oldin tasdiqlash oynasi
  - ✏️ Kontentni tahrirlash: nom, tavsif, rasm/video/APK/fayl va havola
  - `/skip` — eski qiymatni saqlash; `/remove` — tavsif, media yoki havolani olib tashlash
- Super Admin uchun 🔒 Majburiy obuna: Telegram kanallarini qo'shish/o'chirish va a'zolikni tekshirish
- 📩 Aloqa: foydalanuvchi yozgan xabar adminlarga forward qilinadi

## 1. Bot yaratish

1. Telegram'da [@BotFather](https://t.me/BotFather) ga `/newbot` yuboring va token oling.
2. O'zingizning Telegram ID'ingizni [@userinfobot](https://t.me/userinfobot) orqali biling.

## 2. Render'ga joylash (asosiy usul)

Repo GitHub'da: `itkoders/portfolio-telegram-bot`.

**Variant A — Blueprint (tavsiya etiladi):** `render.yaml` bot servisini ham, PostgreSQL bazasini ham bir vaqtda yaratadi. Ikkalasi ham **bepul**.

1. Render Dashboard → **New** → **Blueprint** → GitHub reponi tanlang.
2. Render `portfolio-bot` (Web Service, Free) va `portfolio-db` (PostgreSQL, Free) ni ko'rsatadi → **Apply**.
3. `portfolio-bot` → **Environment** bo'limida qiymatlarni kiriting:
   - `BOT_TOKEN` — BotFather tokeni
   - `ADMIN_IDS` — sizning ID'ingiz, masalan `123456789`
   - `SUPER_ADMIN_IDS` — Super Admin Telegram ID'si (vergul bilan). Bo'sh qolsa, `ADMIN_IDS` dagi adminlar Super Admin hisoblanadi.
   - `DATABASE_URL` — avtomatik bog'langan, o'zgartirmang
4. Deploy tugagach loglarda `@... ishga tushdi` va `Ma'lumot bazasi tayyor (PostgreSQL)` yozuvlari chiqishi kerak.

**Variant B — qo'lda:**

1. **New** → **PostgreSQL** → nom: `portfolio-db` → yarating. Ichki **Internal Database URL** ni nusxalang.
2. **New** → **Web Service** → GitHub reponi ulang, plan: **Free**.
   - Runtime: **Python 3**
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `python bot.py`
   - Health Check Path: `/healthz`
3. Environment: `BOT_TOKEN`, `ADMIN_IDS`, `DATABASE_URL` (ichki URL) va `PYTHON_VERSION=3.12.8`.

### Start buyruqlari (Render uchun)

| Maydon | Qiymat |
|---|---|
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python bot.py` |
| Health Check Path | `/healthz` |

### Bepul rejaning cheklovlari

- **Uxlab qolish:** Bepul Web Service 15 daqiqa so'rovsiz qolsa uxlaydi. Bot o'zini har 10 daqiqada `RENDER_EXTERNAL_URL/healthz` ga so'rov yuborib uyg'oq tutadi. Baribir, uyqudan uyg'onish 30–60 soniya olishi mumkin.
- **Oylik soat limiti:** Bepul servis oyiga ~750 soat ishlaydi, bu bitta servis uchun 24/7 yetarli.
- **Bepul PostgreSQL** 30 kundan keyin o'chadi. Render Dashboard'da ogohlantiradi. Doimiy ish uchun pullik tarifga o'ting yoki zaxira oling.

### Muhim eslatmalar

- **Faqat bitta instance** bo'lsin. Ikkita nusxa bir vaqtda ishlasa, Telegram `409 Conflict` xatosini beradi.
- Bot ishga tushganda jadvallarni o'zi yaratadi (`schema.sql`, `IF NOT EXISTS`), qo'lda yaratish shart emas.

## Majburiy obunani sozlash

1. Render'da `SUPER_ADMIN_IDS` ga Super Admin Telegram ID'sini kiriting.
2. Botni kanalga administrator qilib qo'shing. Bot a'zolikni tekshirishi uchun bu talab qilinadi.
3. Botda `/admin` → **🔒 Majburiy obuna** → **➕ Kanal qo'shish** ni bosing.
4. Ochiq kanal uchun `@kanal_username` yuboring; keyin `-` yuborsangiz, havola avtomatik tuziladi. Yopiq kanal uchun `-100...` kanal ID'sini, so'ng taklif havolasini yuboring.
5. Foydalanuvchilar barcha kanallarga a'zo bo'lgach, **🔄 A'zolikni tekshirish** tugmasini bosadi.

## 3. Lokal ishga tushirish

```bash
cp .env.example .env        # BOT_TOKEN va ADMIN_IDS ni to'ldiring
pip install -r requirements.txt   # faqat PostgreSQL bilan sinash uchun kerak
export $(grep -v '^#' .env | xargs)
python3 bot.py
```

`DATABASE_URL` bo'sh qolsa, bot lokal `bot.db` (SQLite) faylidan foydalanadi.

Muhit o'zgaruvchilari:

| O'zgaruvchi | Vazifasi |
|---|---|
| `BOT_TOKEN` | BotFather tokeni (majburiy) |
| `ADMIN_IDS` | Admin Telegram ID'lari, vergul bilan: `123,456` |
| `DATABASE_URL` | PostgreSQL ulanish manzili (Render'da avtomatik). Bo'sh bo'lsa SQLite ishlaydi |
| `DB_PATH` | SQLite fayl yo'li (standart: `bot.db`), faqat SQLite rejimida |

## 4. Docker (ixtiyoriy)

```bash
docker build -t portfolio-bot .
docker run -d --restart unless-stopped -e BOT_TOKEN=... -e ADMIN_IDS=... -e DATABASE_URL=... portfolio-bot
```

## 5. Kontent qo'shish (admin)

1. Botga `/admin` yuboring.
2. **➕ Yangi qo'shish** → bo'limni tanlang (Ilovalar / Saytlar / Videolar).
3. Nomini, tavsifini yozing.
4. Ilovalar bo'limida haqiqiy `.apk` faylini yuboring — bot uni havolasiz saqlaydi va foydalanuvchilarga yuklab olish uchun beradi. Boshqa bo'limlarda rasm, video yoki fayl yuboring.
5. APK yuborilmasa, havola yuboring (`https://...`) yoki o'tkazib yuboring.

Bot kontentni saqlaydi va darhol ko'rinishini sizga yuboradi. Bekor qilish uchun `/cancel`.

## Loyiha tuzilishi

```
bot.py           — bot kodi (hammasi bitta faylda)
schema.sql       — PostgreSQL jadvallari
requirements.txt — psycopg (PostgreSQL drayveri)
render.yaml      — Render Blueprint (worker + baza)
Dockerfile       — Docker uchun
.env.example     — sozlamalar namunasi
IDEAS.md         — keyingi rejalar va g'oyalar
```

## Eslatmalar

- Kontent o'chirilganda u bot katalogidan va ma'lumotlar bazasidan olib tashlanadi. Telegram serveridagi asl media faylni Bot API orqali butunlay o'chirib bo'lmaydi.
- Ma'lumotlar Render PostgreSQL'da saqlanadi. Muntazam zaxira (backup) oling: Render Dashboard → baza → **Backups**.
- Bot long polling bilan ishlaydi, shuning uchun domen yoki HTTPS sozlash shart emas.
