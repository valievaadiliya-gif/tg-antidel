import os, psycopg2, threading, telebot, requests
import os, psycopg2, threading, telebot
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timedelta
from telebot.types import LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup

BOT_TOKEN = os.environ.get("BOT_TOKEN")
DB_URL = os.environ.get("DATABASE_URL")
ADMIN_ID = 1326803009
PRO_PRICE = 30
ADMIN_TEST_MODE = False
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
    if uid == ADMIN_ID and not ADMIN_TEST_MODE:
        return datetime.now() + timedelta(days=3650)
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT pro FROM users WHERE uid=%s", (uid,))
            r = cur.fetchone()
            if r and r[0]:
                dt = datetime.fromisoformat(r[0])
                if dt > datetime.now(): return dt
    return None

def get_admin_reply_kb():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("🛠 Админ-панель", "🧪 Тест-режим")
    kb.row("🏠 Главное меню")
    return kb

def get_main_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(f"⭐ Купить Pro на 30 дней ({PRO_PRICE} Stars)", callback_data="buy"))
    return kb

def send_admin_panel(chat_id):
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT info FROM conn")
            conns = cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM users")
            users_cnt = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM msgs")
            msgs_cnt = cur.fetchone()[0]
    conn_list = "\n".join([f"• {row[0]}" for row in conns]) if conns else "Пока никого нет"
    msg_text = (
        f"🛠 <b>Админ-панель (Neon DB)</b>\n\n"
        f"👥 Всего нажали Start: <b>{users_cnt}</b>\n"
        f"💾 Сообщений в кэше: <b>{msgs_cnt}</b>\n\n"
        f"🔌 <b>Подключили к бизнесу ({len(conns)}):</b>\n{conn_list}\n\n"
        f"🎁 Подарить Pro на 30 дней: <code>/givepro ID</code>"
    )
    bot.send_message(chat_id, msg_text, reply_markup=get_admin_reply_kb())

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
    text = (
        f"👋 <b>Бот-перехватчик готов!</b>{trial_msg}\n"
        f"<b>Твой статус:</b> {st}\n\n"
        f"📋 <b>Как работают статусы:</b>\n\n"
        f"🎁 <b>Пробный Pro (24 часа)</b> — выдаётся новичкам бесплатно, открыты все функции.\n\n"
        f"💎 <b>Статус Pro ({PRO_PRICE} Stars / 30 дней):</b>\n"
        f"• Перехват удалённых <b>фото и видео</b>\n"
        f"• Сохранение удалённых <b>кружков и голосовых</b>\n"
        f"• Перехват текста и истории изменений\n\n"
        f"🆓 <b>Базовый статус (когда Pro закончится):</b>\n"
        f"• Бот продолжит <b>бесплатно</b> присылать удалённый и изменённый <b>текст</b>\n"
        f"• Вместо фото, видео, кружков и голосовых будет приходить уведомление о скрытом медиа (продлить Pro можно в любой момент)\n\n"
        f"⚙️ <b>Как подключить (нужен Telegram Premium):</b>\n"
        f"<i>Настройки → Telegram для бизнеса → Чат-боты</i> (@antidel_guard_bot)"
    )
    bot.send_message(m.chat.id, text, reply_markup=get_main_kb())
    if uid == ADMIN_ID:
        bot.send_message(m.chat.id, "👑 <i>Нижняя панель управления активна</i>", reply_markup=get_admin_reply_kb())

@bot.message_handler(commands=["admin"])
def admin(m):
    if m.from_user.id == ADMIN_ID:
        send_admin_panel(m.chat.id)

@bot.message_handler(commands=["givepro"])
def givepro(m):
    if m.from_user.id != ADMIN_ID: return
    parts = m.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.send_message(m.chat.id, "⚠️ Напиши так: <code>/givepro 123456789</code>")
        return
    target_id = int(parts[1])
    cur_dt = get_pro_until(target_id) or datetime.now()
    until = (cur_dt + timedelta(days=30)).isoformat()
    with get_conn() as c:
        with c.cursor() as cur:
            cur.execute("INSERT INTO users VALUES (%s,%s,%s) ON CONFLICT (uid) DO UPDATE SET pro=%s", (target_id, until, f"ID {target_id}", until))
    bot.send_message(m.chat.id, f"✅ Выдан Pro на 30 дней пользователю <code>{target_id}</code>!")
    try:
        bot.send_message(target_id, "🎁 <b>Администратор подарил тебе статус Pro на 30 дней!</b>")
    except Exception:
        pass

@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.text in ["🛠 Админ-панель", "🧪 Тест-режим", "🏠 Главное меню"])
def admin_reply_buttons(m):
    global ADMIN_TEST_MODE
    if m.text == "🛠 Админ-панель":
        send_admin_panel(m.chat.id)
    elif m.text == "🏠 Главное меню":
        start(m)
    elif m.text == "🧪 Тест-режим":
        ADMIN_TEST_MODE = not ADMIN_TEST_MODE
        with get_conn() as con:
            with con.cursor() as cur:
                if ADMIN_TEST_MODE:
                    cur.execute("DELETE FROM users WHERE uid=%s", (ADMIN_ID,))
        state_txt = "ВКЛЮЧЕН (ты видишь бота глазами новичка)" if ADMIN_TEST_MODE else "ВЫКЛЮЧЕН (возвращен бесконечный админский Pro)"
        bot.send_message(m.chat.id, f"🧪 <b>Тест-режим {state_txt}</b>", reply_markup=get_admin_reply_kb())
        start(m)
@bot.message_handler(commands=["refund"])
def refund_stars(m):
    if m.from_user.id != ADMIN_ID: return
    parts = m.text.split()
    if len(parts) < 3:
        bot.send_message(m.chat.id, "⚠️ Напиши так:\n<code>/refund ID_юзера ID_операции</code>")
        return
    uid = int(parts[1].strip())
    charge_id = parts[2].strip()
    url = "https://" + "api.telegram.org" + "/bot" + BOT_TOKEN + "/refundStarPayment"
    res = requests.post(url, json={"user_id": uid, "telegram_payment_charge_id": charge_id}).json()
    if res.get("ok"):
        bot.send_message(m.chat.id, f"✅ <b>Звёзды успешно возвращены пользователю {uid}!</b>")
    else:
        bot.send_message(m.chat.id, f"❌ Ошибка возврата: <code>{res}</code>")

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
    if m.from_user and m.from_user.is_bot: return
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
        if m.from_user and m.from_user.is_bot: return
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
