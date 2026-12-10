#!/usr/bin/env python3
"""Portfolio Telegram bot.

Foydalanuvchilar: ilovalar, saytlar va videolarni tugmalar orqali ko'radi.
Admin: /admin orqali yangi kontent qo'shadi, o'chiradi, hammaga xabar yuboradi.

Ma'lumot bazasi:
- DATABASE_URL berilgan bo'lsa — PostgreSQL (Render uchun), psycopg kerak.
- Aks holda — SQLite (DB_PATH fayli), lokal sinov uchun.
"""

import html
import json
import logging
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
ADMIN_IDS = {
    int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}
_configured_super_admins = {
    int(x) for x in os.environ.get("SUPER_ADMIN_IDS", "").split(",") if x.strip().isdigit()
}
# Eski sozlamalarda SUPER_ADMIN_IDS bo'lmasa, mavjud adminlar super admin bo'lib qoladi.
SUPER_ADMIN_IDS = _configured_super_admins or set(ADMIN_IDS)
ADMIN_IDS.update(SUPER_ADMIN_IDS)
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
DB_PATH = os.environ.get("DB_PATH", "bot.db")
USE_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
BASE_DIR = Path(__file__).resolve().parent

# "Men haqimda" matnini shu yerda o'zgartiring
ABOUT_TEXT = (
    "👤 <b>Men haqimda</b>\n\n"
    "Men dasturchiman. Shu yerda men yaratgan ilovalar, saytlar va videolar joylanadi.\n\n"
    "Batafsil ma'lumot uchun 📩 Aloqa orqali yozing."
)

WELCOME = (
    "Assalomu alaykum, {name}! 👋\n\n"
    "Bu yerda men yaratgan ilovalar, saytlar va videolar joylanadi.\n"
    "Bo'limni tanlang:"
)

KINDS = {"app": "📱 Ilovalar", "site": "🌐 Saytlar", "video": "🎬 Videolar"}

# media_type -> (Telegram metodi, maydon nomi)
MEDIA_METHODS = {
    "photo": ("sendPhoto", "photo"),
    "video": ("sendVideo", "video"),
    "document": ("sendDocument", "document"),
}

STEP_PROMPTS = {
    "add:desc": "📝 Tavsifini yozing (yoki o'tkazib yuboring):",
    "add:media": "📦 Ilova uchun haqiqiy .apk faylini yuboring. Boshqa bo'limlar uchun rasm, video yoki fayl yuborishingiz mumkin (yoki o'tkazib yuboring):",
    "add:link": "🔗 Havola yuboring, https:// bilan boshlansin (yoki o'tkazib yuboring):",
}

log = logging.getLogger("bot")
API = f"https://api.telegram.org/bot{BOT_TOKEN}/"


# ---------------------------------------------------------------- Telegram API

def api(method, **params):
    """Telegram Bot API chaqiruvi. Muvaffaqiyatli bo'lsa natijani, aks holda None."""
    params = {k: v for k, v in params.items() if v is not None}
    req = urllib.request.Request(
        API + method,
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as e:  # Telegram xatoni ham JSON bilan qaytaradi
        try:
            body = json.load(e)
        except ValueError:
            return None
    except (urllib.error.URLError, OSError, ValueError) as e:
        log.warning("%s: tarmoq xatosi: %s", method, e)
        return None

    if not body.get("ok"):
        log.warning("%s: %s", method, body.get("description"))
        return None
    return body["result"]


def esc(value):
    return html.escape(str(value or ""))


def btn(text, data):
    return {"text": text, "callback_data": data}


def say(chat_id, text, markup=None):
    return api(
        "sendMessage",
        chat_id=chat_id,
        text=text,
        parse_mode="HTML",
        reply_markup=markup,
        disable_web_page_preview=True,
    )


def show(chat_id, msg_id, text, markup):
    """Xabarni tahrirlaydi; bo'lmasa yangi xabar yuboradi (masalan, rasmli xabardan)."""
    if msg_id and api(
        "editMessageText",
        chat_id=chat_id,
        message_id=msg_id,
        text=text,
        parse_mode="HTML",
        reply_markup=markup,
        disable_web_page_preview=True,
    ):
        return
    say(chat_id, text, markup)


# ------------------------------------------------------------------- Database

class _Conn:
    """SQLite va PostgreSQL uchun bir xil interfeys.

    Kodda placeholder sifatida '?' ishlatiladi; PostgreSQL'da u '%s' ga almashtiriladi.
    """

    def __init__(self, con, pg):
        self.con = con
        self.pg = pg

    def execute(self, sql, params=()):
        if self.pg:
            sql = sql.replace("?", "%s")
        return self.con.execute(sql, params)


@contextmanager
def db():
    if USE_PG:
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    else:
        raw = sqlite3.connect(DB_PATH)
        raw.row_factory = sqlite3.Row
    con = _Conn(raw, USE_PG)
    try:
        yield con
        raw.commit()
    finally:
        raw.close()


SQLITE_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        first_name TEXT,
        username TEXT,
        joined_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        link TEXT,
        media_type TEXT,
        file_id TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS fsm (
        user_id INTEGER PRIMARY KEY,
        step TEXT,
        data TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS required_channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        channel_id TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL,
        invite_link TEXT NOT NULL
    )""",
]


def pg_schema_statements():
    """PostgreSQL sxemasi schema.sql fayldan o'qiladi (Render Shell'da ham ishlatish mumkin)."""
    text = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
    return [s.strip() for s in text.split(";") if s.strip()]


def init_db():
    statements = pg_schema_statements() if USE_PG else SQLITE_SCHEMA
    with db() as con:
        for stmt in statements:
            con.execute(stmt)
    log.info("Ma'lumot bazasi tayyor (%s)", "PostgreSQL" if USE_PG else "SQLite")


def save_user(user):
    with db() as con:
        con.execute(
            "INSERT INTO users (id, first_name, username) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET first_name=excluded.first_name, "
            "username=excluded.username",
            (user["id"], user.get("first_name", ""), user.get("username")),
        )


def get_items(kind):
    with db() as con:
        return con.execute(
            "SELECT * FROM items WHERE kind=? ORDER BY id DESC", (kind,)
        ).fetchall()


def get_all_items(limit=100, kind=None, media_type=None):
    with db() as con:
        if kind in KINDS:
            return con.execute(
                "SELECT * FROM items WHERE kind=? ORDER BY id DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
        if media_type:
            return con.execute(
                "SELECT * FROM items WHERE media_type=? ORDER BY id DESC LIMIT ?",
                (media_type, limit),
            ).fetchall()
        return con.execute(
            "SELECT * FROM items ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()


def get_item(item_id):
    with db() as con:
        return con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()


def add_item(kind, title, description, link, media_type, file_id):
    with db() as con:
        row = con.execute(
            "INSERT INTO items (kind, title, description, link, media_type, file_id) "
            "VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
            (kind, title, description, link, media_type, file_id),
        ).fetchone()
        return row["id"]


def delete_item(item_id):
    with db() as con:
        con.execute("DELETE FROM items WHERE id=?", (item_id,))

def update_item(item_id, title, description, link, media_type, file_id):
    with db() as con:
        con.execute(
            "UPDATE items SET title=?, description=?, link=?, media_type=?, file_id=? WHERE id=?",
            (title, description, link, media_type, file_id, item_id),
        )


def all_user_ids():
    with db() as con:
        return [r["id"] for r in con.execute("SELECT id FROM users")]


def stats():
    with db() as con:
        users = con.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        items = con.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]
    return users, items


def list_required_channels():
    with db() as con:
        return con.execute("SELECT * FROM required_channels ORDER BY id").fetchall()


def add_required_channel(channel_id, title, invite_link):
    with db() as con:
        con.execute(
            "INSERT INTO required_channels (channel_id, title, invite_link) VALUES (?, ?, ?)",
            (channel_id, title, invite_link),
        )


def delete_required_channel(channel_row_id):
    with db() as con:
        con.execute("DELETE FROM required_channels WHERE id=?", (channel_row_id,))


def get_state(uid):
    with db() as con:
        row = con.execute("SELECT step, data FROM fsm WHERE user_id=?", (uid,)).fetchone()
    if not row:
        return None, {}
    return row["step"], json.loads(row["data"] or "{}")


def set_state(uid, step, data=None):
    with db() as con:
        con.execute(
            "INSERT INTO fsm (user_id, step, data) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET step=excluded.step, data=excluded.data",
            (uid, step, json.dumps(data or {}, ensure_ascii=False)),
        )


def clear_state(uid):
    with db() as con:
        con.execute("DELETE FROM fsm WHERE user_id=?", (uid,))


# ------------------------------------------------------------------- Keyboards

BACK_ROW = [btn("🏠 Menyu", "menu")]
CANCEL_MARKUP = {"inline_keyboard": [[btn("❌ Bekor qilish", "adm:cancel")]]}
SKIP_MARKUP = {
    "inline_keyboard": [
        [btn("⏭ O'tkazib yuborish", "adm:skip")],
        [btn("❌ Bekor qilish", "adm:cancel")],
    ]
}


def menu_markup(uid):
    rows = [
        [btn("📱 Ilovalar", "cat:app"), btn("🌐 Saytlar", "cat:site")],
        [btn("🎬 Videolar", "cat:video")],
        [btn("👤 Men haqimda", "about"), btn("📩 Aloqa", "contact")],
    ]
    if uid in ADMIN_IDS:
        rows.append([btn("🛠 Admin kabineti", "adm")])
    return {"inline_keyboard": rows}


# ---------------------------------------------------------------- User screens

def welcome_text(user):
    return WELCOME.format(name=esc(user.get("first_name") or "do'st"))


def subscription_status(uid):
    """Barcha majburiy kanallarga a'zolikni tekshiradi."""
    missing = []
    for channel in list_required_channels():
        member = api("getChatMember", chat_id=channel["channel_id"], user_id=uid)
        if not member:
            missing.append(channel)
            continue
        status = member.get("status")
        is_member = status in ("creator", "administrator", "member")
        if status == "restricted":
            is_member = bool(member.get("is_member"))
        if not is_member:
            missing.append(channel)
    return missing


def send_subscription_prompt(chat_id, uid, missing=None, edit_message_id=None):
    missing = list_required_channels() if missing is None else missing
    rows = []
    for channel in missing:
        rows.append([{"text": "➕ " + channel["title"][:45], "url": channel["invite_link"]}])
    rows.append([btn("🔄 A'zolikni tekshirish", "sub:check")])
    markup = {"inline_keyboard": rows}
    message = (
        "🔒 <b>Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling.</b>\n\n"
        "Obuna bo'lgach, «A'zolikni tekshirish» tugmasini bosing."
    )
    if edit_message_id:
        show(chat_id, edit_message_id, message, markup)
    else:
        say(chat_id, message, markup)


def is_subscription_exempt(uid):
    return uid in ADMIN_IDS or uid in SUPER_ADMIN_IDS


def show_category(chat_id, msg_id, kind):
    items = get_items(kind)
    rows = [[btn(it["title"][:60], f"item:{it['id']}")] for it in items]
    rows.append(BACK_ROW)
    if items:
        text = f"<b>{KINDS[kind]}</b>\n\nBatafsil ko'rish uchun tanlang:"
    else:
        text = f"<b>{KINDS[kind]}</b>\n\nHozircha bu bo'limda kontent yo'q."
    show(chat_id, msg_id, text, {"inline_keyboard": rows})


def send_item(chat_id, item_id):
    it = get_item(item_id)
    if not it:
        return say(chat_id, "Bu kontent topilmadi yoki o'chirilgan.")

    caption = f"<b>{esc(it['title'][:150])}</b>"
    if it["description"]:
        caption += f"\n\n{esc(it['description'][:700])}"

    kb = []
    if it["link"]:
        kb.append([{"text": "🔗 Ochish", "url": it["link"]}])
    kb.append([btn("⬅️ Bo'lim", f"cat:{it['kind']}")])
    kb.append(BACK_ROW)
    markup = {"inline_keyboard": kb}

    if it["media_type"] in MEDIA_METHODS:
        method, field = MEDIA_METHODS[it["media_type"]]
        if api(
            method,
            chat_id=chat_id,
            caption=caption,
            parse_mode="HTML",
            reply_markup=markup,
            **{field: it["file_id"]},
        ):
            return
    say(chat_id, caption, markup)  # media yuborilmasa, oddiy matn


def show_about(chat_id, msg_id):
    show(chat_id, msg_id, ABOUT_TEXT, {"inline_keyboard": [BACK_ROW]})


# ----------------------------------------------------------------- Admin screens

def admin_menu(chat_id, msg_id=None, uid=None):
    rows = [
        [btn("➕ Yangi qo'shish", "adm:add")],
        [btn("📋 Kontentlar / o'chirish", "adm:list")],
        [btn("📣 Hammaga xabar", "adm:bcast")],
        [btn("📊 Statistika", "adm:stats")],
    ]
    # Super admin majburiy obuna kanallarini boshqaradi.
    rows.append([btn("🔒 Majburiy obuna", "adm:subs")]) if uid in SUPER_ADMIN_IDS else None
    rows.append(BACK_ROW)
    markup = {"inline_keyboard": rows}
    show(chat_id, msg_id, "🛠 <b>Admin kabineti</b>", markup)


def admin_add_kind(chat_id, msg_id):
    rows = [[btn(label, f"adm:kind:{k}")] for k, label in KINDS.items()]
    rows.append([btn("⬅️ Admin", "adm")])
    show(chat_id, msg_id, "Qaysi bo'limga qo'shamiz?", {"inline_keyboard": rows})


def admin_list(chat_id, msg_id):
    rows = []
    for kind, label in KINDS.items():
        count = len(get_all_items(limit=500, kind=kind))
        rows.append([btn(f"{label} · {count} ta", f"adm:list:{kind}")])
    rows.append([btn("🖼 Rasmlar", "adm:list:media:photo")])
    rows.append([btn("🎬 Videofayllar", "adm:list:media:video")])
    rows.append([btn("📎 Boshqa fayllar / APK", "adm:list:media:document")])
    rows.append([btn("🗂 Barcha kontentlar", "adm:list:all")])
    rows.append([btn("⬅️ Admin", "adm")])
    show(
        chat_id,
        msg_id,
        "📋 <b>Kontentlarni boshqarish</b>\\n\\nQaysi turdagi kontentni ko'rish yoki o'chirishni tanlang:",
        {"inline_keyboard": rows},
    )


def admin_list_kind(chat_id, msg_id, kind):
    if kind == "all":
        items = get_all_items(limit=100)
    elif kind.startswith("media:"):
        items = get_all_items(limit=100, media_type=kind.split(":", 1)[1])
    else:
        items = get_all_items(limit=100, kind=kind)
    labels = {"photo": "🖼 Rasm", "video": "🎬 Video", "document": "📎 Fayl"}
    rows = []
    for it in items:
        media_label = labels.get(it["media_type"], "🔗 Havola")
        kind_label = KINDS.get(it["kind"], it["kind"])
        title = (it["title"] or "Nomsiz")[:30]
        rows.append([
            btn(f"✏️ #{it['id']} · {title}", f"adm:edit:{it['id']}"),
            btn("🗑", f"adm:del:confirm:{it['id']}"),
        ])
    rows.append([btn("⬅️ Bo'limlar", "adm:list")])
    rows.append([btn("⬅️ Admin", "adm")])
    media_headings = {"media:photo": "Rasmlar", "media:video": "Videofayllar", "media:document": "Boshqa fayllar / APK"}
    heading = "Barcha kontentlar" if kind == "all" else media_headings.get(kind, KINDS.get(kind, "Kontentlar"))
    body = f"📋 <b>{heading}</b>\\n\\nO'chirish uchun kontentni tanlang.\\n"
    body += "Ro'yxatda oxirgi 100 ta element ko'rsatiladi." if items else "Bu bo'limda kontent yo'q."
    show(chat_id, msg_id, body, {"inline_keyboard": rows})


def admin_edit_start(uid, chat_id, item_id):
    item = get_item(item_id)
    if not item:
        return say(chat_id, "Bu kontent topilmadi yoki avval o'chirilgan.")
    data = {
        "item_id": item_id,
        "kind": item["kind"],
        "title": item["title"] or "",
        "description": item["description"] or "",
        "link": item["link"] or "",
        "media_type": item["media_type"],
        "file_id": item["file_id"],
    }
    set_state(uid, "edit:title", data)
    return say(
        chat_id,
        f"✏️ <b>{esc(item['title'])}</b> ni tahrirlash.\n\n"
        "Yangi nom yuboring. O'zgartirmaslik uchun /skip yozing.",
        CANCEL_MARKUP,
    )


def admin_confirm_delete(chat_id, msg_id, item_id):
    item = get_item(item_id)
    if not item:
        return show(chat_id, msg_id, "Bu kontent topilmadi yoki avval o'chirilgan.", {"inline_keyboard": [[btn("⬅️ Ro'yxat", "adm:list")]]})
    kind = KINDS.get(item["kind"], item["kind"])
    media = {"photo": "Rasm", "video": "Video", "document": "Fayl"}.get(item["media_type"], "Havola yoki matn")
    details = (
        "⚠️ <b>O'chirishni tasdiqlang</b>\\n\\n"
        f"🆔 ID: <code>{item['id']}</code>\\n"
        f"📂 Bo'lim: {esc(kind)}\\n"
        f"📎 Turi: {esc(media)}\\n"
        f"📝 Nomi: <b>{esc(item['title'])}</b>\\n\\n"
        "Bu element bot katalogidan olib tashlanadi."
    )
    rows = [
        [btn("🗑 Ha, o'chir", f"adm:del:yes:{item_id}")],
        [btn("↩️ Yo'q, qaytish", f"adm:list:{item['kind']}")],
    ]
    show(chat_id, msg_id, details, {"inline_keyboard": rows})


def admin_subscriptions(chat_id, msg_id=None, uid=None):
    if uid not in SUPER_ADMIN_IDS:
        return say(chat_id, "⛔ Bu bo'lim faqat Super Admin uchun.")
    channels = list_required_channels()
    rows = [[btn("➕ Kanal qo'shish", "adm:subs:add")]]
    for channel in channels:
        rows.append([btn("🗑 " + channel["title"][:42], f"adm:subs:del:{channel['id']}")])
    rows.append([btn("⬅️ Admin", "adm")])
    text = "🔒 <b>Majburiy obuna kanallari</b>\n\n"
    text += "Hozircha kanal qo'shilmagan." if not channels else f"Jami: {len(channels)} ta kanal. O'chirish uchun kanal tugmasini bosing."
    show(chat_id, msg_id, text, {"inline_keyboard": rows})


def admin_stats(chat_id, msg_id):
    users, items = stats()
    text = f"📊 <b>Statistika</b>\n\n👥 Foydalanuvchilar: {users}\n🗂 Kontentlar: {items}"
    show(chat_id, msg_id, text, {"inline_keyboard": [[btn("⬅️ Admin", "adm")]]})


def admin_step(uid, chat_id, msg=None, skip=False):
    """Admin qo'shish va xabar yuborish bosqichlari."""
    step, data = get_state(uid)
    msg = msg or {}
    text = (msg.get("text") or "").strip()
    skipped = skip or text == "/skip"

    if step == "edit:title":
        if text and text != "/skip":
            data["title"] = text[:150]
        set_state(uid, "edit:desc", data)
        return say(
            chat_id,
            "📝 Yangi tavsif yuboring. /skip — o'zgarishsiz qoldirish, /remove — tavsifni tozalash.",
            CANCEL_MARKUP,
        )

    if step == "edit:desc":
        if text == "/remove":
            data["description"] = ""
        elif text and text != "/skip":
            data["description"] = text[:700]
        set_state(uid, "edit:media", data)
        return say(
            chat_id,
            "🖼 Yangi rasm, 🎬 video yoki 📎 fayl yuboring. /skip — eskisini saqlash, /remove — mediani olib tashlash.",
            CANCEL_MARKUP,
        )

    if step == "edit:media":
        if text == "/remove":
            data["media_type"] = None
            data["file_id"] = None
        elif not skipped:
            if msg.get("photo"):
                data.update(media_type="photo", file_id=msg["photo"][-1]["file_id"])
            elif msg.get("video"):
                data.update(media_type="video", file_id=msg["video"]["file_id"])
            elif msg.get("document"):
                document = msg["document"]
                file_name = (document.get("file_name") or "").strip()
                if data.get("kind") == "app" and file_name and not file_name.lower().endswith(".apk"):
                    return say(chat_id, "Ilovalar bo'limi uchun .apk fayl yuboring yoki /skip yozing.", CANCEL_MARKUP)
                data.update(media_type="document", file_id=document["file_id"])
            else:
                return say(chat_id, "Rasm, video yoki fayl yuboring; eskisini saqlash uchun /skip yozing.", CANCEL_MARKUP)
        set_state(uid, "edit:link", data)
        return say(
            chat_id,
            "🔗 Yangi havola yuboring. /skip — eskisini saqlash, /remove — havolani olib tashlash.",
            CANCEL_MARKUP,
        )

    if step == "edit:link":
        if text == "/remove":
            data["link"] = ""
        elif not skipped:
            if not text.lower().startswith(("http://", "https://")):
                return say(chat_id, "Havola https:// bilan boshlanishi kerak. /skip yoki /remove ham mumkin.", CANCEL_MARKUP)
            data["link"] = text[:1000]
        update_item(
            data["item_id"],
            data["title"],
            data.get("description") or None,
            data.get("link") or None,
            data.get("media_type"),
            data.get("file_id"),
        )
        clear_state(uid)
        say(chat_id, f"✅ #{data['item_id']} kontent yangilandi.")
        send_item(chat_id, data["item_id"])
        return admin_menu(chat_id, uid=uid)

    if step == "add:title":
        if not text:
            return say(chat_id, "Iltimos, nomini matn ko'rinishida yuboring.", CANCEL_MARKUP)
        data["title"] = text[:150]
        set_state(uid, "add:desc", data)
        return say(chat_id, STEP_PROMPTS["add:desc"], SKIP_MARKUP)

    if step == "add:desc":
        data["description"] = "" if skipped else text[:700]
        set_state(uid, "add:media", data)
        return say(chat_id, STEP_PROMPTS["add:media"], SKIP_MARKUP)

    if step == "add:media":
        if not skipped:
            if msg.get("photo"):
                data.update(media_type="photo", file_id=msg["photo"][-1]["file_id"])
            elif msg.get("video"):
                data.update(media_type="video", file_id=msg["video"]["file_id"])
            elif msg.get("document"):
                document = msg["document"]
                file_name = (document.get("file_name") or "").strip()
                is_apk = data.get("kind") == "app" and file_name.lower().endswith(".apk")
                if data.get("kind") == "app" and file_name and not is_apk:
                    return say(
                        chat_id,
                        "⚠️ Ilovalar bo'limida .apk fayl yuboring. Masalan: mening-ilovam.apk",
                        SKIP_MARKUP,
                    )
                data.update(media_type="document", file_id=document["file_id"])
                if is_apk:
                    item_id = add_item(
                        data["kind"],
                        data["title"],
                        data.get("description") or None,
                        None,
                        data["media_type"],
                        data["file_id"],
                    )
                    clear_state(uid)
                    say(chat_id, f"✅ APK fayli saqlandi (ID: {item_id}). Foydalanuvchilar uni botdan fayl sifatida yuklab olishi mumkin.")
                    send_item(chat_id, item_id)
                    return admin_menu(chat_id, uid=uid)
            else:
                return say(chat_id, "Rasm, video yoki fayl yuboring, yoki o'tkazib yuboring.", SKIP_MARKUP)
        set_state(uid, "add:link", data)
        return say(chat_id, STEP_PROMPTS["add:link"], SKIP_MARKUP)

    if step == "add:link":
        link = None
        if not skipped:
            if not text.lower().startswith(("http://", "https://")):
                return say(chat_id, "Havola https:// bilan boshlanishi kerak.", SKIP_MARKUP)
            link = text
        item_id = add_item(
            data["kind"],
            data["title"],
            data.get("description") or None,
            link,
            data.get("media_type"),
            data.get("file_id"),
        )
        clear_state(uid)
        say(chat_id, f"✅ Saqlandi (ID: {item_id}). Ko'rinishi:")
        send_item(chat_id, item_id)
        return admin_menu(chat_id, uid=uid)

    if step == "sub:add:channel":
        channel_id = text.strip()
        if not channel_id or len(channel_id) > 100:
            return say(chat_id, "Kanal username'i (@kanal) yoki ID'sini (-100...) yuboring.", CANCEL_MARKUP)
        data["channel_id"] = channel_id
        set_state(uid, "sub:add:link", data)
        return say(
            chat_id,
            "🔗 Kanalga taklif havolasini yuboring. Ochiq kanal uchun «-» yuborsangiz, t.me havolasi avtomatik tuziladi.",
            CANCEL_MARKUP,
        )

    if step == "sub:add:link":
        invite_link = text.strip()
        if invite_link == "-" and data["channel_id"].startswith("@"):
            invite_link = "https://t.me/" + data["channel_id"][1:]
        if not invite_link.startswith(("https://t.me/", "http://t.me/", "https://telegram.me/")):
            return say(chat_id, "To'g'ri Telegram taklif havolasini yuboring yoki ochiq kanal uchun «-» yozing.", CANCEL_MARKUP)
        channel = api("getChat", chat_id=data["channel_id"])
        if not channel:
            return say(
                chat_id,
                "❌ Kanal topilmadi. @username yoki -100... ID ni qayta tekshiring.",
                CANCEL_MARKUP,
            )
        bot_info = api("getMe")
        bot_member = api(
            "getChatMember",
            chat_id=data["channel_id"],
            user_id=bot_info["id"] if bot_info else None,
        )
        if not bot_member or bot_member.get("status") not in ("creator", "administrator"):
            return say(
                chat_id,
                "⚠️ Avval botni shu kanalga administrator qilib qo'shing. "
                "A'zolikni tekshirish ishlashi uchun bot kanal administratori bo'lishi shart.",
                CANCEL_MARKUP,
            )
        try:
            add_required_channel(data["channel_id"], channel.get("title") or data["channel_id"], invite_link)
        except Exception:
            log.exception("Majburiy kanalni saqlashda xato")
            return say(chat_id, "❌ Kanal saqlanmadi. Bu kanal avval qo'shilgan bo'lishi mumkin.", CANCEL_MARKUP)
        clear_state(uid)
        return admin_subscriptions(chat_id, uid=uid)

    if step == "bcast":
        clear_state(uid)
        if not text:
            return say(chat_id, "Matn yuborilmadi. Bekor qilindi.")
        sent = 0
        for user_id in all_user_ids():
            # plain matn: foydalanuvchi yozgan belgilar HTML sifatida buzilmasin
            if api("sendMessage", chat_id=user_id, text=text):
                sent += 1
            time.sleep(0.05)  # Telegram limitiga tushmaslik uchun
        return say(chat_id, f"📣 Yuborildi: {sent} ta foydalanuvchi.")

    # kutilmagan holat — holatni tozalab, menyuga qaytaramiz
    clear_state(uid)
    admin_menu(chat_id, uid=uid)


# ---------------------------------------------------------------- Dispatchers

def on_message(msg):
    chat_id = msg["chat"]["id"]
    user = msg["from"]
    uid = user["id"]
    save_user(user)
    text = (msg.get("text") or "").strip()
    is_admin = uid in ADMIN_IDS

    if text.startswith("/start"):
        clear_state(uid)
        if not is_subscription_exempt(uid):
            missing = subscription_status(uid)
            if missing:
                return send_subscription_prompt(chat_id, uid, missing)
        return say(chat_id, welcome_text(user), menu_markup(uid))
    if text == "/cancel":
        clear_state(uid)
        return say(chat_id, "❌ Bekor qilindi.", menu_markup(uid))
    if text == "/admin" and is_admin:
        clear_state(uid)
        return admin_menu(chat_id, uid=uid)

    step, _ = get_state(uid)
    if not is_subscription_exempt(uid):
        missing = subscription_status(uid)
        if missing:
            return send_subscription_prompt(chat_id, uid, missing)

    if step == "contact":
        clear_state(uid)
        for admin_id in ADMIN_IDS:
            api("forwardMessage", chat_id=admin_id, from_chat_id=chat_id, message_id=msg["message_id"])
        return say(chat_id, "✅ Xabaringiz yuborildi. Tez orada javob beramiz.", {"inline_keyboard": [BACK_ROW]})
    if is_admin and step and (step.startswith("add:") or step.startswith("edit:") or step.startswith("sub:add:") or step == "bcast"):
        return admin_step(uid, chat_id, msg)

    say(chat_id, "Bosh menyu:", menu_markup(uid))


def on_callback(cb):
    uid = cb["from"]["id"]
    save_user(cb["from"])
    api("answerCallbackQuery", callback_query_id=cb["id"])

    msg = cb.get("message")
    if not msg:
        return
    chat_id, msg_id = msg["chat"]["id"], msg["message_id"]
    data = cb.get("data", "")
    is_admin = uid in ADMIN_IDS

    if data == "sub:check":
        if is_subscription_exempt(uid):
            show(chat_id, msg_id, welcome_text(cb["from"]), menu_markup(uid))
            return
        missing = subscription_status(uid)
        if missing:
            send_subscription_prompt(chat_id, uid, missing, edit_message_id=msg_id)
        else:
            show(chat_id, msg_id, welcome_text(cb["from"]), menu_markup(uid))
        return

    if not is_subscription_exempt(uid):
        missing = subscription_status(uid)
        if missing:
            send_subscription_prompt(chat_id, uid, missing, edit_message_id=msg_id)
            return

    if data == "menu":
        clear_state(uid)
        show(chat_id, msg_id, welcome_text(cb["from"]), menu_markup(uid))
    elif data.startswith("cat:") and data[4:] in KINDS:
        clear_state(uid)
        show_category(chat_id, msg_id, data[4:])
    elif data.startswith("item:"):
        send_item(chat_id, int(data[5:]))
    elif data == "about":
        clear_state(uid)
        show_about(chat_id, msg_id)
    elif data == "contact":
        set_state(uid, "contact")
        show(
            chat_id,
            msg_id,
            "📩 Xabaringizni yozing (matn, rasm yoki ovoz). Admin javob beradi.",
            {"inline_keyboard": [BACK_ROW]},
        )
    elif (data == "adm" or data.startswith("adm:")) and is_admin:
        admin_callback(uid, chat_id, msg_id, data)


def admin_callback(uid, chat_id, msg_id, data):
    if data == "adm":
        clear_state(uid)
        return admin_menu(chat_id, msg_id, uid=uid)
    if data == "adm:add":
        clear_state(uid)
        return admin_add_kind(chat_id, msg_id)
    if data.startswith("adm:kind:"):
        kind = data.split(":")[2]
        if kind not in KINDS:
            return
        set_state(uid, "add:title", {"kind": kind})
        return say(chat_id, "✏️ Nomini yozing:", CANCEL_MARKUP)
    if data == "adm:skip":
        return admin_step(uid, chat_id, {}, skip=True)
    if data == "adm:cancel":
        clear_state(uid)
        return admin_menu(chat_id, uid=uid)
    if data == "adm:list":
        return admin_list(chat_id, msg_id)
    if data.startswith("adm:list:media:"):
        return admin_list_kind(chat_id, msg_id, "media:" + data.split(":")[3])
    if data.startswith("adm:list:"):
        return admin_list_kind(chat_id, msg_id, data.split(":")[2])
    if data.startswith("adm:edit:"):
        item_id = int(data.rsplit(":", 1)[1])
        return admin_edit_start(uid, chat_id, item_id)
    if data.startswith("adm:del:confirm:"):
        return admin_confirm_delete(chat_id, msg_id, int(data.rsplit(":", 1)[1]))
    if data.startswith("adm:del:yes:"):
        item_id = int(data.rsplit(":", 1)[1])
        delete_item(item_id)
        return show(
            chat_id,
            msg_id,
            f"✅ #{item_id} kontent katalogdan o'chirildi.",
            {"inline_keyboard": [
                [btn("📋 Kontentlar", "adm:list")],
                [btn("⬅️ Admin", "adm")],
            ]},
        )
    if data == "adm:bcast":
        set_state(uid, "bcast")
        return say(chat_id, "📣 Hammaga yuboriladigan matnni yozing:", CANCEL_MARKUP)
    if data == "adm:stats":
        return admin_stats(chat_id, msg_id)
    if data == "adm:subs" and uid in SUPER_ADMIN_IDS:
        return admin_subscriptions(chat_id, msg_id, uid=uid)
    if data == "adm:subs:add" and uid in SUPER_ADMIN_IDS:
        set_state(uid, "sub:add:channel")
        return say(chat_id, "➕ Kanal username'i (@kanal) yoki ID'sini (-100...) yuboring. Bot kanal administratori bo'lishi shart.", CANCEL_MARKUP)
    if data.startswith("adm:subs:del:") and uid in SUPER_ADMIN_IDS:
        try:
            delete_required_channel(int(data.rsplit(":", 1)[1]))
        except (ValueError, TypeError):
            return say(chat_id, "Kanal ID'si noto'g'ri.")
        return admin_subscriptions(chat_id, msg_id, uid=uid)


# ---------------------------------------------------------------------- Main

class _HealthHandler(BaseHTTPRequestHandler):
    """Render Web Service port talab qiladi: har qanday GET ga 'ok' qaytaradi."""

    def do_GET(self):
        self._ok(send_body=True)

    def do_HEAD(self):
        self._ok(send_body=False)

    def _ok(self, send_body):
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def log_message(self, *args):  # har bir so'rov logini o'chiramiz
        pass


def _keep_alive(url):
    """Bepul servis 15 daqiqa so'rovsiz qolsa uxlaydi. Har 10 daqiqada o'zini chaqiramiz."""
    while True:
        time.sleep(600)
        try:
            urllib.request.urlopen(url.rstrip("/") + "/healthz", timeout=30).read()
        except Exception as e:  # tarmoq xatosi botni to'xtatmasin
            log.warning("keep-alive xatosi: %s", e)


def start_web_server():
    port = int(os.environ.get("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("Health server ishga tushdi: port %s", port)

    # Render web servislarida RENDER_EXTERNAL_URL avtomatik beriladi
    external = os.environ.get("RENDER_EXTERNAL_URL", "").strip()
    if external:
        threading.Thread(target=_keep_alive, args=(external,), daemon=True).start()
        log.info("Keep-alive yoqildi: %s", external)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not BOT_TOKEN:
        sys.exit("BOT_TOKEN o'rnatilmagan (environment variable).")
    if not ADMIN_IDS:
        log.warning("ADMIN_IDS bo'sh — admin kabineti ishlamaydi.")

    start_web_server()
    init_db()
    me = api("getMe")
    if not me:
        sys.exit("Token noto'g'ri yoki Telegram bilan aloqa yo'q.")
    log.info("@%s ishga tushdi", me["username"])

    offset = None
    while True:
        params = {"timeout": 30, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        updates = api("getUpdates", **params)
        if updates is None:
            time.sleep(3)
            continue
        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                if "message" in upd:
                    on_message(upd["message"])
                elif "callback_query" in upd:
                    on_callback(upd["callback_query"])
            except Exception:
                log.exception("Yangilanishni qayta ishlashda xato")


if __name__ == "__main__":
    main()
