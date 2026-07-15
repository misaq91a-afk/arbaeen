import os
import io
import csv
import sqlite3
import logging
from datetime import datetime

from telegram import (
    Update, ReplyKeyboardMarkup, ReplyKeyboardRemove,
    InlineKeyboardButton, InlineKeyboardMarkup
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ConversationHandler,
    ContextTypes, filters, CallbackQueryHandler
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- Config ----------
BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_IDS = [int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()]
DB_PATH = os.environ.get("DB_PATH", "arbaeen.db")

# ---------- Database ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT,
            name TEXT,
            national_id TEXT,
            phone TEXT,
            details TEXT,
            capacity INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def add_submission(type_, name, national_id, phone, details, capacity=0):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO submissions (type,name,national_id,phone,details,capacity,created_at) VALUES (?,?,?,?,?,?,?)",
        (type_, name, national_id, phone, details, capacity, datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    conn.commit()
    rec_id = c.lastrowid
    conn.close()
    return rec_id

def get_stats():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT type, COUNT(*), COALESCE(SUM(capacity),0) FROM submissions GROUP BY type")
    rows = c.fetchall()
    conn.close()
    return {r[0]: (r[1], r[2]) for r in rows}

def get_all():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT type,name,national_id,phone,details,capacity,created_at FROM submissions ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    return rows

# ---------- Conversation states ----------
(
    MAIN_MENU,
    MOKEB_NAME, MOKEB_MANAGER, MOKEB_NATID, MOKEB_PHONE, MOKEB_LOCATION, MOKEB_CAPACITY, MOKEB_FACILITIES,
    VEH_NAME, VEH_NATID, VEH_PHONE, VEH_TYPE, VEH_PLATE, VEH_CAPACITY,
    KHADEM_NAME, KHADEM_NATID, KHADEM_PHONE, KHADEM_SKILLS, KHADEM_LOCATION, KHADEM_DATES,
) = range(19)

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["🏕 ثبت موکب", "🚗 ثبت خودرو"],
        ["🤝 ثبت خادم افتخاری"],
        ["📊 آمار کلی", "ℹ️ راهنما"],
    ],
    resize_keyboard=True
)

SKILL_OPTIONS = ["پزشکی", "پذیرایی", "نظافت", "امنیت", "فنی/تاسیسات", "حمل و نقل", "فرهنگی"]

WELCOME = (
    "🕌 سلام و خوش آمدید\n"
    "به سامانه جامع نذر خدمت ستاد مردمی اربعین شهرستان گیلانغرب خوش آمدید.\n\n"
    "یکی از گزینه‌های زیر را انتخاب کنید:"
)

def gen_code(national_id: str) -> str:
    nid = (national_id or "").strip()
    return "GH-" + (nid[:4] if nid else "0000")

# ---------- Entry ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(WELCOME, reply_markup=MAIN_KEYBOARD)
    return MAIN_MENU

async def main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🏕 ثبت موکب":
        await update.message.reply_text("نام موکب را وارد کنید:", reply_markup=ReplyKeyboardRemove())
        return MOKEB_NAME
    elif text == "🚗 ثبت خودرو":
        await update.message.reply_text("نام و نام خانوادگی مسئول خودرو را وارد کنید:", reply_markup=ReplyKeyboardRemove())
        return VEH_NAME
    elif text == "🤝 ثبت خادم افتخاری":
        await update.message.reply_text("نام و نام خانوادگی خود را وارد کنید:", reply_markup=ReplyKeyboardRemove())
        return KHADEM_NAME
    elif text == "📊 آمار کلی":
        await show_stats(update, context)
        return MAIN_MENU
    elif text == "ℹ️ راهنما":
        await update.message.reply_text(
            "این سامانه برای ثبت موکب، خودرو و خادم افتخاری در ایام اربعین حسینی طراحی شده است.\n"
            "برای شروع دوباره /start را بزنید. برای لغو یک ثبت‌نام در حال انجام /cancel را بزنید.",
            reply_markup=MAIN_KEYBOARD
        )
        return MAIN_MENU
    else:
        await update.message.reply_text("لطفاً یکی از گزینه‌های منو را انتخاب کنید.", reply_markup=MAIN_KEYBOARD)
        return MAIN_MENU

# ---------- موکب flow ----------
async def mokeb_name(update, context):
    context.user_data['mokeb_name'] = update.message.text
    await update.message.reply_text("نام مسئول موکب را وارد کنید:")
    return MOKEB_MANAGER

async def mokeb_manager(update, context):
    context.user_data['mokeb_manager'] = update.message.text
    await update.message.reply_text("کد ملی مسئول موکب را وارد کنید:")
    return MOKEB_NATID

async def mokeb_natid(update, context):
    context.user_data['mokeb_natid'] = update.message.text
    await update.message.reply_text("شماره تماس را وارد کنید:")
    return MOKEB_PHONE

async def mokeb_phone(update, context):
    context.user_data['mokeb_phone'] = update.message.text
    await update.message.reply_text("آدرس یا محل استقرار موکب را وارد کنید:")
    return MOKEB_LOCATION

async def mokeb_location(update, context):
    context.user_data['mokeb_location'] = update.message.text
    await update.message.reply_text("ظرفیت پذیرایی روزانه (تعداد نفر) را وارد کنید:")
    return MOKEB_CAPACITY

async def mokeb_capacity(update, context):
    txt = update.message.text.strip()
    if not txt.isdigit():
        await update.message.reply_text("لطفاً فقط عدد وارد کنید:")
        return MOKEB_CAPACITY
    context.user_data['mokeb_capacity'] = int(txt)
    await update.message.reply_text("امکانات موکب را وارد کنید (مثلاً: اسکان، پذیرایی، درمانی) — با کاما جدا کنید:")
    return MOKEB_FACILITIES

async def mokeb_facilities(update, context):
    facilities = update.message.text
    d = context.user_data
    details = f"مسئول: {d['mokeb_manager']} | مکان: {d['mokeb_location']} | ظرفیت: {d['mokeb_capacity']} نفر | امکانات: {facilities}"
    rec_id = add_submission('mokeb', d['mokeb_name'], d['mokeb_natid'], d['mokeb_phone'], details, d['mokeb_capacity'])
    await send_card(update, context, '🏕 موکب', d['mokeb_name'], d['mokeb_natid'], rec_id)
    await notify_admins(context, 'موکب جدید ثبت شد', d['mokeb_name'], details, d['mokeb_phone'])
    context.user_data.clear()
    await update.message.reply_text(WELCOME, reply_markup=MAIN_KEYBOARD)
    return MAIN_MENU

# ---------- خودرو flow ----------
async def veh_name(update, context):
    context.user_data['veh_name'] = update.message.text
    await update.message.reply_text("کد ملی را وارد کنید:")
    return VEH_NATID

async def veh_natid(update, context):
    context.user_data['veh_natid'] = update.message.text
    await update.message.reply_text("شماره تماس را وارد کنید:")
    return VEH_PHONE

async def veh_phone(update, context):
    context.user_data['veh_phone'] = update.message.text
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("سواری", callback_data="veh_type_سواری")],
        [InlineKeyboardButton("مینی‌بوس", callback_data="veh_type_مینی‌بوس")],
        [InlineKeyboardButton("اتوبوس", callback_data="veh_type_اتوبوس")],
        [InlineKeyboardButton("وانت/کامیونت", callback_data="veh_type_وانت")],
    ])
    await update.message.reply_text("نوع خودرو را انتخاب کنید:", reply_markup=kb)
    return VEH_TYPE

async def veh_type_cb(update, context):
    query = update.callback_query
    await query.answer()
    veh_type = query.data.replace("veh_type_", "")
    context.user_data['veh_type'] = veh_type
    await query.edit_message_text(f"نوع انتخاب‌شده: {veh_type}")
    await context.bot.send_message(chat_id=query.message.chat_id, text="شماره پلاک خودرو را وارد کنید:")
    return VEH_PLATE

async def veh_plate(update, context):
    context.user_data['veh_plate'] = update.message.text
    await update.message.reply_text("ظرفیت خودرو (تعداد نفر) را وارد کنید:")
    return VEH_CAPACITY

async def veh_capacity(update, context):
    txt = update.message.text.strip()
    if not txt.isdigit():
        await update.message.reply_text("لطفاً فقط عدد وارد کنید:")
        return VEH_CAPACITY
    context.user_data['veh_capacity'] = int(txt)
    d = context.user_data
    details = f"نوع: {d['veh_type']} | پلاک: {d['veh_plate']} | ظرفیت: {d['veh_capacity']}"
    rec_id = add_submission('vehicle', d['veh_name'], d['veh_natid'], d['veh_phone'], details, d['veh_capacity'])
    await send_card(update, context, '🚗 خودرو', d['veh_name'], d['veh_natid'], rec_id)
    await notify_admins(context, 'خودرو جدید ثبت شد', d['veh_name'], details, d['veh_phone'])
    context.user_data.clear()
    await update.message.reply_text(WELCOME, reply_markup=MAIN_KEYBOARD)
    return MAIN_MENU

# ---------- خادم flow ----------
async def khadem_name(update, context):
    context.user_data['khadem_name'] = update.message.text
    await update.message.reply_text("کد ملی خود را وارد کنید:")
    return KHADEM_NATID

async def khadem_natid(update, context):
    context.user_data['khadem_natid'] = update.message.text
    await update.message.reply_text("شماره موبایل خود را وارد کنید:")
    return KHADEM_PHONE

def build_skills_keyboard(selected):
    rows = []
    for s in SKILL_OPTIONS:
        mark = "✅ " if s in selected else ""
        rows.append([InlineKeyboardButton(mark + s, callback_data="skill_" + s)])
    rows.append([InlineKeyboardButton("✔️ تایید و ادامه", callback_data="skill_done")])
    return InlineKeyboardMarkup(rows)

async def khadem_phone(update, context):
    context.user_data['khadem_phone'] = update.message.text
    context.user_data['khadem_skills'] = set()
    await update.message.reply_text(
        "مهارت‌های خود را انتخاب کنید (چند گزینه ممکن است). بعد از انتخاب همه موارد، روی «تایید» بزنید:",
        reply_markup=build_skills_keyboard(set())
    )
    return KHADEM_SKILLS

async def khadem_skills_cb(update, context):
    query = update.callback_query
    await query.answer()
    data = query.data
    selected = context.user_data.get('khadem_skills', set())
    if data == "skill_done":
        if not selected:
            await query.answer("حداقل یک مهارت انتخاب کنید.", show_alert=True)
            return KHADEM_SKILLS
        context.user_data['khadem_skills'] = selected
        await query.edit_message_text("مهارت‌ها ثبت شد: " + "، ".join(selected))
        await context.bot.send_message(chat_id=query.message.chat_id, text="محل خدمت مورد نظر خود را وارد کنید:")
        return KHADEM_LOCATION
    else:
        skill = data.replace("skill_", "")
        if skill in selected:
            selected.remove(skill)
        else:
            selected.add(skill)
        context.user_data['khadem_skills'] = selected
        await query.edit_message_reply_markup(reply_markup=build_skills_keyboard(selected))
        return KHADEM_SKILLS

async def khadem_location(update, context):
    context.user_data['khadem_location'] = update.message.text
    await update.message.reply_text("بازه زمانی آمادگی خدمت را وارد کنید (مثلاً: ۱۸ تا ۲۲ صفر):")
    return KHADEM_DATES

async def khadem_dates(update, context):
    context.user_data['khadem_dates'] = update.message.text
    d = context.user_data
    skills = "، ".join(d.get('khadem_skills', []))
    details = f"مهارت‌ها: {skills} | محل خدمت: {d['khadem_location']} | بازه: {d['khadem_dates']}"
    rec_id = add_submission('khadem', d['khadem_name'], d['khadem_natid'], d['khadem_phone'], details)
    await send_card(update, context, '🤝 خادم افتخاری', d['khadem_name'], d['khadem_natid'], rec_id)
    await notify_admins(context, 'خادم جدید ثبت شد', d['khadem_name'], details, d['khadem_phone'])
    context.user_data.clear()
    await update.message.reply_text(WELCOME, reply_markup=MAIN_KEYBOARD)
    return MAIN_MENU

# ---------- کارت تاییدیه + اطلاع به ادمین ----------
async def send_card(update, context, type_display, name, national_id, rec_id):
    code = gen_code(national_id)
    now = datetime.now().strftime("%Y/%m/%d - %H:%M")
    card = (
        "🎫 ─────────────────\n"
        "  کارت ثبت‌نام نذر خدمت\n"
        "  ستاد مردمی اربعین گیلانغرب\n"
        "─────────────────\n"
        f"نوع: {type_display}\n"
        f"نام: {name}\n"
        f"کد رهگیری: {code}-{rec_id}\n"
        f"تاریخ ثبت: {now}\n"
        "─────────────────\n"
        "🙏 خدا شما را در این نذر عزیز یاری کند."
    )
    chat_id = update.effective_chat.id
    await context.bot.send_message(chat_id=chat_id, text=card)

async def notify_admins(context, title, name, details, phone):
    if not ADMIN_IDS:
        return
    text = f"🔔 {title}\nنام: {name}\nتماس: {phone}\n{details}"
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(chat_id=admin_id, text=text)
        except Exception as e:
            logger.warning(f"Could not notify admin {admin_id}: {e}")

# ---------- آمار و خروجی (ادمین) ----------
async def show_stats(update, context):
    total = get_stats()
    text = "📊 آمار کلی ثبت‌نام‌ها:\n\n"
    text += f"🏕 موکب: {total.get('mokeb', (0, 0))[0]} مورد | ظرفیت کل: {total.get('mokeb', (0, 0))[1]} نفر\n"
    text += f"🚗 خودرو: {total.get('vehicle', (0, 0))[0]} مورد | ظرفیت کل: {total.get('vehicle', (0, 0))[1]}\n"
    text += f"🤝 خادم: {total.get('khadem', (0, 0))[0]} نفر\n"
    await update.message.reply_text(text)

async def export_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("این دستور فقط برای مدیران در دسترس است.")
        return
    rows = get_all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["نوع", "نام", "کد ملی", "تماس", "جزئیات", "ظرفیت", "تاریخ ثبت"])
    for r in rows:
        writer.writerow(r)
    data = output.getvalue().encode('utf-8-sig')
    bio = io.BytesIO(data)
    bio.name = "گزارش_نذر_خدمت.csv"
    await context.bot.send_document(chat_id=update.effective_chat.id, document=bio)

async def cancel(update, context):
    context.user_data.clear()
    await update.message.reply_text("عملیات لغو شد.", reply_markup=MAIN_KEYBOARD)
    return MAIN_MENU

# ---------- Main ----------
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            MAIN_MENU: [MessageHandler(filters.TEXT & ~filters.COMMAND, main_menu)],

            MOKEB_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_name)],
            MOKEB_MANAGER: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_manager)],
            MOKEB_NATID: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_natid)],
            MOKEB_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_phone)],
            MOKEB_LOCATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_location)],
            MOKEB_CAPACITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_capacity)],
            MOKEB_FACILITIES: [MessageHandler(filters.TEXT & ~filters.COMMAND, mokeb_facilities)],

            VEH_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, veh_name)],
            VEH_NATID: [MessageHandler(filters.TEXT & ~filters.COMMAND, veh_natid)],
            VEH_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, veh_phone)],
            VEH_TYPE: [CallbackQueryHandler(veh_type_cb, pattern="^veh_type_")],
            VEH_PLATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, veh_plate)],
            VEH_CAPACITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, veh_capacity)],

            KHADEM_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, khadem_name)],
            KHADEM_NATID: [MessageHandler(filters.TEXT & ~filters.COMMAND, khadem_natid)],
            KHADEM_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, khadem_phone)],
            KHADEM_SKILLS: [CallbackQueryHandler(khadem_skills_cb, pattern="^skill_")],
            KHADEM_LOCATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, khadem_location)],
            KHADEM_DATES: [MessageHandler(filters.TEXT & ~filters.COMMAND, khadem_dates)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("export", export_cmd))

    app.run_polling()

if __name__ == "__main__":
    main()
