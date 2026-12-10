# G'oyalar va keyingi rejalar

Bu fayl botning yo'l xaritasi. Har bir bandni bajarganingizda `[x]` qilib belgilang.

## Siz so'ragan asosiy g'oyalar

- [x] Tugmali bot interfeysi (oddiy va chiroyli)
- [x] Ilovalar, saytlar, videolar bo'limlari
- [x] Admin kabineti: bot ichidan kontent qo'shish, tavsif va rasm/fayl yuklash
- [x] Havola ("🔗 Ochish") tugmasi
- [ ] Kontentni tahrirlash (nom, tavsif, havolani o'zgartirish) — hozir faqat o'chirish bor
- [ ] Bo'lim ichida tartib: qaysi kontent tepada turishini tanlash (`order` maydoni)
- [ ] Kontentga bir nechta rasm (albom) qo'shish

## Foydalanuvchi tajribasi (UX)

- [ ] Sahifalash: 10 tadan ko'rsatib, "Keyingisi ▶️" tugmasi
- [ ] Qidiruv: "🔍 Qidirish" tugmasi, nom bo'yicha topish
- [ ] Ko'rishlar soni: har bir kontent necha marta ochilganini ko'rsatish
- [ ] Yoqdi (❤️) tugmasi va ovozlar soni
- [ ] Ikki tilli interfeys (o'zbek / rus / ingliz) — foydalanuvchi tilini Telegram'dan olish
- [ ] Botni boshlashdan oldin bosh sahifa: eng so'nggi 3 ta kontent
- [ ] Animatsiyali yoki emoji bilan bezatilgan xush kelibsiz xabari
- [ ] "Ulashish" tugmasi: kontentni do'stlarga forward qilish

## Admin kabineti

- [x] O'chirishni tasdiqlash ("Ha, o'chir / Yo'q")
- [x] Kontentlarni bo'limlar bo'yicha alohida ko'rish va o'chirish (ilova, sayt, video)
- [x] Rasm, video va APK/boshqa fayllarni media turi bo'yicha alohida ko'rish va o'chirish
- [ ] Kontentni yashirish (draft/published) — tayyor bo'lmaganini ko'rsatmaslik uchun
- [ ] Foydalanuvchi xabarlariga bevosita javob berish (reply) — hozir faqat forward
- [ ] Statistika kengaytirilsin: eng ko'p ochilgan kontent, kunlik foydalanuvchilar
- [ ] Hammaga xabar: rasm va tugma bilan yuborish imkoniyati
- [ ] Ma'lumotlarni eksport qilish (CSV/JSON) — zaxira uchun
- [ ] Bir nechta admin va rollar (faqat ko'ruvchi / to'liq huquq)

## Texnik yaxshilashlar

- [ ] Long polling o'rniga webhook (serverda HTTPS bo'lsa, tezroq ishlaydi)
- [ ] Ma'lumotlar bazasini PostgreSQL ga o'tkazish (ko'p foydalanuvchi uchun)
- [ ] `bot.py` ni modullarga bo'lish: `handlers/`, `db.py`, `keyboards.py`
- [ ] Avtomatik testlar (pytest) — hozir faqat qo'lda sinalgan
- [ ] Log va xatolarni xabar qilish (adminga "bot xato berdi" xabari)
- [ ] Kundalik `bot.db` zaxira nusxasi (cron yoki systemd timer)
- [ ] GitHub Actions: `main` ga push qilinganda avtomatik Docker build va deploy

## Kengaytirilgan g'oyalar

- [ ] **Telegram Mini App**: botning ichida to'liq sayt ko'rinishidagi portfolio (kartochkalar, filtr, animatsiya)
- [ ] **Pullik ilovalar**: Telegram Stars orqali sotish (`sendInvoice`)
- [ ] **Majburiy obuna**: foydalanuvchi kanalga a'zo bo'lsagina kontentni ko'rsin
- [ ] **Buyurtma formasi**: "Men shunga o'xshash sayt xohlayman" — mijoz brifini bot orqali yig'ish
- [ ] **Sharhlar**: foydalanuvchilar har bir ilova uchun baho va izoh qoldirishi
- [ ] **Demo rejimi**: ilova ichida ishlaydigan demo havolasi, to'g'ridan-to'g'ri Telegram ichida ochiladigan
- [ ] **Kanal integratsiyasi**: yangi kontent qo'shilganda Telegram kanaliga avtomatik post
- [ ] **Ovozli xabar qabul qilish**: Aloqa orqali ovozli xabar yuborish (hozir matn, rasm, ovoz forward bo'ladi)

## Tavsiya etilgan navbat

1. Kontentni tahrirlash (nom, tavsif, rasm/video, APK va havola)
2. Sahifalash va qidiruv (kontent ko'paysa kerak bo'ladi)
3. CSV/JSON zaxira nusxa va tiklash
4. Ko'rishlar statistikasi va eng mashhur kontent
5. Telegram Mini App (portfolio uchun zamonaviy katalog)
6. Buyurtma formasi va yangi kontentni kanalga avtomatik joylash
