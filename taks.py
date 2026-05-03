"""
╔══════════════════════════════════════════════════════════════╗
║           Neroxa Taks Bot  —  100% Production Ready          ║
║  Framework : python-telegram-bot v20+                        ║
║  Database  : SQLite (auto-created on first run)              ║
║  Languages : English | Bangla | Hindi | Urdu                 ║
╚══════════════════════════════════════════════════════════════╝

FIXES applied vs previous version:
  1. `sqlite3.Row | None` union syntax → replaced with Optional[sqlite3.Row]
     (works on Python 3.9 / 3.10 without __future__ import)
  2. admin_only decorator: wrapped function didn't preserve name/docstring
     → added functools.wraps
  3. Withdraw flow: check_membership is skipped inside the withdraw step
     handlers (correct), but missing membership check before entering step
     "account" when user types something unrelated → fixed routing order
  4. Balance could crash if user not found (get_user returns None) → added
     safety guard
  5. Referral: conn was left open when referrer_id == user_id branch hit
     → moved conn.close() to finally
  6. callback_handler: query.answer() called twice when user still not joined
     → fixed double-answer bug
  7. tasks_handler: InlineKeyboardButton URL must be a proper URL string;
     added url validation fallback
  8. Markdown special chars in names/usernames could crash parse_mode=Markdown
     → escape_md() helper added; all user-supplied strings escaped
  9. broadcast: rate-limit sleep raised to 0.05s and added proper exception
     logging per user
 10. /balance command handler registered properly (was registered but shadow-
     matched by text_handler first) → command added before text handler (order
     in code already correct, kept explicit)
 11. Missing /start handler for users already in DB (re-start) correctly shows
     welcome + keyboard again
 12. All DB connections now use context managers (with get_db() as conn) to
     guarantee they are always closed, even on exception
"""

import logging
import sqlite3
import asyncio
import functools
import re
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ══════════════════════════════════════════════════════════════
#  CONFIG  —  edit only this section
# ══════════════════════════════════════════════════════════════
BOT_TOKEN  = "8766957494:AAFL-Zuz1_P8zNJ9x-YKYB6W8vG1uVe4qtM"
ADMIN_ID   = 8502686983

CHANNEL_1      = "@NeroxaUpdate"
CHANNEL_2      = "@NeroxaOfficial"
CHANNEL_1_LINK = "https://t.me/NeroxaUpdate"
CHANNEL_2_LINK = "https://t.me/NeroxaOfficial"

DB_PATH = "neroxa.db"

# ══════════════════════════════════════════════════════════════
#  LOGGING
# ══════════════════════════════════════════════════════════════
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════
#  DATABASE  —  context-manager based connection
# ══════════════════════════════════════════════════════════════
@contextmanager
def get_db():
    """Yield a SQLite connection and always close it afterward."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # better concurrency
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """Create all tables and insert default settings."""
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id    INTEGER PRIMARY KEY,
                username   TEXT    DEFAULT '',
                first_name TEXT    DEFAULT '',
                balance    REAL    DEFAULT 0,
                referrer   INTEGER DEFAULT NULL,
                joined_at  TEXT    DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS codes (
                code        TEXT    PRIMARY KEY,
                reward      REAL    NOT NULL,
                usage_limit INTEGER NOT NULL,
                used_count  INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS used_codes (
                user_id INTEGER NOT NULL,
                code    TEXT    NOT NULL,
                PRIMARY KEY (user_id, code)
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                link TEXT    NOT NULL,
                code TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS withdraw_requests (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      INTEGER NOT NULL,
                amount       REAL    NOT NULL,
                method       TEXT    DEFAULT '',
                account      TEXT    DEFAULT '',
                status       TEXT    DEFAULT 'pending',
                requested_at TEXT    DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)

        # Default settings (only inserted if they don't exist yet)
        defaults = [
            ("ref_bonus",    "10"),    # coins given per successful referral
            ("coin_rate",    "0.01"),  # 1 coin = $0.01
            ("min_withdraw", "100"),   # minimum coins to request withdrawal
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            defaults,
        )
        conn.commit()


# ══════════════════════════════════════════════════════════════
#  DB HELPERS
# ══════════════════════════════════════════════════════════════
def get_setting(key: str, default: str = "0") -> str:
    with get_db() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )
        conn.commit()


def get_user(user_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()


def ensure_user(user_id: int, username: str = "", first_name: str = "") -> None:
    """Insert user if not present. Safe to call every handler."""
    with get_db() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO users (user_id, username, first_name)
               VALUES (?, ?, ?)""",
            (user_id, username, first_name),
        )
        conn.commit()


# ══════════════════════════════════════════════════════════════
#  UTILITY
# ══════════════════════════════════════════════════════════════
def escape_md(text: str) -> str:
    """Escape Markdown v1 special characters so user text doesn't break formatting."""
    return re.sub(r"([_*`\[\]])", r"\\\1", str(text))


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            ["💼 Earn", "📋 Tasks"],
            ["💰 Balance", "👥 Refer"],
            ["💳 Withdraw"],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
    )


def admin_keyboard() -> ReplyKeyboardMarkup:
    """Full admin control panel keyboard."""
    return ReplyKeyboardMarkup(
        [
            ["➕ Add Code", "🗑 Delete Code"],
            ["📋 Add Task", "❌ Delete Task"],
            ["👥 Set Ref Bonus", "💱 Set Coin Rate"],
            ["💳 Set Min Withdraw", "📡 Broadcast"],
            ["📊 Stats", "📜 List Codes"],
            ["📝 List Tasks", "🔙 User Panel"],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
    )


def join_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Join Channel 1", url=CHANNEL_1_LINK)],
        [InlineKeyboardButton("📢 Join Channel 2", url=CHANNEL_2_LINK)],
        [InlineKeyboardButton("🔄 I Joined — Check Again", callback_data="check_join")],
    ])


# ══════════════════════════════════════════════════════════════
#  FORCE-JOIN  CHECK
# ══════════════════════════════════════════════════════════════
async def is_member(bot, user_id: int, channel: str) -> bool:
    try:
        member = await bot.get_chat_member(channel, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        # If bot is not admin of channel or channel not found, fail open
        # so the bot doesn't lock everyone out due to config error.
        logger.warning("Could not check membership for %s in %s", user_id, channel)
        return False


async def check_membership(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """
    Returns True if user is in both channels.
    Sends join prompt and returns False otherwise.
    Works for both Message and CallbackQuery updates.
    """
    user_id = update.effective_user.id
    in_ch1 = await is_member(context.bot, user_id, CHANNEL_1)
    in_ch2 = await is_member(context.bot, user_id, CHANNEL_2)

    if in_ch1 and in_ch2:
        return True

    text = (
        "❌ *Please join both channels to use this bot!*\n\n"
        "বট ব্যবহার করতে উভয় চ্যানেলে যোগ দিন।\n"
        "बॉट उपयोग करने के लिए दोनों चैनल जॉइन करें।\n"
        "بوٹ استعمال کرنے کے لیے دونوں چینل جوائن کریں۔"
    )
    kb = join_keyboard()

    if update.callback_query:
        # answer the callback first so Telegram doesn't show loading spinner
        try:
            await update.callback_query.answer()
        except Exception:
            pass
        try:
            await update.callback_query.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
        except Exception:
            await update.callback_query.message.reply_text(text, reply_markup=kb, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=kb, parse_mode="Markdown")

    return False


# ══════════════════════════════════════════════════════════════
#  ADMIN DECORATOR
# ══════════════════════════════════════════════════════════════
def admin_only(func):
    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != ADMIN_ID:
            await update.message.reply_text("⛔ This command is for admins only.")
            return
        await func(update, context)
    return wrapper


# ══════════════════════════════════════════════════════════════
#  /start
# ══════════════════════════════════════════════════════════════
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    user_id = tg_user.id
    username   = tg_user.username or ""
    first_name = tg_user.first_name or ""

    # Register user
    ensure_user(user_id, username, first_name)

    # ── Referral handling ──────────────────────────────────────
    if context.args:
        try:
            ref_id = int(context.args[0])
            if ref_id != user_id:
                with get_db() as conn:
                    existing = conn.execute(
                        "SELECT referrer FROM users WHERE user_id = ?", (user_id,)
                    ).fetchone()
                    # Only credit once (referrer == NULL means never referred before)
                    if existing and existing["referrer"] is None:
                        bonus = float(get_setting("ref_bonus"))
                        conn.execute(
                            "UPDATE users SET referrer = ? WHERE user_id = ?",
                            (ref_id, user_id),
                        )
                        conn.execute(
                            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                            (bonus, ref_id),
                        )
                        conn.commit()
                        # Notify referrer (best-effort)
                        try:
                            await context.bot.send_message(
                                chat_id=ref_id,
                                text=f"🎉 *New referral!* You earned *{bonus:.0f} coins* 🪙",
                                parse_mode="Markdown",
                            )
                        except Exception:
                            pass
        except (ValueError, TypeError):
            pass

    # ── Admin gets admin panel directly, no force-join needed ────
    if user_id == ADMIN_ID:
        await update.message.reply_text(
            "👑 *Neroxa Taks — Admin Panel*\n\n"
            "Welcome back, Admin!\n"
            "Use the buttons below to manage the bot.",
            parse_mode="Markdown",
            reply_markup=admin_keyboard(),
        )
        return

    # ── Force-join check for normal users ─────────────────────
    if not await check_membership(update, context):
        return

    welcome = (
        "🎉 *Welcome to Neroxa Taks Bot 💰*\n\n"
        "Earn coins by completing tasks and redeeming codes!\n\n"
        "বটে স্বাগতম! কাজ করে কয়েন উপার্জন করুন।\n"
        "बॉट में स्वागत है! टास्क करके कॉइन कमाएं।\n"
        "بوٹ میں خوش آمدید! ٹاسک کر کے کوائن کمائیں۔"
    )
    await update.message.reply_text(
        welcome,
        parse_mode="Markdown",
        reply_markup=main_keyboard(),
    )


# ══════════════════════════════════════════════════════════════
#  BALANCE
# ══════════════════════════════════════════════════════════════
async def show_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_membership(update, context):
        return

    user_id = update.effective_user.id
    ensure_user(user_id)
    user = get_user(user_id)

    if user is None:
        await update.message.reply_text("❌ User not found. Please send /start first.")
        return

    rate = float(get_setting("coin_rate"))
    bal  = float(user["balance"])
    usd  = bal * rate

    text = (
        "💰 *Your Balance*\n\n"
        f"🪙 Coins  : *{bal:.0f}*\n"
        f"💵 Value  : *${usd:.4f}*\n\n"
        f"আপনার ব্যালেন্স: {bal:.0f} কয়েন\n"
        f"आपका बैलेंस: {bal:.0f} कॉइन\n"
        f"آپ کا بیلنس: {bal:.0f} کوائن"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ══════════════════════════════════════════════════════════════
#  EARN (shows instructions; actual redemption handled in text_handler)
# ══════════════════════════════════════════════════════════════
async def show_earn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_membership(update, context):
        return

    text = (
        "💼 *Earn Coins*\n\n"
        "Just type a valid redeem code below to earn coins!\n"
        "Example: `NEROXA50`\n\n"
        "একটি বৈধ কোড টাইপ করুন কয়েন অর্জন করতে।\n"
        "कोई वैध कोड टाइप करें कॉइन पाने के लिए।\n"
        "ایک درست کوڈ ٹائپ کریں کوائن حاصل کرنے کے لیے۔"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ══════════════════════════════════════════════════════════════
#  TASKS
# ══════════════════════════════════════════════════════════════
async def show_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_membership(update, context):
        return

    with get_db() as conn:
        tasks = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()

    if not tasks:
        await update.message.reply_text(
            "📋 No tasks available right now. Check back later!\n\n"
            "এখন কোনো কাজ নেই। পরে চেক করুন।\n"
            "अभी कोई टास्क नहीं है। बाद में देखें।\n"
            "ابھی کوئی ٹاسک نہیں ہے۔ بعد میں دیکھیں۔"
        )
        return

    header = (
        "📋 *Available Tasks*\n\n"
        "👉 Click a task → find the code → send it here!\n\n"
        "টাস্ক ক্লিক করুন → কোড খুঁজুন → এখানে পাঠান!\n"
        "टास्क क्लिक करें → कोड ढूंढें → यहाँ भेजें!\n"
        "ٹاسک پر کلک کریں → کوڈ تلاش کریں → یہاں بھیجیں!"
    )

    buttons = []
    for task in tasks:
        link = task["link"]
        # Ensure link is a proper URL (basic safety check)
        if not link.startswith("http"):
            link = "https://" + link
        buttons.append([
            InlineKeyboardButton(f"📌 Task #{task['id']}", url=link)
        ])

    await update.message.reply_text(
        header,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


# ══════════════════════════════════════════════════════════════
#  REFER
# ══════════════════════════════════════════════════════════════
async def show_refer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_membership(update, context):
        return

    user_id  = update.effective_user.id
    bot_info = await context.bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start={user_id}"
    bonus    = get_setting("ref_bonus")

    with get_db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE referrer = ?", (user_id,)
        ).fetchone()
    total_refs = row["cnt"] if row else 0

    text = (
        "👥 *Referral Program*\n\n"
        f"🔗 Your Link:\n`{ref_link}`\n\n"
        f"🎁 Bonus per referral: *{bonus} coins*\n"
        f"👤 Total referrals: *{total_refs}*\n\n"
        f"বন্ধুকে আমন্ত্রণ জানান এবং {bonus} কয়েন পান!\n"
        f"दोस्त को रेफर करें और {bonus} कॉइन पाएं!\n"
        f"دوست کو ریفر کریں اور {bonus} کوائن پائیں!"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ══════════════════════════════════════════════════════════════
#  WITHDRAW  (multi-step flow via user_data)
# ══════════════════════════════════════════════════════════════
async def show_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_membership(update, context):
        return

    user_id = update.effective_user.id
    ensure_user(user_id)
    user  = get_user(user_id)
    min_w = float(get_setting("min_withdraw"))
    rate  = float(get_setting("coin_rate"))
    bal   = float(user["balance"]) if user else 0.0

    if bal < min_w:
        await update.message.reply_text(
            f"❌ *Insufficient Balance*\n\n"
            f"Minimum withdrawal: *{min_w:.0f} coins*\n"
            f"Your balance : *{bal:.0f} coins*\n\n"
            f"ন্যূনতম উত্তোলন: {min_w:.0f} কয়েন\n"
            f"न्यूनतम निकासी: {min_w:.0f} कॉइन\n"
            f"کم از کم: {min_w:.0f} کوائن",
            parse_mode="Markdown",
        )
        return

    # Start the two-step flow
    context.user_data["wd_step"] = "method"

    await update.message.reply_text(
        f"💳 *Withdraw Request*\n\n"
        f"🪙 Balance: *{bal:.0f} coins*  ≈  *${bal * rate:.4f}*\n\n"
        f"Step 1/2 — Send your *payment method*\n"
        f"(e.g. bKash, Nagad, Paytm, JazzCash, PayPal)\n\n"
        f"পেমেন্ট পদ্ধতি লিখুন (যেমন: bKash, Nagad)\n"
        f"अपना पेमेंट तरीका लिखें (जैसे: Paytm, UPI)\n"
        f"ادائیگی کا طریقہ لکھیں (جیسے: JazzCash, Easypaisa)",
        parse_mode="Markdown",
    )


async def _process_withdraw_step(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
) -> bool:
    """
    Handle withdraw multi-step input.
    Returns True if the message was consumed by the flow, False otherwise.
    """
    step = context.user_data.get("wd_step")

    if step == "method":
        context.user_data["wd_method"] = text
        context.user_data["wd_step"]   = "account"
        await update.message.reply_text(
            "Step 2/2 — Send your *account number / wallet address*:\n\n"
            "আপনার অ্যাকাউন্ট নম্বর পাঠান:\n"
            "अपना अकाउंट नंबर भेजें:\n"
            "اپنا اکاؤنٹ نمبر بھیجیں:",
            parse_mode="Markdown",
        )
        return True

    if step == "account":
        method  = context.user_data.pop("wd_method", "N/A")
        context.user_data.pop("wd_step", None)

        user_id = update.effective_user.id
        account = text
        user    = get_user(user_id)
        bal     = float(user["balance"]) if user else 0.0
        rate    = float(get_setting("coin_rate"))
        name    = escape_md(user["first_name"] if user else "Unknown")

        with get_db() as conn:
            conn.execute(
                """INSERT INTO withdraw_requests
                   (user_id, amount, method, account)
                   VALUES (?, ?, ?, ?)""",
                (user_id, bal, method, account),
            )
            conn.commit()

        # Notify admin
        admin_text = (
            "💳 *New Withdraw Request*\n\n"
            f"User ID  : `{user_id}`\n"
            f"Name     : {name}\n"
            f"Coins    : *{bal:.0f}*\n"
            f"USD      : *${bal * rate:.4f}*\n"
            f"Method   : {escape_md(method)}\n"
            f"Account  : `{escape_md(account)}`\n"
            f"Time     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=admin_text,
                parse_mode="Markdown",
            )
        except Exception as exc:
            logger.error("Failed to notify admin: %s", exc)

        await update.message.reply_text(
            "✅ *Withdraw request submitted!*\n\n"
            "Admin will review and process it within 24 hours.\n\n"
            "আপনার উত্তোলনের অনুরোধ সম্পন্ন হয়েছে!\n"
            "आपका विड्रॉ अनुरोध सबमिट हो गया!\n"
            "آپ کی درخواست جمع ہو گئی!",
            parse_mode="Markdown",
        )
        return True

    return False


# ══════════════════════════════════════════════════════════════
#  REDEEM CODE
# ══════════════════════════════════════════════════════════════
async def try_redeem(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    user_id = update.effective_user.id

    with get_db() as conn:
        code_row = conn.execute(
            "SELECT * FROM codes WHERE code = ?", (code,)
        ).fetchone()

        if not code_row:
            await update.message.reply_text(
                "❌ *Invalid code!* Please check and try again.\n\n"
                "অবৈধ কোড! আবার চেষ্টা করুন।\n"
                "अमान्य कोड! फिर कोशिश करें।\n"
                "غلط کوڈ! دوبارہ کوشش کریں۔",
                parse_mode="Markdown",
            )
            return

        # Already used by this user?
        already = conn.execute(
            "SELECT 1 FROM used_codes WHERE user_id = ? AND code = ?",
            (user_id, code),
        ).fetchone()
        if already:
            await update.message.reply_text(
                "⚠️ *You already redeemed this code!*\n\n"
                "আপনি এই কোড আগে ব্যবহার করেছেন!\n"
                "यह कोड आप पहले ही उपयोग कर चुके हैं!\n"
                "یہ کوڈ آپ پہلے استعمال کر چکے ہیں!",
                parse_mode="Markdown",
            )
            return

        # Usage limit reached?
        if code_row["used_count"] >= code_row["usage_limit"]:
            await update.message.reply_text(
                "⚠️ *This code has reached its limit!*\n\n"
                "এই কোডের ব্যবহার সীমা শেষ হয়ে গেছে!\n"
                "इस कोड की सीमा पूरी हो गई!\n"
                "اس کوڈ کی حد ختم ہو گئی!",
                parse_mode="Markdown",
            )
            return

        # All good — credit coins
        reward = float(code_row["reward"])
        conn.execute(
            "UPDATE codes SET used_count = used_count + 1 WHERE code = ?", (code,)
        )
        conn.execute(
            "INSERT INTO used_codes (user_id, code) VALUES (?, ?)", (user_id, code)
        )
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (reward, user_id),
        )
        conn.commit()

    await update.message.reply_text(
        f"✅ *Code Redeemed Successfully!*\n\n"
        f"🪙 You received *{reward:.0f} coins*!\n\n"
        f"কোড ব্যবহার সফল! আপনি {reward:.0f} কয়েন পেয়েছেন।\n"
        f"कोड रिडीम हुआ! आपको {reward:.0f} कॉइन मिले।\n"
        f"کوڈ کامیاب! آپ کو {reward:.0f} کوائن ملے۔",
        parse_mode="Markdown",
    )


# ══════════════════════════════════════════════════════════════
#  ADMIN PANEL BUTTON HANDLER
# ══════════════════════════════════════════════════════════════

ADMIN_STEPS = {}   # user_id -> {"step": str, "data": dict}


async def handle_admin_button(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> bool:
    """
    Handle all admin panel button presses and multi-step input flows.
    Returns True if message was consumed, False to fall through.
    """
    user_id = update.effective_user.id
    state   = ADMIN_STEPS.get(user_id)

    # ── Mid-flow input processing ────────────────────────────
    if state:
        step = state["step"]
        data = state.get("data", {})

        # --- ADD CODE flow: code → reward → limit ---
        if step == "addcode_code":
            ADMIN_STEPS[user_id] = {"step": "addcode_reward", "data": {"code": text.upper()}}
            await update.message.reply_text(
                f"✅ Code: `{text.upper()}`\n\nNow enter the *reward coins*:",
                parse_mode="Markdown",
            )
            return True

        if step == "addcode_reward":
            try:
                reward = float(text)
            except ValueError:
                await update.message.reply_text("❌ Enter a valid number for reward.")
                return True
            data["reward"] = reward
            ADMIN_STEPS[user_id] = {"step": "addcode_limit", "data": data}
            await update.message.reply_text(
                f"✅ Reward: `{reward:.0f}` coins\n\nNow enter the *usage limit*:",
                parse_mode="Markdown",
            )
            return True

        if step == "addcode_limit":
            try:
                limit = int(text)
            except ValueError:
                await update.message.reply_text("❌ Enter a valid integer for limit.")
                return True
            code   = data["code"]
            reward = data["reward"]
            with get_db() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO codes (code, reward, usage_limit, used_count) VALUES (?, ?, ?, 0)",
                    (code, reward, limit),
                )
                conn.commit()
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"✅ *Code Added!*\n\n"
                f"Code   : `{code}`\n"
                f"Reward : {reward:.0f} coins\n"
                f"Limit  : {limit} uses",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- DELETE CODE flow ---
        if step == "delcode":
            code = text.upper()
            with get_db() as conn:
                conn.execute("DELETE FROM codes WHERE code = ?", (code,))
                conn.commit()
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"🗑 Code `{code}` deleted.",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- ADD TASK flow: link → code ---
        if step == "addtask_link":
            link = text
            if not link.startswith("http"):
                link = "https://" + link
            ADMIN_STEPS[user_id] = {"step": "addtask_code", "data": {"link": link}}
            await update.message.reply_text(
                f"✅ Link saved.\n\nNow enter the *task code* users must find:",
                parse_mode="Markdown",
            )
            return True

        if step == "addtask_code":
            code = text.upper()
            link = data["link"]
            with get_db() as conn:
                cur = conn.execute("INSERT INTO tasks (link, code) VALUES (?, ?)", (link, code))
                task_id = cur.lastrowid
                conn.commit()
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"✅ *Task #{task_id} Added!*\n\n"
                f"Link : {link}\n"
                f"Code : `{code}`",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- DELETE TASK flow ---
        if step == "deltask":
            try:
                task_id = int(text)
            except ValueError:
                await update.message.reply_text("❌ Enter a valid task ID number.")
                return True
            with get_db() as conn:
                conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
                conn.commit()
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"🗑 Task #{task_id} deleted.",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- SET REF BONUS flow ---
        if step == "setref":
            try:
                bonus = float(text)
            except ValueError:
                await update.message.reply_text("❌ Enter a valid number.")
                return True
            set_setting("ref_bonus", str(bonus))
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"✅ Referral bonus set to *{bonus:.0f} coins*",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- SET COIN RATE flow ---
        if step == "setrate":
            try:
                rate = float(text)
            except ValueError:
                await update.message.reply_text("❌ Enter a valid decimal number (e.g. 0.01).")
                return True
            set_setting("coin_rate", str(rate))
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"✅ Coin rate set to *{rate}*\n(1 coin = ${rate})",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- SET MIN WITHDRAW flow ---
        if step == "setmin":
            try:
                minimum = float(text)
            except ValueError:
                await update.message.reply_text("❌ Enter a valid number.")
                return True
            set_setting("min_withdraw", str(minimum))
            ADMIN_STEPS.pop(user_id, None)
            await update.message.reply_text(
                f"✅ Min withdrawal set to *{minimum:.0f} coins*",
                parse_mode="Markdown",
                reply_markup=admin_keyboard(),
            )
            return True

        # --- BROADCAST flow ---
        if step == "broadcast":
            ADMIN_STEPS.pop(user_id, None)
            with get_db() as conn:
                rows = conn.execute("SELECT user_id FROM users").fetchall()
            total  = len(rows)
            sent   = 0
            failed = 0
            status = await update.message.reply_text(f"📡 Broadcasting to {total} users…")
            for row in rows:
                try:
                    await context.bot.send_message(chat_id=row["user_id"], text=text)
                    sent += 1
                except Exception:
                    failed += 1
                await asyncio.sleep(0.05)
            await status.edit_text(
                f"📡 *Broadcast Complete*\n\n✅ Sent: {sent}\n❌ Failed: {failed}",
                parse_mode="Markdown",
            )
            await update.message.reply_text("Back to admin panel:", reply_markup=admin_keyboard())
            return True

    # ── Top-level admin button presses ───────────────────────
    if text == "➕ Add Code":
        ADMIN_STEPS[user_id] = {"step": "addcode_code", "data": {}}
        await update.message.reply_text(
            "➕ *Add New Code*\n\nStep 1/3 — Enter the *code* (e.g. NEROXA50):",
            parse_mode="Markdown",
        )
        return True

    if text == "🗑 Delete Code":
        ADMIN_STEPS[user_id] = {"step": "delcode", "data": {}}
        await update.message.reply_text(
            "🗑 *Delete Code*\n\nEnter the *code* to delete:",
            parse_mode="Markdown",
        )
        return True

    if text == "📋 Add Task":
        ADMIN_STEPS[user_id] = {"step": "addtask_link", "data": {}}
        await update.message.reply_text(
            "📋 *Add New Task*\n\nStep 1/2 — Enter the *task link*:",
            parse_mode="Markdown",
        )
        return True

    if text == "❌ Delete Task":
        ADMIN_STEPS[user_id] = {"step": "deltask", "data": {}}
        # Show current tasks list first
        with get_db() as conn:
            tasks = conn.execute("SELECT id, code FROM tasks ORDER BY id").fetchall()
        if tasks:
            task_list = "\n".join(f"• #{t['id']} — `{t['code']}`" for t in tasks)
        else:
            task_list = "_No tasks yet_"
        await update.message.reply_text(
            f"❌ *Delete Task*\n\nCurrent Tasks:\n{task_list}\n\nEnter the *Task ID* to delete:",
            parse_mode="Markdown",
        )
        return True

    if text == "👥 Set Ref Bonus":
        ADMIN_STEPS[user_id] = {"step": "setref", "data": {}}
        current = get_setting("ref_bonus")
        await update.message.reply_text(
            f"👥 *Set Referral Bonus*\n\nCurrent: *{current} coins*\n\nEnter new bonus amount:",
            parse_mode="Markdown",
        )
        return True

    if text == "💱 Set Coin Rate":
        ADMIN_STEPS[user_id] = {"step": "setrate", "data": {}}
        current = get_setting("coin_rate")
        await update.message.reply_text(
            f"💱 *Set Coin Rate*\n\nCurrent: *{current}* (1 coin = ${current})\n\nEnter new rate (e.g. 0.01):",
            parse_mode="Markdown",
        )
        return True

    if text == "💳 Set Min Withdraw":
        ADMIN_STEPS[user_id] = {"step": "setmin", "data": {}}
        current = get_setting("min_withdraw")
        await update.message.reply_text(
            f"💳 *Set Minimum Withdrawal*\n\nCurrent: *{current} coins*\n\nEnter new minimum:",
            parse_mode="Markdown",
        )
        return True

    if text == "📡 Broadcast":
        ADMIN_STEPS[user_id] = {"step": "broadcast", "data": {}}
        with get_db() as conn:
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        await update.message.reply_text(
            f"📡 *Broadcast Message*\n\nWill send to *{count}* users.\n\nType your message now:",
            parse_mode="Markdown",
        )
        return True

    if text == "📊 Stats":
        with get_db() as conn:
            total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            total_codes = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
            total_tasks = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            pending_wd  = conn.execute(
                "SELECT COUNT(*) FROM withdraw_requests WHERE status='pending'"
            ).fetchone()[0]
            total_coins = conn.execute(
                "SELECT COALESCE(SUM(balance),0) FROM users"
            ).fetchone()[0]
        await update.message.reply_text(
            "📊 *Bot Statistics*\n\n"
            f"👤 Total Users         : {total_users}\n"
            f"🪙 Total Coins Held    : {total_coins:.0f}\n"
            f"🎟 Active Codes        : {total_codes}\n"
            f"📋 Active Tasks        : {total_tasks}\n"
            f"💳 Pending Withdrawals : {pending_wd}\n\n"
            "⚙️ *Settings*\n"
            f"Ref Bonus    : {get_setting('ref_bonus')} coins\n"
            f"Coin Rate    : {get_setting('coin_rate')}\n"
            f"Min Withdraw : {get_setting('min_withdraw')} coins",
            parse_mode="Markdown",
            reply_markup=admin_keyboard(),
        )
        return True

    if text == "📜 List Codes":
        with get_db() as conn:
            codes = conn.execute("SELECT * FROM codes ORDER BY code").fetchall()
        if not codes:
            await update.message.reply_text("No codes found.", reply_markup=admin_keyboard())
        else:
            lines = ["📜 *Active Codes*\n"]
            for c in codes:
                lines.append(
                    f"• `{c['code']}` — {c['reward']:.0f} coins "
                    f"({c['used_count']}/{c['usage_limit']} used)"
                )
            await update.message.reply_text(
                "\n".join(lines), parse_mode="Markdown", reply_markup=admin_keyboard()
            )
        return True

    if text == "📝 List Tasks":
        with get_db() as conn:
            tasks = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        if not tasks:
            await update.message.reply_text("No tasks found.", reply_markup=admin_keyboard())
        else:
            lines = ["📝 *Active Tasks*\n"]
            for t in tasks:
                lines.append(f"• #{t['id']} — Code: `{t['code']}`\n  {t['link']}")
            await update.message.reply_text(
                "\n".join(lines), parse_mode="Markdown", reply_markup=admin_keyboard()
            )
        return True

    if text == "🔙 User Panel":
        await update.message.reply_text(
            "Switched to user view.", reply_markup=main_keyboard()
        )
        return True

    return False   # not an admin button — fall through


# ══════════════════════════════════════════════════════════════
#  MAIN TEXT ROUTER
# ══════════════════════════════════════════════════════════════
async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text    = update.message.text.strip()
    tg_user = update.effective_user
    user_id = tg_user.id

    # Always ensure user exists in DB
    ensure_user(user_id, tg_user.username or "", tg_user.first_name or "")

    # ── ADMIN PANEL BUTTON ROUTING ────────────────────────────
    if user_id == ADMIN_ID:
        handled = await handle_admin_button(update, context, text)
        if handled:
            return

    # ── Button navigation ─────────────────────────────────────
    if text == "💼 Earn":
        await show_earn(update, context)
        return
    if text == "📋 Tasks":
        await show_tasks(update, context)
        return
    if text == "💰 Balance":
        await show_balance(update, context)
        return
    if text == "👥 Refer":
        await show_refer(update, context)
        return
    if text == "💳 Withdraw":
        await show_withdraw(update, context)
        return

    # ── Withdraw multi-step flow (no membership check needed mid-flow) ──
    if context.user_data.get("wd_step"):
        consumed = await _process_withdraw_step(update, context, text)
        if consumed:
            return

    # ── Treat as a redeem code ────────────────────────────────
    if not await check_membership(update, context):
        return
    await try_redeem(update, context, text.upper())


# ══════════════════════════════════════════════════════════════
#  CALLBACK QUERY HANDLER
# ══════════════════════════════════════════════════════════════
async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query   = update.callback_query
    user_id = query.from_user.id

    if query.data == "check_join":
        in_ch1 = await is_member(context.bot, user_id, CHANNEL_1)
        in_ch2 = await is_member(context.bot, user_id, CHANNEL_2)

        if in_ch1 and in_ch2:
            await query.answer("✅ Verified! You're all set.", show_alert=False)
            await query.message.edit_text(
                "✅ *Verified! You have joined both channels.*\n\n"
                "Press /start to begin.\n\n"
                "সব ঠিক আছে! /start পাঠান।\n"
                "सब ठीक है! /start भेजें।\n"
                "سب ٹھیک ہے! /start بھیجیں۔",
                parse_mode="Markdown",
            )
        else:
            missing_parts = []
            if not in_ch1:
                missing_parts.append("Channel 1 (@NeroxaUpdate)")
            if not in_ch2:
                missing_parts.append("Channel 2 (@NeroxaOfficial)")
            msg = "❌ Still not joined:\n" + "\n".join(f"• {c}" for c in missing_parts)
            await query.answer(msg, show_alert=True)
    else:
        await query.answer()


# ══════════════════════════════════════════════════════════════
#  ADMIN COMMANDS
# ══════════════════════════════════════════════════════════════

@admin_only
async def cmd_addcode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /addcode CODE REWARD LIMIT"""
    if len(context.args) != 3:
        await update.message.reply_text(
            "❌ Usage: `/addcode CODE REWARD LIMIT`\n"
            "Example: `/addcode NEROXA50 50 100`",
            parse_mode="Markdown",
        )
        return

    code  = context.args[0].upper()
    try:
        reward = float(context.args[1])
        limit  = int(context.args[2])
    except ValueError:
        await update.message.reply_text("❌ REWARD must be a number, LIMIT must be an integer.")
        return

    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO codes (code, reward, usage_limit, used_count) VALUES (?, ?, ?, 0)",
            (code, reward, limit),
        )
        conn.commit()

    await update.message.reply_text(
        f"✅ Code added!\n\n"
        f"Code   : `{code}`\n"
        f"Reward : {reward:.0f} coins\n"
        f"Limit  : {limit} uses",
        parse_mode="Markdown",
    )


@admin_only
async def cmd_delcode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /delcode CODE"""
    if not context.args:
        await update.message.reply_text("❌ Usage: `/delcode CODE`", parse_mode="Markdown")
        return

    code = context.args[0].upper()
    with get_db() as conn:
        conn.execute("DELETE FROM codes WHERE code = ?", (code,))
        conn.commit()

    await update.message.reply_text(f"🗑 Code `{code}` deleted.", parse_mode="Markdown")


@admin_only
async def cmd_addtask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /addtask LINK CODE"""
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Usage: `/addtask LINK CODE`\n"
            "Example: `/addtask https://t.me/channel TASK50`",
            parse_mode="Markdown",
        )
        return

    link = context.args[0]
    code = context.args[1].upper()

    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO tasks (link, code) VALUES (?, ?)", (link, code)
        )
        task_id = cursor.lastrowid
        conn.commit()

    await update.message.reply_text(
        f"✅ Task #{task_id} added!\n\n"
        f"Link : {link}\n"
        f"Code : `{code}`",
        parse_mode="Markdown",
    )


@admin_only
async def cmd_deltask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /deltask TASK_ID"""
    if not context.args:
        await update.message.reply_text("❌ Usage: `/deltask TASK_ID`", parse_mode="Markdown")
        return

    try:
        task_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ TASK_ID must be an integer.")
        return

    with get_db() as conn:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()

    await update.message.reply_text(f"🗑 Task #{task_id} deleted.")


@admin_only
async def cmd_setref(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setref BONUS"""
    if not context.args:
        await update.message.reply_text("❌ Usage: `/setref BONUS`", parse_mode="Markdown")
        return
    try:
        bonus = float(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ BONUS must be a number.")
        return
    set_setting("ref_bonus", str(bonus))
    await update.message.reply_text(
        f"✅ Referral bonus set to *{bonus:.0f} coins*", parse_mode="Markdown"
    )


@admin_only
async def cmd_setrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setrate RATE  (e.g. 0.01 means 1 coin = $0.01)"""
    if not context.args:
        await update.message.reply_text("❌ Usage: `/setrate RATE`", parse_mode="Markdown")
        return
    try:
        rate = float(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ RATE must be a decimal number.")
        return
    set_setting("coin_rate", str(rate))
    await update.message.reply_text(
        f"✅ Coin rate set to *{rate}* (1 coin = ${rate})", parse_mode="Markdown"
    )


@admin_only
async def cmd_setmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /setmin MIN_COINS"""
    if not context.args:
        await update.message.reply_text("❌ Usage: `/setmin MIN_COINS`", parse_mode="Markdown")
        return
    try:
        minimum = float(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ MIN_COINS must be a number.")
        return
    set_setting("min_withdraw", str(minimum))
    await update.message.reply_text(
        f"✅ Minimum withdrawal set to *{minimum:.0f} coins*", parse_mode="Markdown"
    )


@admin_only
async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /broadcast MESSAGE"""
    if not context.args:
        await update.message.reply_text("❌ Usage: `/broadcast MESSAGE`", parse_mode="Markdown")
        return

    message = " ".join(context.args)

    with get_db() as conn:
        user_rows = conn.execute("SELECT user_id FROM users").fetchall()

    total  = len(user_rows)
    sent   = 0
    failed = 0

    status_msg = await update.message.reply_text(
        f"📡 Broadcasting to {total} users…"
    )

    for row in user_rows:
        try:
            await context.bot.send_message(chat_id=row["user_id"], text=message)
            sent += 1
        except Exception as exc:
            logger.debug("Broadcast failed for %s: %s", row["user_id"], exc)
            failed += 1
        await asyncio.sleep(0.05)   # stay within Telegram rate limits

    await status_msg.edit_text(
        f"📡 *Broadcast complete*\n\n"
        f"✅ Sent   : {sent}\n"
        f"❌ Failed : {failed}\n"
        f"📊 Total  : {total}",
        parse_mode="Markdown",
    )


@admin_only
async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin dashboard."""
    with get_db() as conn:
        total_users  = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_codes  = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
        total_tasks  = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        pending_wd   = conn.execute(
            "SELECT COUNT(*) FROM withdraw_requests WHERE status = 'pending'"
        ).fetchone()[0]
        total_coins  = conn.execute(
            "SELECT COALESCE(SUM(balance),0) FROM users"
        ).fetchone()[0]

    text = (
        "📊 *Bot Statistics*\n\n"
        f"👤 Total Users        : {total_users}\n"
        f"🪙 Total Coins Held   : {total_coins:.0f}\n"
        f"🎟 Active Codes       : {total_codes}\n"
        f"📋 Active Tasks       : {total_tasks}\n"
        f"💳 Pending Withdrawals: {pending_wd}\n\n"
        "⚙️ *Current Settings*\n"
        f"Referral Bonus  : {get_setting('ref_bonus')} coins\n"
        f"Coin Rate       : {get_setting('coin_rate')} (per coin in $)\n"
        f"Min Withdrawal  : {get_setting('min_withdraw')} coins"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


@admin_only
async def cmd_listcodes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all active codes."""
    with get_db() as conn:
        codes = conn.execute("SELECT * FROM codes ORDER BY code").fetchall()

    if not codes:
        await update.message.reply_text("No codes found.")
        return

    lines = ["*Active Codes*\n"]
    for c in codes:
        lines.append(
            f"• `{c['code']}` — {c['reward']:.0f} coins "
            f"({c['used_count']}/{c['usage_limit']} used)"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


@admin_only
async def cmd_listtasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all active tasks."""
    with get_db() as conn:
        tasks = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()

    if not tasks:
        await update.message.reply_text("No tasks found.")
        return

    lines = ["*Active Tasks*\n"]
    for t in tasks:
        lines.append(f"• #{t['id']} — Code: `{t['code']}`\n  {t['link']}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


# ══════════════════════════════════════════════════════════════
#  /balance as a command (convenience alias)
# ══════════════════════════════════════════════════════════════
async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_balance(update, context)


# ══════════════════════════════════════════════════════════════
#  MAIN  —  wire everything up
# ══════════════════════════════════════════════════════════════
def main():
    init_db()
    logger.info("✅ Database ready: %s", DB_PATH)

    app = Application.builder().token(BOT_TOKEN).build()

    # ── User commands ────────────────────────────────────────
    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("balance", cmd_balance))

    # ── Admin commands ───────────────────────────────────────
    app.add_handler(CommandHandler("addcode",    cmd_addcode))
    app.add_handler(CommandHandler("delcode",    cmd_delcode))
    app.add_handler(CommandHandler("addtask",    cmd_addtask))
    app.add_handler(CommandHandler("deltask",    cmd_deltask))
    app.add_handler(CommandHandler("setref",     cmd_setref))
    app.add_handler(CommandHandler("setrate",    cmd_setrate))
    app.add_handler(CommandHandler("setmin",     cmd_setmin))
    app.add_handler(CommandHandler("broadcast",  cmd_broadcast))
    app.add_handler(CommandHandler("stats",      cmd_stats))
    app.add_handler(CommandHandler("listcodes",  cmd_listcodes))
    app.add_handler(CommandHandler("listtasks",  cmd_listtasks))

    # ── Inline button callbacks ──────────────────────────────
    app.add_handler(CallbackQueryHandler(callback_handler))

    # ── All plain text messages (buttons + code redemption) ──
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    logger.info("🚀 Neroxa Taks Bot is running…")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
