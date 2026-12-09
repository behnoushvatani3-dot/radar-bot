import pandas as pd
import time
import hmac
import hashlib
import requests
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

# --- 1. تنظیمات ---
TOKEN = '8849378086:AAEfFtD0zjcD5Qc8ys9ktN1RjeSNSdDfRAA' 
API_KEY = 'E9RNnEkNXvZLVH-pjBAgdiZGEEn6g5qaxmzgHchl'
API_SECRET = 'ec115aebaea6cb04b95ef6d30dfa7dbdb15624a66816f74490ddbd8e1466dada'
BASE_URL = 'https://apiv2.thetruetrade.io'

# --- 2. تنظیمات کانال‌ها ---
CHANNELS = [
    {"name": "آکادمی بهسام", "id": "@BehsamAcademy", "url": "https://t.me/BehsamAcademy"},
    {"name": "تحلیل بهسام", "id": "@BehsamTrading", "url": "https://t.me/BehsamTrading"}, 
    {"name": "سیگنال بهسام", "id": "@BehsamTrade", "url": "https://t.me/BehsamTrade"} 
]

# --- 3. توابع API ---
def get_headers(method, uri):
    timestamp = str(int(time.time() * 1000))
    payload = f"{timestamp}{method.upper()}{uri}"
    signature = hmac.new(API_SECRET.encode('utf-8'), payload.encode('utf-8'), hashlib.sha256).hexdigest()
    return {"X-API-Key": API_KEY, "X-Timestamp": timestamp, "X-Signature": signature}

def get_candles(symbol, resolution='15', countback=100):
    method = "GET"
    to_ts = int(time.time()) 
    from_ts = to_ts - (int(resolution) * 60 * countback)
    uri = f"/futures/udf/history?symbol={symbol}&resolution={resolution}&from={from_ts}&to={to_ts}&countback={countback}"
    headers = get_headers(method, uri)
    for _ in range(3):
        try:
            res = requests.get(f"{BASE_URL}{uri}", headers=headers, timeout=20)
            if res.status_code == 200:
                data = res.json()
                if data.get('s') == 'ok' and 'c' in data and len(data['c']) > 0:
                    return pd.DataFrame({
                        't': data['t'], 'o': [float(x) for x in data['o']], 'h': [float(x) for x in data['h']],
                        'l': [float(x) for x in data['l']], 'c': [float(x) for x in data['c']], 'v': [float(x) for x in data['v']]
                    })
        except:
            time.sleep(2)
    return None

# --- 4. تحلیل ---
def get_analysis_text(symbol):
    df_15m = get_candles(symbol, resolution='15', countback=100)
    if df_15m is None or len(df_15m) < 14:
        return "❌ سرور تروترید پاسخ نداد. لطفاً دوباره کلیک کنید."
    df_1m = get_candles(symbol, resolution='1', countback=2)
    
    delta = df_15m['c'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    df_15m['rsi'] = 100 - (100 / (1 + (gain / loss)))
    
    exp1 = df_15m['c'].ewm(span=12, adjust=False).mean()
    exp2 = df_15m['c'].ewm(span=26, adjust=False).mean()
    df_15m['macd'] = exp1 - exp2
    df_15m['macd_signal'] = df_15m['macd'].ewm(span=9, adjust=False).mean()
    df_15m['ma20'] = df_15m['c'].rolling(window=20).mean()
    df_15m['ma50'] = df_15m['c'].rolling(window=50).mean()
    
    current_price = df_1m['c'].iloc[-1] if (df_1m is not None and not df_1m.empty) else df_15m['c'].iloc[-1]
    last_row = df_15m.iloc[-1]
    
    ma20 = last_row['ma20'] if not pd.isna(last_row['ma20']) else current_price
    ma50 = last_row['ma50'] if not pd.isna(last_row['ma50']) else current_price
    trend = "صعودی 🚀" if current_price > ma20 > ma50 else ("نزولی 📉" if current_price < ma20 < ma50 else "خنثی ⚖️")
    
    rsi_status = "(اشباع خرید ⚠️)" if last_row['rsi'] > 70 else ("(اشباع فروش 🟢)" if last_row['rsi'] < 30 else "(نرمال)")
    
    return f"🎯 **تحلیل {symbol}**\n⏱ {time.strftime('%H:%M:%S')}\n\n💰 قیمت لحظه‌ای: `{current_price:,.4f}`\n📊 روند: **{trend}**\n\n📉 RSI: `{last_row['rsi']:.2f}` {rsi_status}\n📈 MACD: `{last_row['macd']:.4f}` | Signal: `{last_row['macd_signal']:.4f}`\n\n🛡️ حمایت: `{df_15m['l'].tail(20).min():,.4f}`\n🚧 مقاومت: `{df_15m['h'].tail(20).max():,.4f}`\n\n*(این تحلیل صرفاً بر اساس اندیکاتورهاست)*"

# --- 5. بررسی عضویت ---
async def check_membership(user_id, context):
    for channel in CHANNELS:
        try:
            member = await context.bot.get_chat_member(chat_id=channel["id"], user_id=user_id)
            if member.status not in ['member', 'administrator', 'creator']:
                return False
        except:
            return False
    return True

# --- 6. منوها ---
async def send_join_message(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id, is_retry=False):
    keyboard = []
    for channel in CHANNELS:
        keyboard.append([InlineKeyboardButton(f"📢 عضویت در {channel['name']}", url=channel['url'])])
    keyboard.append([InlineKeyboardButton("✅ تایید عضویت", callback_data="verify_join")])
    
    if is_retry:
        text = "❌ **شما هنوز عضو تمام کانال‌ها نشده‌اید!**\n\nلطفاً ابتدا در کانال‌های زیر عضو شوید و سپس مجدداً روی دکمه «تایید عضویت» کلیک کنید:"
    else:
        text = "⚠️ **دسترسی محدود است!**\n\nبرای استفاده از ربات، باید در کانال‌های زیر عضو شوید:"
    
    if update.callback_query and not is_retry:
        try:
            await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')
        except:
            await context.bot.send_message(chat_id=user_id, text=text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')
    else:
        await context.bot.send_message(chat_id=user_id, text=text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')

async def show_categories(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🪙 ارزهای اصلی", callback_data="cat_main")],
        [InlineKeyboardButton("🚀 آلت‌کوین و دیفای", callback_data="cat_defi")],
        [InlineKeyboardButton("🐸 میم کوین‌ها", callback_data="cat_meme")],
        [InlineKeyboardButton("🤖 هوش مصنوعی و متاورس", callback_data="cat_ai")],
        [InlineKeyboardButton("🏦 کالا و سهام", callback_data="cat_stocks")]
    ]
    if update.callback_query:
        await update.callback_query.edit_message_text("یک دسته‌بندی رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await context.bot.send_message(chat_id=update.message.from_user.id, text="یک دسته‌بندی رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(keyboard))

# --- 7. دیکشنری ارزها ---
CRYPTO_CATEGORIES = {
    "main": {"coins": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "TRXUSDT", "LTCUSDT", "BCHUSDT", "DOTUSDT", "LINKUSDT"]},
    "defi": {"coins": ["UNIUSDT", "AAVEUSDT", "MKRUSDT", "INJUSDT", "OPUSDT", "ARBUSDT", "SUIUSDT", "APTUSDT", "NEARUSDT", "AVAXUSDT", "ATOMUSDT", "FILUSDT", "ICPUSDT", "HBARUSDT", "ALGOUSDT", "VETUSDT", "ZECUSDT", "XLMUSDT", "ZROUSDT", "TIAUSDT", "ONDOUSDT", "ENAUSDT", "WLDUSDT", "HYPEUSDT"]},
    "meme": {"coins": ["PENGUUSDT", "PUMPUSDT", "TRUMPUSDT", "1000PEPEUSDT", "1000SHIBUSDT", "NOTUSDT"]},
    "ai": {"coins": ["FETUSDT", "TAOUSDT", "SANDUSDT", "APEUSDT", "KAITOUSDT"]},
    "stocks": {"coins": ["XAUUSDT", "XAGUSDT", "TSLAUSDT", "SPCXUSDT", "MSTRUSDT", "NVDAUSDT", "BZUSDT", "CLUSDT"]}
}

# --- 8. هندلرها ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[KeyboardButton("📱 ارسال شماره موبایل", request_contact=True)]]
    await update.message.reply_text("سلام! لطفاً برای استفاده از ربات، شماره موبایلت رو ثبت کن:", reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True))

async def contact_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    print(f"شماره ثبت شد: {update.message.contact.phone_number}")
    await send_join_message(update, context, user_id)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = query.from_user.id
    
    if data == "verify_join":
        is_member = await check_membership(user_id, context)
        if is_member:
            await show_categories(update, context)
        else:
            await send_join_message(update, context, user_id, is_retry=True)
        return

    is_member = await check_membership(user_id, context)
    if not is_member:
        await send_join_message(update, context, user_id, is_retry=True)
        return

    if data.startswith("cat_"):
        cat_key = data.replace("cat_", "")
        category = CRYPTO_CATEGORIES.get(cat_key)
        if category:
            keyboard = []
            coins = category["coins"]
            for i in range(0, len(coins), 2):
                row = []
                row.append(InlineKeyboardButton(coins[i].replace('USDT', ''), callback_data=coins[i]))
                if i + 1 < len(coins):
                    row.append(InlineKeyboardButton(coins[i+1].replace('USDT', ''), callback_data=coins[i+1]))
                keyboard.append(row)
            
            keyboard.append([InlineKeyboardButton("🔙 بازگشت به دسته‌ها", callback_data="back_to_menu")])
            await query.edit_message_text("کدوم ارز رو تحلیل کنم؟", reply_markup=InlineKeyboardMarkup(keyboard))
            
    elif data.endswith("USDT"):
        await query.edit_message_text(f"⏳ در حال پردازش {data}...")
        result = get_analysis_text(data)
        keyboard = [[InlineKeyboardButton("🔙 بازگشت به لیست", callback_data="back_to_menu")]]
        await query.edit_message_text(result, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')
        
    elif data == "back_to_menu":
        await show_categories(update, context)

# --- 9. بخش وب‌هوک برای Render (سازگار با Web Service) ---
if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.CONTACT, contact_handler))
    app.add_handler(CallbackQueryHandler(button_handler)) 
    
    PORT = int(os.environ.get('PORT', 8080))
    RENDER_EXTERNAL_URL = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
    
    if RENDER_EXTERNAL_URL:
        # اگر روی سرور Render اجرا میشه
        print(f"Running via Webhook on port {PORT}")
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=TOKEN,
            webhook_url=f"https://{RENDER_EXTERNAL_URL}/{TOKEN}"
        )
    else:
        # اگر روی کامپیوتر خودت اجرا میشه
        print("رادار بهسام روشن شد (Local)...")
        app.run_polling()
