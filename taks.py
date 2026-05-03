#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Neroxa Taks Bot - Production Ready Telegram Earning Bot
Bot Token: 8766957494:AAFL-Zuz1_P8zNJ9x-YKYB6W8vG1uVe4qtM
Admin ID: 8502686983

Features:
- Multi-language (English, বাংলা, हिंदी, اردو)
- Force join two channels
- Tasks + redeem codes
- Referral system with bonus
- Withdraw requests
- Full admin control
- SQLite database
"""

import asyncio
import logging
import sqlite3
import re
from datetime import datetime
from typing import Dict, Tuple, Optional, List

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, 
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, 
    MessageHandler, filters, ContextTypes
)

# ---------------------------- CONFIGURATION ---------------------------------
BOT_TOKEN = "8766957494:AAFL-Zuz1_P8zNJ9x-YKYB6W8vG1uVe4qtM"
ADMIN_ID = 8502686983  # Admin chat id
FORCE_CHANNELS = [
    {"name": "NeroxaUpdate", "url": "https://t.me/NeroxaUpdate", "username": "@NeroxaUpdate"},
    {"name": "NeroxaOfficial", "url": "https://t.me/NeroxaOfficial", "username": "@NeroxaOfficial"}
]

# Language translations (English, Bangla, Hindi, Urdu)
LANG = {
    "en": {
        "welcome": "💰 *Welcome to Neroxa Taks Bot* 💰\n\nEarn coins by completing tasks and redeem codes!",
        "earn_btn": "💼 Earn",
        "tasks_btn": "📋 Tasks",
        "balance_btn": "💰 Balance",
        "refer_btn": "👥 Refer",
        "withdraw_btn": "💳 Withdraw",
        "force_join": "❌ *Please join both channels first*",
        "check_again": "🔄 Check Again",
        "balance_msg": "💰 *Your Balance:* `{}` Coins",
        "enter_code": "Please send the redeem code you received from tasks or promotions:",
        "invalid_code": "❌ Invalid or expired code!",
        "code_success": "✅ *You received {} coins!*",
        "code_used": "❌ You have already used this code!",
        "code_limit": "❌ This code has reached its usage limit!",
        "no_tasks": "📭 No tasks available at the moment. Check back later!",
        "tasks_header": "📋 *Available Tasks*\n\nComplete tasks and enter the secret code to earn coins!",
        "withdraw_min": f"⚠️ Minimum withdrawal amount is {{}} coins.\nYour balance: {{}} coins",
        "withdraw_request": "✅ Withdrawal request sent to admin! You will receive payment soon.",
        "not_joined": "You haven't joined required channels",
        "refer_text": "👥 *Referral Program*\n\nInvite friends and earn {} coins per referral!\n\nYour referral link:\n`{}`\n\nTotal Referrals: `{}`",
        "self_refer": "❌ You cannot refer yourself!",
        "refer_bonus": "🎉 You received {} referral bonus coins from @{}!",
        "invalid_command": "Invalid command. Please use the buttons.",
        "withdraw_history": "💳 *Withdraw Request*\nAmount: {} coins ({} {})\n\nRequest sent. Admin will process soon.",
        "withdraw_pending": "You already have a pending withdrawal request!",
        "select_lang": "🌐 Select your language / আপনার ভাষা নির্বাচন করুন / अपनी भाषा चुनें / اپنی زبان منتخب کریں"
    },
    "bn": {
        "welcome": "💰 *Neroxa Taks বটে স্বাগতম* 💰\n\nটাস্ক সম্পূর্ণ করে এবং কোড রিডিম করে কয়েন আয় করুন!",
        "earn_btn": "💼 আয় করুন",
        "tasks_btn": "📋 টাস্ক",
        "balance_btn": "💰 ব্যালেন্স",
        "refer_btn": "👥 রেফার",
        "withdraw_btn": "💳 উত্তোলন",
        "force_join": "❌ *অনুগ্রহ করে আগে দুটি চ্যানেল জয়েন করুন*",
        "check_again": "🔄 আবার চেক করুন",
        "balance_msg": "💰 *আপনার ব্যালেন্স:* `{}` কয়েন",
        "enter_code": "অনুগ্রহ করে রিডিম কোড পাঠান:",
        "invalid_code": "❌ ভুল বা মেয়াদোত্তীর্ণ কোড!",
        "code_success": "✅ *আপনি {} কয়েন পেয়েছেন!*",
        "code_used": "❌ আপনি ইতিমধ্যে এই কোড ব্যবহার করেছেন!",
        "code_limit": "❌ এই কোডের ব্যবহার সীমা পূর্ণ!",
        "no_tasks": "📭 কোনো টাস্ক নেই। পরে আবার চেক করুন!",
        "tasks_header": "📋 *উপলব্ধ টাস্ক*\n\nটাস্ক শেষ করে সিক্রেট কোড দিন এবং কয়েন আয় করুন!",
        "withdraw_min": f"⚠️ ন্যূনতম উত্তোলন পরিমাণ {{}} কয়েন।\nআপনার ব্যালেন্স: {{}} কয়েন",
        "withdraw_request": "✅ উত্তোলন অনুরোধ প্রশাসকের কাছে পাঠানো হয়েছে! শীঘ্রই পেমেন্ট পাবেন।",
        "not_joined": "আপনি প্রয়োজনীয় চ্যানেল জয়েন করেননি",
        "refer_text": "👥 *রেফারেল প্রোগ্রাম*\n\nবন্ধুদের আমন্ত্রণ জানান এবং প্রতি রেফারেলে {} কয়েন উপার্জন করুন!\n\nআপনার রেফারেল লিংক:\n`{}`\n\nমোট রেফারেল: `{}`",
        "self_refer": "❌ আপনি নিজেকে রেফার করতে পারবেন না!",
        "refer_bonus": "🎉 আপনি {} রেফারেল বোনাস কয়েন পেয়েছেন @{} থেকে!",
        "invalid_command": "ভুল কমান্ড। অনুগ্রহ করে বাটন ব্যবহার করুন।",
        "withdraw_history": "💳 *উত্তোলন অনুরোধ*\nপরিমাণ: {} কয়েন ({} {})\n\nঅনুরোধ প্রেরিত। প্রশাসক শীঘ্রই প্রক্রিয়া করবেন।",
        "withdraw_pending": "আপনার ইতিমধ্যে একটি উত্তোলন অনুরোধ পেন্ডিং আছে!",
        "select_lang": "🌐 আপনার ভাষা নির্বাচন করুন / Select your language"
    },
    "hi": {
        "welcome": "💰 *Neroxa Taks Bot में स्वागत है* 💰\n\nटास्क पूरा करें और कोड रिडीम करें, कॉइन कमाएं!",
        "earn_btn": "💼 कमाएं",
        "tasks_btn": "📋 कार्य",
        "balance_btn": "💰 बैलेंस",
        "refer_btn": "👥 रेफर",
        "withdraw_btn": "💳 निकासी",
        "force_join": "❌ *कृपया पहले दोनों चैनल जॉइन करें*",
        "check_again": "🔄 फिर से जाँच करें",
        "balance_msg": "💰 *आपका बैलेंस:* `{}` कॉइन",
        "enter_code": "कृपया रिडीम कोड भेजें:",
        "invalid_code": "❌ अमान्य या समाप्त कोड!",
        "code_success": "✅ *आपको {} कॉइन मिले!*",
        "code_used": "❌ आप पहले से यह कोड उपयोग कर चुके हैं!",
        "code_limit": "❌ यह कोड अपनी उपयोग सीमा तक पहुँच चुका है!",
        "no_tasks": "📭 अभी कोई कार्य उपलब्ध नहीं है। बाद में देखें!",
        "tasks_header": "📋 *उपलब्ध कार्य*\n\nकार्य पूरा करें और गुप्त कोड दर्ज करें!",
        "withdraw_min": f"⚠️ न्यूनतम निकासी राशि {{}} कॉइन है।\nआपका बैलेंस: {{}} कॉइन",
        "withdraw_request": "✅ निकासी अनुरोध एडमिन को भेज दिया गया है! जल्द भुगतान मिलेगा।",
        "not_joined": "आपने आवश्यक चैनल जॉइन नहीं किए हैं",
        "refer_text": "👥 *रेफरल प्रोग्राम*\n\nदोस्तों को आमंत्रित करें और प्रति रेफरल पर {} कॉइन कमाएं!\n\nआपका रेफरल लिंक:\n`{}`\n\nकुल रेफरल: `{}`",
        "self_refer": "❌ आप स्वयं को रेफर नहीं कर सकते!",
        "refer_bonus": "🎉 आपको {} रेफरल बोनस कॉइन @{} से मिले!",
        "invalid_command": "अमान्य कमांड। कृपया बटन का उपयोग करें।",
        "withdraw_history": "💳 *निकासी अनुरोध*\nराशि: {} कॉइन ({} {})\n\nअनुरोध भेजा गया। एडमिन जल्द प्रक्रिया करेगा।",
        "withdraw_pending": "आपका पहले से एक निकासी अनुरोध लंबित है!",
        "select_lang": "🌐 अपनी भाषा चुनें / Select your language"
    },
    "ur": {
        "welcome": "💰 *Neroxa Taks Bot میں خوش آمدید* 💰\n\nکام مکمل کریں اور کوڈ ریڈیم کریں، سکے کمائیں!",
        "earn_btn": "💼 کمائیں",
        "tasks_btn": "📋 کام",
        "balance_btn": "💰 بیلنس",
        "refer_btn": "👥 ریفر",
        "withdraw_btn": "💳 نکالنا",
        "force_join": "❌ *براہ کرم پہلے دونوں چینلز جوائن کریں*",
        "check_again": "🔄 دوبارہ چیک کریں",
        "balance_msg": "💰 *آپ کا بیلنس:* `{}` سکے",
        "enter_code": "براہ کرم ریڈیم کوڈ بھیجیں:",
        "invalid_code": "❌ غلط یا ختم شدہ کوڈ!",
        "code_success": "✅ *آپ کو {} سکے مل گئے!*",
        "code_used": "❌ آپ پہلے ہی یہ کوڈ استعمال کر چکے ہیں!",
        "code_limit": "❌ یہ کوڈ اپنی استعمال کی حد تک پہنچ چکا ہے!",
        "no_tasks": "📭 فی الحال کوئی کام دستیاب نہیں۔ بعد میں چیک کریں!",
        "tasks_header": "📋 *دستیاب کام*\n\nکام مکمل کریں اور خفیہ کوڈ درج کریں!",
        "withdraw_min": f"⚠️ کم از کم نکالنے کی رقم {{}} سکے ہے۔\nآپ کا بیلنس: {{}} سکے",
        "withdraw_request": "✅ نکالنے کی درخواست ایڈمن کو بھیج دی گئی! جلد ادائیگی مل جائے گی۔",
        "not_joined": "آپ نے ضروری چینلز جوائن نہیں کیے",
        "refer_text": "👥 *ریفرل پروگرام*\n\nدوستوں کو دعوت دیں اور ہر ریفرل پر {} سکے کمائیں!\n\nآپ کا ریفرل لنک:\n`{}`\n\nکل ریفرل: `{}`",
        "self_refer": "❌ آپ خود کو ریفر نہیں کر سکتے!",
        "refer_bonus": "🎉 آپ کو {} ریفرل بونس سکے @{} سے ملے!",
        "invalid_command": "غلط کمانڈ۔ براہ کرم بٹن استعمال کریں۔",
        "withdraw_history": "💳 *نکالنے کی درخواست*\nرقم: {} سکے ({} {})\n\nدرخواست بھیج دی گئی۔ ایڈمن جلد کارروائی کرے گا۔",
        "withdraw_pending": "آپ کی پہلے سے ایک نکالنے کی درخواست زیر التواء ہے!",
        "select_lang": "🌐 اپنی زبان منتخب کریں / Select your language"
    }
}

# ---------------------------- DATABASE SETUP ---------------------------------
DB_PATH = "neroxa_bot.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  balance INTEGER DEFAULT 0,
                  referrer INTEGER DEFAULT NULL,
                  joined_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  lang TEXT DEFAULT 'en',
                  withdraw_pending INTEGER DEFAULT 0)''')
    
    # Codes table (redeem codes)
    c.execute('''CREATE TABLE IF NOT EXISTS codes
                 (code TEXT PRIMARY KEY,
                  reward INTEGER,
                  usage_limit INTEGER,
                  used_count INTEGER DEFAULT 0)''')
    
    # Used codes tracking
    c.execute('''CREATE TABLE IF NOT EXISTS used_codes
                 (user_id INTEGER,
                  code TEXT,
                  used_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  PRIMARY KEY (user_id, code))''')
    
    # Tasks table
    c.execute('''CREATE TABLE IF NOT EXISTS tasks
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  link TEXT,
                  code TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Settings table
    c.execute('''CREATE TABLE IF NOT EXISTS settings
                 (key TEXT PRIMARY KEY,
                  value TEXT)''')
    
    # Withdrawals table
    c.execute('''CREATE TABLE IF NOT EXISTS withdrawals
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  amount INTEGER,
                  status TEXT DEFAULT 'pending',
                  requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Insert default settings if not exist
    default_settings = [
        ('refer_bonus', '50'),
        ('coin_rate', '1'),  # 1 coin = 1 unit currency
        ('min_withdraw', '500'),
        ('withdraw_currency', 'USD')
    ]
    for key, value in default_settings:
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
    
    conn.commit()
    conn.close()

def get_setting(key: str) -> str:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key = ?", (key,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else None

def set_setting(key: str, value: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

def get_user_lang(user_id: int) -> str:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else 'en'

def set_user_lang(user_id: int, lang: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))
    conn.commit()
    conn.close()

# ---------------------------- FORCE JOIN CHECK --------------------------------
async def is_joined_all(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Check if user has joined all required channels"""
    for channel in FORCE_CHANNELS:
        try:
            member = await context.bot.get_chat_member(chat_id=channel["username"], user_id=user_id)
            if member.status in ["left", "kicked"]:
                return False
        except Exception:
            # If bot cannot check (not admin in channel), assume not joined
            return False
    return True

async def force_join_markup(lang: str) -> InlineKeyboardMarkup:
    """Create force join keyboard"""
    keyboard = [
        [InlineKeyboardButton(f"📢 Join {FORCE_CHANNELS[0]['name']}", url=FORCE_CHANNELS[0]['url'])],
        [InlineKeyboardButton(f"📢 Join {FORCE_CHANNELS[1]['name']}", url=FORCE_CHANNELS[1]['url'])],
        [InlineKeyboardButton(LANG[lang]["check_again"], callback_data="check_join")]
    ]
    return InlineKeyboardMarkup(keyboard)

# ---------------------------- MAIN KEYBOARD -----------------------------------
def get_main_keyboard(lang: str) -> ReplyKeyboardMarkup:
    """Get main menu keyboard with buttons"""
    keyboard = [
        [KeyboardButton(LANG[lang]["earn_btn"]), KeyboardButton(LANG[lang]["tasks_btn"])],
        [KeyboardButton(LANG[lang]["balance_btn"]), KeyboardButton(LANG[lang]["refer_btn"])],
        [KeyboardButton(LANG[lang]["withdraw_btn"])]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# ---------------------------- USER REGISTRATION ------------------------------
async def register_user(user_id: int, referrer_id: int = None, context: ContextTypes.DEFAULT_TYPE = None):
    """Register new user and handle referral"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Check if user exists
    c.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    if c.fetchone():
        conn.close()
        return
    
    # Prevent self-referral
    if referrer_id == user_id:
        referrer_id = None
    
    # Insert user
    c.execute("INSERT INTO users (user_id, referrer) VALUES (?, ?)", (user_id, referrer_id))
    
    # Give referral bonus if referrer exists
    if referrer_id and referrer_id != user_id:
        refer_bonus = int(get_setting('refer_bonus'))
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (refer_bonus, referrer_id))
        
        # Notify referrer
        if context:
            referrer_lang = get_user_lang(referrer_id)
            try:
                await context.bot.send_message(
                    referrer_id,
                    LANG[referrer_lang]["refer_bonus"].format(refer_bonus, user_id)
                )
            except:
                pass
    
    conn.commit()
    conn.close()

# ---------------------------- COMMAND HANDLERS --------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command with referral support"""
    user_id = update.effective_user.id
    args = context.args
    
    # Handle referral
    referrer_id = None
    if args and args[0].isdigit():
        referrer_id = int(args[0])
    
    await register_user(user_id, referrer_id, context)
    
    # Check force join
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    lang = get_user_lang(user_id)
    await update.message.reply_text(
        LANG[lang]["welcome"],
        reply_markup=get_main_keyboard(lang)
    )

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /balance command"""
    user_id = update.effective_user.id
    
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    
    balance = result[0] if result else 0
    lang = get_user_lang(user_id)
    await update.message.reply_text(
        LANG[lang]["balance_msg"].format(balance),
        reply_markup=get_main_keyboard(lang)
    )

async def tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show available tasks"""
    user_id = update.effective_user.id
    
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, link, code FROM tasks ORDER BY id DESC")
    tasks_list = c.fetchall()
    conn.close()
    
    lang = get_user_lang(user_id)
    
    if not tasks_list:
        await update.message.reply_text(LANG[lang]["no_tasks"], reply_markup=get_main_keyboard(lang))
        return
    
    message = LANG[lang]["tasks_header"] + "\n\n"
    for task_id, link, code in tasks_list:
        message += f"🔹 Task #{task_id}\n📎 Link: {link}\n🔑 Secret Code: `{code}`\n\n"
    
    await update.message.reply_text(message, parse_mode="Markdown", reply_markup=get_main_keyboard(lang))

async def redeem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle redeem code entry"""
    user_id = update.effective_user.id
    
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    lang = get_user_lang(user_id)
    context.user_data['awaiting_code'] = True
    await update.message.reply_text(LANG[lang]["enter_code"], reply_markup=get_main_keyboard(lang))

async def process_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Process redeem code submitted by user"""
    user_id = update.effective_user.id
    code = update.message.text.strip().upper()
    
    if not context.user_data.get('awaiting_code'):
        return
    
    context.user_data['awaiting_code'] = False
    lang = get_user_lang(user_id)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Check if code exists
    c.execute("SELECT reward, usage_limit, used_count FROM codes WHERE code = ?", (code,))
    result = c.fetchone()
    
    if not result:
        conn.close()
        await update.message.reply_text(LANG[lang]["invalid_code"], reply_markup=get_main_keyboard(lang))
        return
    
    reward, usage_limit, used_count = result
    
    # Check usage limit
    if used_count >= usage_limit:
        conn.close()
        await update.message.reply_text(LANG[lang]["code_limit"], reply_markup=get_main_keyboard(lang))
        return
    
    # Check if user already used this code
    c.execute("SELECT 1 FROM used_codes WHERE user_id = ? AND code = ?", (user_id, code))
    if c.fetchone():
        conn.close()
        await update.message.reply_text(LANG[lang]["code_used"], reply_markup=get_main_keyboard(lang))
        return
    
    # Add coins to user
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))
    
    # Update code usage
    c.execute("UPDATE codes SET used_count = used_count + 1 WHERE code = ?", (code,))
    
    # Record usage
    c.execute("INSERT INTO used_codes (user_id, code) VALUES (?, ?)", (user_id, code))
    
    conn.commit()
    conn.close()
    
    await update.message.reply_text(
        LANG[lang]["code_success"].format(reward),
        reply_markup=get_main_keyboard(lang)
    )

async def refer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /refer command"""
    user_id = update.effective_user.id
    
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Get referral count
    c.execute("SELECT COUNT(*) FROM users WHERE referrer = ?", (user_id,))
    referral_count = c.fetchone()[0]
    
    conn.close()
    
    refer_bonus = get_setting('refer_bonus')
    bot_username = context.bot.username
    refer_link = f"https://t.me/{bot_username}?start={user_id}"
    lang = get_user_lang(user_id)
    
    await update.message.reply_text(
        LANG[lang]["refer_text"].format(refer_bonus, refer_link, referral_count),
        parse_mode="Markdown",
        reply_markup=get_main_keyboard(lang)
    )

async def withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle withdraw request"""
    user_id = update.effective_user.id
    
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Check pending withdrawal
    c.execute("SELECT id FROM withdrawals WHERE user_id = ? AND status = 'pending'", (user_id,))
    if c.fetchone():
        lang = get_user_lang(user_id)
        conn.close()
        await update.message.reply_text(LANG[lang]["withdraw_pending"], reply_markup=get_main_keyboard(lang))
        return
    
    c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = c.fetchone()[0]
    
    min_withdraw = int(get_setting('min_withdraw'))
    coin_rate = int(get_setting('coin_rate'))
    currency = get_setting('withdraw_currency')
    
    lang = get_user_lang(user_id)
    
    if balance < min_withdraw:
        await update.message.reply_text(
            LANG[lang]["withdraw_min"].format(min_withdraw, balance),
            reply_markup=get_main_keyboard(lang)
        )
        conn.close()
        return
    
    # Calculate money amount
    money_amount = balance // coin_rate
    
    # Create withdrawal request
    c.execute("INSERT INTO withdrawals (user_id, amount) VALUES (?, ?)", (user_id, balance))
    withdrawal_id = c.lastrowid
    
    # Set pending flag (optional, using table status)
    c.execute("UPDATE users SET withdraw_pending = 1 WHERE user_id = ?", (user_id,))
    
    conn.commit()
    conn.close()
    
    # Notify user
    await update.message.reply_text(
        LANG[lang]["withdraw_history"].format(balance, money_amount, currency),
        reply_markup=get_main_keyboard(lang)
    )
    
    # Notify admin
    await context.bot.send_message(
        ADMIN_ID,
        f"💰 *New Withdrawal Request*\n"
        f"User: `{user_id}`\n"
        f"Amount: {balance} coins → {money_amount} {currency}\n"
        f"Request ID: `{withdrawal_id}`\n\n"
        f"Use `/approve {withdrawal_id}` to approve\n"
        f"Use `/reject {withdrawal_id}` to reject",
        parse_mode="Markdown"
    )

async def earn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle earn button - show redeem prompt"""
    await redeem(update, context)

# ---------------------------- ADMIN COMMANDS ----------------------------------
async def add_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /addcode CODE REWARD LIMIT"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 3:
        await update.message.reply_text("Usage: /addcode CODE REWARD LIMIT")
        return
    
    code = args[0].upper()
    reward = int(args[1])
    limit = int(args[2])
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO codes (code, reward, usage_limit, used_count) VALUES (?, ?, ?, 0)",
              (code, reward, limit))
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"✅ Code added: {code} | Reward: {reward} | Limit: {limit}")

async def del_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /delcode CODE"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /delcode CODE")
        return
    
    code = args[0].upper()
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM codes WHERE code = ?", (code,))
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"✅ Code deleted: {code}")

async def add_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /addtask LINK CODE"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Usage: /addtask LINK CODE")
        return
    
    link = args[0]
    code = args[1]
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO tasks (link, code) VALUES (?, ?)", (link, code))
    conn.commit()
    task_id = c.lastrowid
    conn.close()
    
    await update.message.reply_text(f"✅ Task added! ID: {task_id}\nLink: {link}\nCode: {code}")

async def del_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /deltask ID"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /deltask ID")
        return
    
    task_id = int(args[0])
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"✅ Task {task_id} deleted")

async def set_ref(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /setref BONUS"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /setref BONUS")
        return
    
    bonus = int(args[0])
    set_setting('refer_bonus', str(bonus))
    await update.message.reply_text(f"✅ Referral bonus set to {bonus} coins")

async def set_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /setrate COIN_RATE"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /setrate COIN_RATE (1 coin = ? currency units)")
        return
    
    rate = int(args[0])
    set_setting('coin_rate', str(rate))
    await update.message.reply_text(f"✅ Coin rate set: 1 coin = {rate} {get_setting('withdraw_currency')}")

async def set_min(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /setmin MIN_WITHDRAW"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /setmin MIN_WITHDRAW")
        return
    
    min_withdraw = int(args[0])
    set_setting('min_withdraw', str(min_withdraw))
    await update.message.reply_text(f"✅ Minimum withdraw set to {min_withdraw} coins")

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /broadcast MESSAGE"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    message_text = " ".join(context.args)
    if not message_text:
        await update.message.reply_text("Usage: /broadcast MESSAGE")
        return
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id FROM users")
    users = c.fetchall()
    conn.close()
    
    success = 0
    fail = 0
    
    for user in users:
        try:
            await context.bot.send_message(user[0], f"📢 *Announcement*\n\n{message_text}", parse_mode="Markdown")
            success += 1
            await asyncio.sleep(0.05)  # Rate limiting
        except:
            fail += 1
    
    await update.message.reply_text(f"✅ Broadcast complete!\nSent: {success}\nFailed: {fail}")

async def approve_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /approve WITHDRAWAL_ID"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /approve WITHDRAWAL_ID")
        return
    
    withdrawal_id = int(args[0])
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Get withdrawal details
    c.execute("SELECT user_id, amount, status FROM withdrawals WHERE id = ?", (withdrawal_id,))
    result = c.fetchone()
    
    if not result:
        await update.message.reply_text("Withdrawal not found!")
        conn.close()
        return
    
    user_id, amount, status = result
    
    if status != 'pending':
        await update.message.reply_text(f"Withdrawal already {status}!")
        conn.close()
        return
    
    # Update withdrawal status
    c.execute("UPDATE withdrawals SET status = 'approved' WHERE id = ?", (withdrawal_id,))
    
    # Deduct coins from user
    c.execute("UPDATE users SET balance = balance - ?, withdraw_pending = 0 WHERE user_id = ?", (amount, user_id))
    
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"✅ Withdrawal #{withdrawal_id} approved! Coins deducted.")
    
    # Notify user
    lang = get_user_lang(user_id)
    await context.bot.send_message(
        user_id,
        f"✅ *Withdrawal Approved*\n\nYour withdrawal request has been approved and payment has been processed.\nAmount: {amount} coins",
        parse_mode="Markdown"
    )

async def reject_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /reject WITHDRAWAL_ID"""
    if update.effective_user.id != ADMIN_ID:
        return
    
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /reject WITHDRAWAL_ID")
        return
    
    withdrawal_id = int(args[0])
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute("SELECT user_id, status FROM withdrawals WHERE id = ?", (withdrawal_id,))
    result = c.fetchone()
    
    if not result:
        await update.message.reply_text("Withdrawal not found!")
        conn.close()
        return
    
    user_id, status = result
    
    if status != 'pending':
        await update.message.reply_text(f"Withdrawal already {status}!")
        conn.close()
        return
    
    c.execute("UPDATE withdrawals SET status = 'rejected' WHERE id = ?", (withdrawal_id,))
    c.execute("UPDATE users SET withdraw_pending = 0 WHERE user_id = ?", (user_id,))
    
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"✅ Withdrawal #{withdrawal_id} rejected.")
    
    lang = get_user_lang(user_id)
    await context.bot.send_message(
        user_id,
        f"❌ *Withdrawal Rejected*\n\nYour withdrawal request was rejected. Please contact support if you have questions.",
        parse_mode="Markdown"
    )

# ---------------------------- CALLBACK HANDLERS --------------------------------
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline button callbacks"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    data = query.data
    
    if data == "check_join":
        if await is_joined_all(user_id, context):
            lang = get_user_lang(user_id)
            await query.edit_message_text(
                LANG[lang]["welcome"],
                reply_markup=get_main_keyboard(lang)
            )
        else:
            lang = get_user_lang(user_id)
            await query.edit_message_text(
                LANG[lang]["force_join"],
                reply_markup=await force_join_markup(lang)
            )

# ---------------------------- MESSAGE HANDLER ---------------------------------
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages from main keyboard"""
    user_id = update.effective_user.id
    text = update.message.text
    
    # Check force join first
    if not await is_joined_all(user_id, context):
        lang = get_user_lang(user_id)
        await update.message.reply_text(
            LANG[lang]["force_join"],
            reply_markup=await force_join_markup(lang)
        )
        return
    
    lang = get_user_lang(user_id)
    
    # Handle language selection
    if text.startswith("🌐"):
        # Language selection keyboard
        keyboard = [
            [InlineKeyboardButton("🇬🇧 English", callback_data="lang_en")],
            [InlineKeyboardButton("🇧🇩 বাংলা", callback_data="lang_bn")],
            [InlineKeyboardButton("🇮🇳 हिंदी", callback_data="lang_hi")],
            [InlineKeyboardButton("🇵🇰 اردو", callback_data="lang_ur")]
        ]
        await update.message.reply_text(LANG[lang]["select_lang"], reply_markup=InlineKeyboardMarkup(keyboard))
        return
    
    # Main menu buttons
    if text == LANG[lang]["earn_btn"]:
        await redeem(update, context)
    elif text == LANG[lang]["tasks_btn"]:
        await tasks(update, context)
    elif text == LANG[lang]["balance_btn"]:
        await balance(update, context)
    elif text == LANG[lang]["refer_btn"]:
        await refer(update, context)
    elif text == LANG[lang]["withdraw_btn"]:
        await withdraw(update, context)
    else:
        # Check if user is trying to redeem a code
        if context.user_data.get('awaiting_code'):
            await process_code(update, context)
        else:
            await update.message.reply_text(LANG[lang]["invalid_command"], reply_markup=get_main_keyboard(lang))

async def language_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle language selection callback"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    lang_code = query.data.split("_")[1]
    
    set_user_lang(user_id, lang_code)
    
    await query.edit_message_text(
        LANG[lang_code]["welcome"],
        reply_markup=get_main_keyboard(lang_code)
    )

# ---------------------------- MAIN FUNCTION -----------------------------------
def main():
    """Start the bot"""
    # Initialize database
    init_db()
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("balance", balance))
    application.add_handler(CommandHandler("tasks", tasks))
    application.add_handler(CommandHandler("redeem", redeem))
    application.add_handler(CommandHandler("refer", refer))
    application.add_handler(CommandHandler("withdraw", withdraw))
    
    # Admin commands
    application.add_handler(CommandHandler("addcode", add_code))
    application.add_handler(CommandHandler("delcode", del_code))
    application.add_handler(CommandHandler("addtask", add_task))
    application.add_handler(CommandHandler("deltask", del_task))
    application.add_handler(CommandHandler("setref", set_ref))
    application.add_handler(CommandHandler("setrate", set_rate))
    application.add_handler(CommandHandler("setmin", set_min))
    application.add_handler(CommandHandler("broadcast", broadcast))
    application.add_handler(CommandHandler("approve", approve_withdraw))
    application.add_handler(CommandHandler("reject", reject_withdraw))
    
    # Callback handlers
    application.add_handler(CallbackQueryHandler(button_callback, pattern="check_join"))
    application.add_handler(CallbackQueryHandler(language_callback, pattern="lang_"))
    
    # Message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Start bot
    print("🤖 Neroxa Taks Bot is running...")
    print(f"Admin ID: {ADMIN_ID}")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
