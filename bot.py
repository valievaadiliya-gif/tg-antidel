import os, psycopg2, threading, telebot
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timedelta
from telebot.types import LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton

BOT_TOKEN = os.environ.get("BOT_TOKEN")
DB_URL = os.environ.get("DATABASE_URL")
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

def get_conn():
    return psycopg2.connect(DB_URL)

def init_db():
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS conn (cid TEXT PRIMARY KEY, oid BIGINT, info TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS users (uid BIGINT PRIMARY KEY, pro TEXT, info TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS msgs (cid TEXT, chid BIGINT, mid BIGINT, snd TEXT, txt TEXT, mt TEXT, fid TEXT, PRIMARY KEY (cid, chid, mid))")

def format_user(u):
    uname = f"@{u.username}" if u.username else "без юзернейма"
    return f"<a href='tg://user?id={u.id}'>{u.full_name}</a> ({uname}, <code>{u.id}</code>)"

def get_pro_until(uid):
    if uid == ADMIN_ID: return datetime.now() + timedelta(days=3650)
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT pro FROM users WHERE uid=%s", (uid,))
            r = cur.fetchone()
            if r and r[0]:
                dt = datetime.fromisoformat(r[0])
                if dt > datetime.now(): return dt
    return None

@bot.message_handler(commands=["start"])
def start(m):
    uid = m.from_user.id
    u_info = format_user(m.from_user)
    trial_msg = ""
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT pro FROM users WHERE uid=%s", (uid,))
            row = cur.fetchone()
            if not row:
                until = (datetime.now() + timedelta(hours=24)).isoformat()
                cur.execute("INSERT INTO users VALUES (%s,%s,%s)", (uid, until, u_info))
                trial_msg = "\n🎁 <b>Тебе активирован бесплатный Pro на 24 часа!</b>\n"
                if uid != ADMIN_ID:
                    bot.send_message(ADMIN_ID, f"👤 <b>Новый пользователь запустил бота:</b>\n{u_info}")
            else:
                cur.execute("UPDATE users SET info=%s WHERE uid=%s", (u_info, uid))

    pro_dt = get_pro_until(uid)
    st = f"✅ Pro (до {pro_dt.strftime('%d.%m %H:%M')})" if pro_dt else "❌ Базовый (только текст)"
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(f"⭐ Купить Pro на 30 дней ({PRO_PRICE} Stars)", callback_data="buy"))
    bot.send_message(m.chat.id, f"👋 <b>Бот-перехватчик готов!</b>{trial_msg}\n<b>Статус:</b> {st}\n\n<b>Как подключить (нужен Premium):</b>\n<i>Настройки → Telegram для бизнеса → Чат-боты</i> (@antidel_guard_bot)", reply_markup=kb)

@bot.message_handler(commands=["admin"])
def admin(m):
    if m.from_user.id != ADMIN_ID: return
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT info FROM conn")
            conns = cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM users")
            users_cnt = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM msgs")
            msgs_cnt = cur.fetchone()[0]
    
    conn_list = "\n".join([f"• {row[0]}" for row in conns]) if conns else "Пока никого нет"
    bot.send_message(
        m.chat.id,
        f"🛠 <b>Админ-панель (Neon DB)</b>\n\n"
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
    cur_dt = get_pro_until(m.from_user.id) or datetime.now()
    until = (cur_dt + timedelta(days=30)).isoformat()
    u_info = format_user(m.from_user)
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("INSERT INTO users VALUES (%s,%s,%s) ON CONFLICT (uid) DO UPDATE SET pro=%s, info=%s", (m.from_user.id, until, u_info, until, u_info))
    bot.send_message(m.chat.id, "🎉 <b>Оплата прошла!</b>\nPro продлен на 30 дней.")
    bot.send_message(ADMIN_ID, f"💰 <b>Новая оплата {PRO_PRICE} Stars!</b>\nОт: {u_info}")

@bot.my_chat_member_handler(func=lambda m: True)
def on_block(m):
    if m.new_chat_member.status == "kicked" and m.from_user.id != ADMIN_ID:
        bot.send_message(ADMIN_ID, f"🚫 <b>Пользователь заблокировал бота:</b>\n{format_user(m.from_user)}")

@bot.business_connection_handler(func=lambda c: True)
def b_conn(c):
    u_info = format_user(c.user)
    with get_conn() as con:
        with con.cursor() as cur:
            if c.is_enabled:
                cur.execute("INSERT INTO conn VALUES (%s,%s,%s) ON CONFLICT (cid) DO UPDATE SET oid=%s, info=%s", (c.id, c.user.id, u_info, c.user.id, u_info))
            else:
                cur.execute("DELETE FROM conn WHERE cid=%s", (c.id,))
    if c.is_enabled:
        bot.send_message(c.user.id, "✅ Подключено к бизнес-аккаунту!")
        if c.user.id != ADMIN_ID:
            bot.send_message(ADMIN_ID, f"🔌 <b>Новое подключение к бизнесу!</b>\nПользователь: {u_info}")
    else:
        if c.user.id != ADMIN_ID:
            bot.send_message(ADMIN_ID, f"❌ <b>Отключил бота от бизнеса:</b>\nПользователь: {u_info}")

@bot.business_message_handler(func=lambda m: True, content_types=["text","photo","voice","video_note","video"])
def b_msg(m):
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT oid FROM conn WHERE cid=%s", (m.business_connection_id,))
            r = cur.fetchone()
            if not r or r[0] == m.from_user.id: return
            mt, fid = None, None
            if m.photo: mt, fid = "photo", m.photo[-1].file_id
            elif m.voice: mt, fid = "voice", m.voice.file_id
            elif m.video_note: mt, fid = "video_note", m.video_note.file_id
            elif m.video: mt, fid = "video", m.video.file_id
            cur.execute("INSERT INTO msgs VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (cid, chid, mid) DO UPDATE SET txt=%s, mt=%s, fid=%s", (m.business_connection_id, m.chat.id, m.message_id, m.from_user.full_name, m.text or m.caption or "", mt, fid, m.text or m.caption or "", mt, fid))

@bot.edited_business_message_handler(func=lambda m: True)
def b_edit(m):
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT oid FROM conn WHERE cid=%s", (m.business_connection_id,))
            r = cur.fetchone()
            if not r: return
            cur.execute("SELECT snd, txt FROM msgs WHERE cid=%s AND chid=%s AND mid=%s", (m.business_connection_id, m.chat.id, m.message_id))
            mr = cur.fetchone()
            if mr:
                nt = m.text or m.caption or ""
                if not nt or nt == mr[1]: return
                bot.send_message(r[0], f"✏️ <b>Изменено</b> от <b>{mr[0]}</b>:\n<b>Было:</b> {mr[1] or '[медиа]'}\n<b>Стало:</b> {nt}")
                cur.execute("UPDATE msgs SET txt=%s WHERE cid=%s AND chid=%s AND mid=%s", (nt, m.business_connection_id, m.chat.id, m.message_id))

@bot.deleted_business_messages_handler(func=lambda d: True)
def b_del(d):
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT oid FROM conn WHERE cid=%s", (d.business_connection_id,))
            r = cur.fetchone()
            if not r: return
            pro = bool(get_pro_until(r[0]))
            for mid in d.message_ids:
                cur.execute("SELECT snd, txt, mt, fid FROM msgs WHERE cid=%s AND chid=%s AND mid=%s", (d.business_connection_id, d.chat.id, mid))
                mr = cur.fetchone()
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

init_db()
threading.Thread(target=run_web, daemon=True).start()
bot.infinity_polling(skip_pending=True)
