# Portfolio Telegram bot

Ilovalaringiz, saytlaringiz va videolaringizni Telegram botda tugmalar orqali ko'rsatadigan bot.
Admin kabineti orqali yangi kontentni bot ichidan qo'shasiz: nom, tavsif, rasm/video va havola.

Faqat Python 3.9+ standart kutubxonasi ishlatiladi — `pip install` kerak emas.

## Imkoniyatlar

- Bosh menyu: 📱 Ilovalar, 🌐 Saytlar, 🎬 Videolar, 👤 Men haqimda, 📩 Aloqa
- Har bir kontent: sarlavha, tavsif, rasm/video/fayl va "🔗 Ochish" tugmasi
- Admin kabineti (`/admin`):
  - ➕ Yangi qo'shish (bo'lim → nom → tavsif → media → havola)
  - 📋 Kontentlar ro'yxati va o'chirish
  - 📣 Hammaga xabar yuborish
  - 📊 Statistika
- 📩 Aloqa: foydalanuvchi yozgan xabar adminlarga forward qilinadi

## 1. Bot yaratish

1. Telegram'da [@BotFather](https://t.me/BotFather) ga `/newbot` yuboring va token oling.
2. O'zingizning Telegram ID'ingizni [@userinfobot](https://t.me/userinfobot) orqali biling.

## 2. Sozlash

```bash
cp .env.example .env
# .env ichida BOT_TOKEN va ADMIN_IDS ni to'ldiring
export $(grep -v '^#' .env | xargs)
python3 bot.py
```

Muhit o'zgaruvchilari:

| O'zgaruvchi | Vazifasi |
|---|---|
| `BOT_TOKEN` | BotFather bergan token (majburiy) |
| `ADMIN_IDS` | Admin Telegram ID'lari, vergul bilan: `123,456` |
| `DB_PATH` | SQLite fayl yo'li (standart: `bot.db`) |

## 3. Serverga joylash

**Variant A — Docker:**

```bash
docker build -t portfolio-bot .
docker run -d --restart unless-stopped \
  -e BOT_TOKEN=... -e ADMIN_IDS=... \
  -v portfolio-data:/data portfolio-bot
```

**Variant B — VPS + systemd:** `bot.py` va `.env` ni serverga qo'ying, so'ng
`/etc/systemd/system/portfolio-bot.service` yarating:

```ini
[Unit]
Description=Portfolio Telegram bot
After=network-online.target

[Service]
WorkingDirectory=/opt/portfolio-bot
EnvironmentFile=/opt/portfolio-bot/.env
ExecStart=/usr/bin/python3 bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Keyin: `systemctl enable --now portfolio-bot`.

## 4. Kontent qo'shish (admin)

1. Botga `/admin` yuboring.
2. **➕ Yangi qo'shish** → bo'limni tanlang (Ilovalar / Saytlar / Videolar).
3. Nomini, tavsifini yozing.
4. Rasm, video yoki fayl yuboring (yoki ⏭ o'tkazib yuboring).
5. Havola yuboring (`https://...`) yoki o'tkazib yuboring.

Bot kontentni saqlaydi va darhol ko'rinishini sizga yuboradi.

Bekor qilish uchun istalgan vaqtda `/cancel` yozing.

## Loyiha tuzilishi

```
bot.py          — bot kodi (hammasi bitta faylda)
.env.example    — sozlamalar namunasi
Dockerfile      — Docker uchun
IDEAS.md        — keyingi rejalar va g'oyalar
```

## Eslatmalar

- Ma'lumotlar `bot.db` (SQLite) faylida saqlanadi. Zaxira nusxasini muntazam oling.
- Kontentni o'chirish tasdiqlanmaydi — ehtiyot bo'ling.
- Bot long polling bilan ishlaydi, ya'ni alohida domen yoki HTTPS sertifikat shart emas.
