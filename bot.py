import os, sqlite3, threading, telebot
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timedelta
from telebot.types import LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = 1326803009
PRO_PRICE = 25
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

class PingHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is alive!")

def run_web():
    port = int(os.environ.get("PORT", 8080))
    HTTPServer(("0.0.0.0", port), PingHandler).serve_forever()

def db():
    c = sqlite3.connect("bot_data.db")
    c.execute("CREATE TABLE IF NOT EXISTS conn (cid TEXT PRIMARY KEY, oid INT, info TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS users (uid INT PRIMARY KEY, pro TEXT, info TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS msgs (cid TEXT, chid INT, mid INT, snd TEXT, txt TEXT, mt TEXT, fid TEXT, PRIMARY KEY (cid, chid, mid))")
    return c

def format_user(u):
    uname = f"@{u.username}" if u.username else "без юзернейма"
    return f"<a href='tg://user?id={u.id}'>{u.full_name}</a> ({uname}, <code>{u.id}</code>)"

def get_pro_until(uid):
    if uid == ADMIN_ID: return datetime.now() + timedelta(days=3650)
    r = db().execute("SELECT pro FROM users WHERE uid=?", (uid,)).fetchone()
    if r and r[0]:
        dt = datetime.fromisoformat(r[0])
        if dt > datetime.now(): return dt
    return None

@bot.message_handler(commands=["start"])
def start(m):
    uid = m.from_user.id
    u_info = format_user(m.from_user)
    trial_msg = ""
    with db() as c:
        row = c.execute("SELECT pro FROM users WHERE uid=?", (uid,)).fetchone()
        if not row:
            until = (datetime.now() + timedelta(hours=24)).isoformat()
            c.execute("INSERT INTO users VALUES (?,?,?)", (uid, until, u_info))
            trial_msg = "\n🎁 <b>Тебе активирован бесплатный Pro на 24 часа!</b>\n"
            if uid != ADMIN_ID:
                bot.send_message(ADMIN_ID, f"👤 <b>Новый пользователь запустил бота:</b>\n{u_info}")
        else:
            c.execute("UPDATE users SET info=? WHERE uid=?", (u_info, uid))

    pro_dt = get_pro_until(uid)
    st = f"✅ Pro (до {pro_dt.strftime('%d.%m %H:%M')})" if pro_dt else "❌ Базовый (только текст)"
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(f"⭐ Купить Pro на 30 дней ({PRO_PRICE} Stars)", callback_data="buy"))
    bot.send_message(m.chat.id, f"👋 <b>Бот-перехватчик готов!</b>{trial_msg}\n<b>Статус:</b> {st}\n\n<b>Как подключить (нужен Premium):</b>\n<i>Настройки → Telegram для бизнеса → Чат-боты</i> (@antidel_guard_bot)", reply_markup=kb)

@bot.message_handler(commands=["admin"])
def admin(m):
    if m.from_user.id != ADMIN_ID: return
    c = db()
    conns = c.execute("SELECT info FROM conn").fetchall()
    users_cnt = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    msgs_cnt = c.execute("SELECT COUNT(*) FROM msgs").fetchone()[0]
    
    conn_list = "\n".join([f"• {row[0]}" for row in conns]) if conns else "Пока никого нет"
    bot.send_message(
        m.chat.id,
        f"🛠 <b>Админ-панель</b>\n\n"
        f"👥 Всего нажали Start: <b>{users_cnt}</b>\n"
        f"💾 Сообщений в кэше: <b>{msgs_cnt}</b>\n\n"
        f"🔌 <b>Подключили к бизнесу ({len(conns)}):</b>\n{conn_list}"
    )

@bot.callback_query_handler(func=lambda c: c.data == "buy")
def buy(c):
    bot.answer_callback_query(c.id)
    bot.send_invoice(c.from_user.id, "Pro на 30 дней", "Перехват удаленных фото, кружков и голосовых", "pro30", "", "XTR", [LabeledPrice("Pro", PRO_PRICE)])

@bot.pre_checkout_query_handler(func=lambda q: True)
def pre(q): bot.answer_pre_checkout_query(q.id, ok=True)

@bot.message_handler(content_types=["successful_payment"])
def paid(m):
    cur = get_pro_until(m.from_user.id) or datetime.now()
    until = (cur + timedelta(days=30)).isoformat()
    u_info = format_user(m.from_user)
    with db() as c: c.execute("INSERT OR REPLACE INTO users VALUES (?,?,?)", (m.from_user.id, until, u_info))
    bot.send_message(m.chat.id, "🎉 <b>Оплата прошла!</b>\nPro продлен на 30 дней.")
    bot.send_message(ADMIN_ID, f"💰 <b>Новая оплата {PRO_PRICE} Stars!</b>\nОт: {u_info}")

@bot.business_connection_handler(func=lambda c: True)
def b_conn(c):
    u_info = format_user(c.user)
    with db() as con:
        if c.is_enabled:
            con.execute("INSERT OR REPLACE INTO conn VALUES (?,?,?)", (c.id, c.user.id, u_info))
        else:
            con.execute("DELETE FROM conn WHERE cid=?", (c.id,))
    if c.is_enabled:
        bot.send_message(c.user.id, "✅ Подключено к бизнес-аккаунту!")
        if c.user.id != ADMIN_ID:
            bot.send_message(ADMIN_ID, f"🔌 <b>Новое подключение к бизнесу!</b>\nПользователь: {u_info}")

@bot.business_message_handler(func=lambda m: True, content_types=["text","photo","voice","video_note","video"])
def b_msg(m):
    with db() as c:
        r = c.execute("SELECT oid FROM conn WHERE cid=?", (m.business_connection_id,)).fetchone()
        if not r or r[0] == m.from_user.id: return
        mt, fid = None, None
        if m.photo: mt, fid = "photo", m.photo[-1].file_id
        elif m.voice: mt, fid = "voice", m.voice.file_id
        elif m.video_note: mt, fid = "video_note", m.video_note.file_id
        elif m.video: mt, fid = "video", m.video.file_id
        c.execute("INSERT OR REPLACE INTO msgs VALUES (?,?,?,?,?,?,?)", (m.business_connection_id, m.chat.id, m.message_id, m.from_user.full_name, m.text or m.caption or "", mt, fid))

@bot.edited_business_message_handler(func=lambda m: True)
def b_edit(m):
    with db() as c:
        r = c.execute("SELECT oid FROM conn WHERE cid=?", (m.business_connection_id,)).fetchone()
        if not r: return
        mr = c.execute("SELECT snd, txt FROM msgs WHERE cid=? AND chid=? AND mid=?", (m.business_connection_id, m.chat.id, m.message_id)).fetchone()
        if mr:
            nt = m.text or m.caption or "[медиа]"
            bot.send_message(r[0], f"✏️ <b>Изменено</b> от <b>{mr[0]}</b>:\n<b>Было:</b> {mr[1]}\n<b>Стало:</b> {nt}")
            c.execute("UPDATE msgs SET txt=? WHERE cid=? AND chid=? AND mid=?", (nt, m.business_connection_id, m.chat.id, m.message_id))

@bot.deleted_business_messages_handler(func=lambda d: True)
def b_del(d):
    with db() as c:
        r = c.execute("SELECT oid FROM conn WHERE cid=?", (d.business_connection_id,)).fetchone()
        if not r: return
        pro = bool(get_pro_until(r[0]))
        for mid in d.message_ids:
            mr = c.execute("SELECT snd, txt, mt, fid FROM msgs WHERE cid=? AND chid=? AND mid=?", (d.business_connection_id, d.chat.id, mid)).fetchone()
            if not mr: continue
            h = f"🗑 <b>Удалено</b> от <b>{mr[0]}</b>:\n"
            if mr[2] and not pro:
                bot.send_message(r[0], f"{h}🔒 <i>Медиа ({mr[2]}). Купите Pro за {PRO_PRICE} Stars, чтобы увидеть!</i>")
                continue
            if mr[2] == "photo": bot.send_photo(r[0], mr[3], caption=h+mr[1])
            elif mr[2] == "voice": bot.send_voice(r[0], mr[3], caption=h+mr[1])
            elif mr[2] == "video_note":
                bot.send_message(r[0], h)
                bot.send_video_note(r[0], mr[3])
            elif mr[2] == "video": bot.send_video(r[0], mr[3], caption=h+mr[1])
            else: bot.send_message(r[0], h+mr[1])

threading.Thread(target=run_web, daemon=True).start()
bot.infinity_polling(skip_pending=True)
