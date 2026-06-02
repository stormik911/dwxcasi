import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
import sqlite3
import random
import time
from datetime import datetime, timedelta
import os

# Токен из переменной окружения (для Render) или напрямую
TOKEN = os.environ.get("TELEGRAM_TOKEN", "8419313543:AAHZc3s15raxI8HVLg0JLB9KdFOr79dOEMg")
CHANNEL_USERNAME = "@leekcasino"  # ВАШ КАНАЛ
bot = telebot.TeleBot(TOKEN)

# ============ БАЗА ДАННЫХ ============
def init_db():
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        balance INTEGER DEFAULT 700,
        total_won INTEGER DEFAULT 0,
        total_lost INTEGER DEFAULT 0,
        games_played INTEGER DEFAULT 0,
        register_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_daily TIMESTAMP,
        last_12h_bonus TIMESTAMP,
        duels_won INTEGER DEFAULT 0,
        duels_lost INTEGER DEFAULT 0,
        subscribed BOOLEAN DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS weekly_stats (
        user_id INTEGER,
        week_start DATE,
        weekly_earnings INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, week_start)
    )''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    return user

def create_user(user_id, username, first_name):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute('''INSERT INTO users (user_id, username, first_name, balance) VALUES (?, ?, ?, ?)''', 
              (user_id, username[:20] if username else "", first_name[:20], 700))
    conn.commit()
    conn.close()
    return 700

def update_balance(user_id, amount):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    if amount > 0:
        c.execute("UPDATE users SET total_won = total_won + ? WHERE user_id = ?", (amount, user_id))
        today = datetime.now().date()
        week_start = (today - timedelta(days=today.weekday())).isoformat()
        c.execute('''INSERT INTO weekly_stats (user_id, week_start, weekly_earnings) 
                     VALUES (?, ?, ?) 
                     ON CONFLICT(user_id, week_start) 
                     DO UPDATE SET weekly_earnings = weekly_earnings + ?''',
                  (user_id, week_start, amount, amount))
    elif amount < 0:
        c.execute("UPDATE users SET total_lost = total_lost + ? WHERE user_id = ?", (abs(amount), user_id))
    c.execute("UPDATE users SET games_played = games_played + 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def update_duel_stats(winner_id, loser_id):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("UPDATE users SET duels_won = duels_won + 1 WHERE user_id = ?", (winner_id,))
    c.execute("UPDATE users SET duels_lost = duels_lost + 1 WHERE user_id = ?", (loser_id,))
    conn.commit()
    conn.close()

def get_weekly_top(limit=10):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    today = datetime.now().date()
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    c.execute('''SELECT u.user_id, u.username, u.first_name, w.weekly_earnings
                 FROM weekly_stats w
                 JOIN users u ON u.user_id = w.user_id
                 WHERE w.week_start = ?
                 ORDER BY w.weekly_earnings DESC
                 LIMIT ?''', (week_start, limit))
    top = c.fetchall()
    conn.close()
    return top

def get_all_time_top(limit=10):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute('''SELECT user_id, username, first_name, total_won 
                 FROM users 
                 ORDER BY total_won DESC 
                 LIMIT ?''', (limit,))
    top = c.fetchall()
    conn.close()
    return top

def can_claim_daily(user_id):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("SELECT last_daily FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row and row[0]:
        last_claim = datetime.fromisoformat(row[0])
        if datetime.now() - last_claim < timedelta(days=1):
            return False, 24 - (datetime.now() - last_claim).seconds // 3600
    return True, 0

def claim_daily(user_id):
    if can_claim_daily(user_id)[0]:
        conn = sqlite3.connect('casino.db')
        c = conn.cursor()
        now = datetime.now().isoformat()
        c.execute("UPDATE users SET balance = balance + 500, last_daily = ? WHERE user_id = ?", (now, user_id))
        conn.commit()
        conn.close()
        return True
    return False

def can_claim_12h(user_id):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("SELECT last_12h_bonus FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row and row[0]:
        last_claim = datetime.fromisoformat(row[0])
        if datetime.now() - last_claim < timedelta(hours=12):
            return False, 12 - (datetime.now() - last_claim).seconds // 3600
    return True, 0

def claim_12h_bonus(user_id):
    if can_claim_12h(user_id)[0]:
        conn = sqlite3.connect('casino.db')
        c = conn.cursor()
        now = datetime.now().isoformat()
        c.execute("UPDATE users SET balance = balance + 200, last_12h_bonus = ? WHERE user_id = ?", (now, user_id))
        conn.commit()
        conn.close()
        return True
    return False

def check_subscription(user_id):
    try:
        member = bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return member.status in ['member', 'administrator', 'creator']
    except:
        return True

# ============ ИГРЫ ============
SLOT_SYMBOLS = ["🍒", "🍋", "🍊", "🍉", "⭐", "💎", "7️⃣", "🌟"]

def slot_machine(bet):
    reel1 = random.choice(SLOT_SYMBOLS)
    reel2 = random.choice(SLOT_SYMBOLS)
    reel3 = random.choice(SLOT_SYMBOLS)
    win = 0
    if reel1 == reel2 == reel3:
        mult = {"🍒":8, "🍋":12, "🍊":18, "🍉":22, "⭐":40, "💎":80, "7️⃣":400, "🌟":800}.get(reel1, 4)
        win = bet * mult
    elif reel1 == reel2 or reel2 == reel3 or reel1 == reel3:
        win = bet * 2
    return reel1, reel2, reel3, win

def roulette_spin(bet, bet_type, value=None):
    number = random.randint(0, 36)
    color = "ЗЕЛЁНЫЙ" if number == 0 else ("КРАСНЫЙ" if number % 2 == 1 else "ЧЁРНЫЙ")
    win = 0
    if bet_type == "number" and number == value:
        win = bet * 35
    elif bet_type == "color" and value == color:
        win = bet * 2
    elif bet_type == "even" and number != 0 and number % 2 == 0:
        win = bet * 2
    elif bet_type == "odd" and number != 0 and number % 2 == 1:
        win = bet * 2
    return number, color, win

def russian_roulette(bet):
    chambers = [0, 0, 0, 0, 0, 1]
    random.shuffle(chambers)
    shot = random.choice(chambers)
    if shot == 1:
        return False, bet
    else:
        return True, bet * 2

def fortune_wheel(bet):
    sectors = [
        ("💀", 0), ("💀", 0), ("💀", 0),
        ("🍒", 2), ("🍒", 2),
        ("⭐", 3), ("⭐", 3),
        ("💎", 5),
        ("👑", 10),
        ("🌟", 20)
    ]
    sector, multiplier = random.choice(sectors)
    if multiplier == 0:
        return sector, 0, 0
    win = bet * multiplier
    return sector, multiplier, win

def dice_game():
    return random.randint(1, 6)

# ============ ХРАНИЛИЩЕ ДУЭЛЕЙ ============
active_duels = {}

# ============ КЛАВИАТУРЫ ============
def main_keyboard():
    keyboard = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    keyboard.add(
        KeyboardButton("🎮 ИГРЫ"),
        KeyboardButton("📊 СТАТИСТИКА"),
        KeyboardButton("⭐ БАЛАНС"),
        KeyboardButton("🎁 БОНУСЫ")
    )
    return keyboard

def games_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🎰 Слоты", callback_data="game_slots"),
        InlineKeyboardButton("🎲 Рулетка", callback_data="game_roulette"),
        InlineKeyboardButton("🇷🇺 Русская рулетка", callback_data="game_russian"),
        InlineKeyboardButton("🎡 Колесо фортуны", callback_data="game_wheel"),
        InlineKeyboardButton("🎯 Кости", callback_data="game_dice"),
        InlineKeyboardButton("⚔️ Дуэль", callback_data="game_duel")
    )
    return markup

def stats_menu():
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(
        InlineKeyboardButton("⭐ Мой баланс", callback_data="stats_balance"),
        InlineKeyboardButton("🏆 Топ недели", callback_data="stats_weekly"),
        InlineKeyboardButton("👑 Топ всех времён", callback_data="stats_alltime"),
        InlineKeyboardButton("📈 Моя статистика", callback_data="stats_personal")
    )
    return markup

def bonus_menu():
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(
        InlineKeyboardButton("🎁 Ежедневный бонус (+500⭐)", callback_data="bonus_daily"),
        InlineKeyboardButton("⏰ Бонус каждые 12ч (+200⭐)", callback_data="bonus_12h")
    )
    return markup

def slots_menu(balance):
    markup = InlineKeyboardMarkup(row_width=3)
    markup.add(
        InlineKeyboardButton("10 ⭐", callback_data="slot_10"),
        InlineKeyboardButton("50 ⭐", callback_data="slot_50"),
        InlineKeyboardButton("100 ⭐", callback_data="slot_100"),
        InlineKeyboardButton("500 ⭐", callback_data="slot_500"),
        InlineKeyboardButton("1000 ⭐", callback_data="slot_1000"),
        InlineKeyboardButton("🔙 Назад", callback_data="back_to_games")
    )
    return markup

def roulette_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🔴 КРАСНОЕ (x2)", callback_data="roul_red"),
        InlineKeyboardButton("⚫ ЧЁРНОЕ (x2)", callback_data="roul_black"),
        InlineKeyboardButton("🟢 ЗЕЛЁНЫЙ 0 (x35)", callback_data="roul_zero"),
        InlineKeyboardButton("📊 ЧЁТ (x2)", callback_data="roul_even"),
        InlineKeyboardButton("📊 НЕЧЁТ (x2)", callback_data="roul_odd"),
        InlineKeyboardButton("🔢 СВОЁ ЧИСЛО", callback_data="roul_custom"),
        InlineKeyboardButton("🔙 Назад", callback_data="back_to_games")
    )
    return markup

def russian_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("50 ⭐", callback_data="rus_50"),
        InlineKeyboardButton("100 ⭐", callback_data="rus_100"),
        InlineKeyboardButton("250 ⭐", callback_data="rus_250"),
        InlineKeyboardButton("500 ⭐", callback_data="rus_500"),
        InlineKeyboardButton("🔙 Назад", callback_data="back_to_games")
    )
    return markup

def wheel_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("20 ⭐", callback_data="wheel_20"),
        InlineKeyboardButton("50 ⭐", callback_data="wheel_50"),
        InlineKeyboardButton("100 ⭐", callback_data="wheel_100"),
        InlineKeyboardButton("250 ⭐", callback_data="wheel_250"),
        InlineKeyboardButton("🔙 Назад", callback_data="back_to_games")
    )
    return markup

def dice_menu():
    markup = InlineKeyboardMarkup(row_width=3)
    for i in range(1, 7):
        markup.add(InlineKeyboardButton(f"🎲 {i}", callback_data=f"dice_{i}"))
    markup.add(InlineKeyboardButton("🔙 Назад", callback_data="back_to_games"))
    return markup

# ============ ОСНОВНЫЕ ОБРАБОТЧИКИ ============
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    first_name = message.from_user.first_name
    
    user = get_user(user_id)
    if not user:
        balance = create_user(user_id, username, first_name)
    
    if not check_subscription(user_id):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📢 ПОДПИСАТЬСЯ", url=f"https://t.me/{CHANNEL_USERNAME[1:]}"))
        markup.add(InlineKeyboardButton("✅ ПРОВЕРИТЬ", callback_data="check_sub"))
        bot.send_message(message.chat.id, 
            f"🎰✨ ДОБРО ПОЖАЛОВАТЬ В LEECHCASINO! ✨🎰\n\n"
            f"⚠️ ПОДПИШИСЬ НА КАНАЛ:\n{CHANNEL_USERNAME}\n\n"
            f"⭐ После подписки нажми «ПРОВЕРИТЬ»\n"
            f"🎁 За подписку получишь +200 ⭐!", reply_markup=markup)
    else:
        user = get_user(user_id)
        bot.send_message(message.chat.id, 
            f"🎰✨ С ВОЗВРАЩЕНИЕМ, {first_name}! ✨🎰\n\n"
            f"⭐ Баланс: {user[3]} ⭐\n\n👇 ИСПОЛЬЗУЙ КНОПКИ 👇",
            reply_markup=main_keyboard())

@bot.callback_query_handler(func=lambda call: call.data == "check_sub")
def check_sub_callback(call):
    user_id = call.from_user.id
    if check_subscription(user_id):
        conn = sqlite3.connect('casino.db')
        c = conn.cursor()
        c.execute("UPDATE users SET subscribed = 1, balance = balance + 200 WHERE user_id = ? AND subscribed = 0", (user_id,))
        conn.commit()
        conn.close()
        bot.answer_callback_query(call.id, "✅ Подписка подтверждена! +200 ⭐")
        bot.edit_message_text("🎰✨ ДОБРО ПОЖАЛОВАТЬ! ✨🎰\n\nТеперь ты можешь играть! Используй кнопки ниже.",
                              call.message.chat.id, call.message.message_id, reply_markup=main_keyboard())
    else:
        bot.answer_callback_query(call.id, "❌ Ты ещё не подписался! Подпишись и нажми снова.")

@bot.message_handler(func=lambda message: True)
def handle_buttons(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    if not user:
        bot.send_message(message.chat.id, "❌ Отправь /start")
        return
    
    if not check_subscription(user_id):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📢 ПОДПИСАТЬСЯ", url=f"https://t.me/{CHANNEL_USERNAME[1:]}"))
        markup.add(InlineKeyboardButton("✅ ПРОВЕРИТЬ", callback_data="check_sub"))
        bot.send_message(message.chat.id, 
            f"⚠️ ПОДПИШИСЬ НА КАНАЛ:\n{CHANNEL_USERNAME}\n\nПосле подписки нажми «ПРОВЕРИТЬ»", 
            reply_markup=markup)
        return
    
    text = message.text
    
    if text == "🎮 ИГРЫ":
        bot.send_message(message.chat.id, "🎮 ВЫБЕРИ ИГРУ:", reply_markup=games_menu())
    elif text == "📊 СТАТИСТИКА":
        bot.send_message(message.chat.id, "📊 ВЫБЕРИ РАЗДЕЛ:", reply_markup=stats_menu())
    elif text == "⭐ БАЛАНС":
        duels_won = user[10] if len(user) > 10 and user[10] else 0
        duels_lost = user[11] if len(user) > 11 and user[11] else 0
        bot.send_message(message.chat.id, 
            f"⭐ ТВОЙ БАЛАНС: {user[3]} ⭐\n\n"
            f"🏆 Всего выиграно: {user[4]} ⭐\n"
            f"💸 Проиграно: {user[5]} ⭐\n"
            f"🎮 Игр сыграно: {user[6]}\n"
            f"⚔️ Побед в дуэлях: {duels_won}\n"
            f"⚔️ Поражений в дуэлях: {duels_lost}")
    elif text == "🎁 БОНУСЫ":
        bot.send_message(message.chat.id, "🎁 ВЫБЕРИ БОНУС:", reply_markup=bonus_menu())

# ============ СТАТИСТИКА (callback) ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("stats_"))
def handle_stats(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    
    if call.data == "stats_balance":
        duels_won = user[10] if len(user) > 10 and user[10] else 0
        duels_lost = user[11] if len(user) > 11 and user[11] else 0
        bot.edit_message_text(
            f"⭐ ТВОЙ БАЛАНС: {user[3]} ⭐\n\n"
            f"🏆 Всего выиграно: {user[4]} ⭐\n"
            f"💸 Проиграно: {user[5]} ⭐\n"
            f"🎮 Игр сыграно: {user[6]}\n"
            f"⚔️ Побед в дуэлях: {duels_won}\n"
            f"⚔️ Поражений в дуэлях: {duels_lost}",
            call.message.chat.id, call.message.message_id, reply_markup=stats_menu())
    elif call.data == "stats_weekly":
        top = get_weekly_top(10)
        text = "🏆 ТОП НЕДЕЛИ 🏆\n\n"
        if top:
            for i, (uid, un, fn, earnings) in enumerate(top, 1):
                name = fn if fn else (un if un else "Аноним")
                medal = {1:"👑", 2:"🥈", 3:"🥉"}.get(i, "⭐")
                text += f"{medal} {i}. {name[:15]} — {earnings} ⭐\n"
        else:
            text += "Пока нет данных"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=stats_menu())
    elif call.data == "stats_alltime":
        top = get_all_time_top(10)
        text = "👑 ТОП ВСЕХ ВРЕМЁН 👑\n\n"
        if top:
            for i, (uid, un, fn, won) in enumerate(top, 1):
                name = fn if fn else (un if un else "Аноним")
                medal = {1:"👑", 2:"🥈", 3:"🥉"}.get(i, "⭐")
                text += f"{medal} {i}. {name[:15]} — {won} ⭐\n"
        else:
            text += "Пока нет данных"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=stats_menu())
    elif call.data == "stats_personal":
        win_rate = 0
        if user[6] > 0:
            total = user[4] + user[5]
            if total > 0:
                win_rate = (user[4] / total) * 100
        duels_won = user[10] if len(user) > 10 and user[10] else 0
        duels_lost = user[11] if len(user) > 11 and user[11] else 0
        bot.edit_message_text(
            f"📊 ТВОЯ СТАТИСТИКА 📊\n\n"
            f"🎮 Игр сыграно: {user[6]}\n"
            f"🏆 Выиграно: {user[4]} ⭐\n"
            f"💸 Проиграно: {user[5]} ⭐\n"
            f"📈 Профит: {user[4] - user[5]} ⭐\n"
            f"🎯 Процент побед: {win_rate:.1f}%\n"
            f"⚔️ Побед в дуэлях: {duels_won}\n"
            f"⚔️ Поражений в дуэлях: {duels_lost}\n"
            f"⭐ Текущий баланс: {user[3]} ⭐",
            call.message.chat.id, call.message.message_id, reply_markup=stats_menu())
    bot.answer_callback_query(call.id)

# ============ БОНУСЫ (callback) ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("bonus_"))
def handle_bonus(call):
    user_id = call.from_user.id
    
    if call.data == "bonus_daily":
        can, hours = can_claim_daily(user_id)
        if can:
            if claim_daily(user_id):
                new_user = get_user(user_id)
                bot.answer_callback_query(call.id, "🎁 +500 ⭐!")
                bot.edit_message_text(f"✨🎁 ЕЖЕДНЕВНЫЙ БОНУС ПОЛУЧЕН! ✨🎁\n\n+500 ⭐\n⭐ Новый баланс: {new_user[3]} ⭐",
                                      call.message.chat.id, call.message.message_id, reply_markup=bonus_menu())
            else:
                bot.answer_callback_query(call.id, "❌ Ошибка")
        else:
            bot.answer_callback_query(call.id, f"❌ Бонус через {hours} часов!")
    elif call.data == "bonus_12h":
        can, hours = can_claim_12h(user_id)
        if can:
            if claim_12h_bonus(user_id):
                new_user = get_user(user_id)
                bot.answer_callback_query(call.id, "🎁 +200 ⭐!")
                bot.edit_message_text(f"✨🎁 БОНУС КАЖДЫЕ 12 ЧАСОВ! ✨🎁\n\n+200 ⭐\n⭐ Новый баланс: {new_user[3]} ⭐",
                                      call.message.chat.id, call.message.message_id, reply_markup=bonus_menu())
            else:
                bot.answer_callback_query(call.id, "❌ Ошибка")
        else:
            bot.answer_callback_query(call.id, f"❌ Бонус через {hours} часов!")

# ============ НАЗАД К ИГРАМ ============
@bot.callback_query_handler(func=lambda call: call.data == "back_to_games")
def back_to_games(call):
    bot.edit_message_text("🎮 ВЫБЕРИ ИГРУ:", call.message.chat.id, call.message.message_id, reply_markup=games_menu())
    bot.answer_callback_query(call.id)

# ============ МЕНЮ ИГР ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("game_"))
def handle_game_menu(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    balance = user[3] if user else 0
    
    if call.data == "game_slots":
        bot.edit_message_text(f"🎰 СЛОТЫ\n\n⭐ Баланс: {balance} ⭐\nВыбери ставку:", 
                              call.message.chat.id, call.message.message_id, reply_markup=slots_menu(balance))
    elif call.data == "game_roulette":
        bot.edit_message_text(f"🎲 РУЛЕТКА\n\n⭐ Баланс: {balance} ⭐\nВыбери тип ставки:", 
                              call.message.chat.id, call.message.message_id, reply_markup=roulette_menu())
    elif call.data == "game_russian":
        bot.edit_message_text(f"🇷🇺 РУССКАЯ РУЛЕТКА 🇷🇺\n\n🔥 6 патронов, 1 пуля! x2\n⭐ Баланс: {balance} ⭐\nВыбери ставку:", 
                              call.message.chat.id, call.message.message_id, reply_markup=russian_menu())
    elif call.data == "game_wheel":
        bot.edit_message_text(f"🎡 КОЛЕСО ФОРТУНЫ 🎡\n\nСектора: x0, x2, x3, x5, x10, x20!\n⭐ Баланс: {balance} ⭐\nВыбери ставку:", 
                              call.message.chat.id, call.message.message_id, reply_markup=wheel_menu())
    elif call.data == "game_dice":
        bot.edit_message_text(f"🎯 КОСТИ 🎯\n\nУгадай число от 1 до 6, x5!\n⭐ Баланс: {balance} ⭐\nВыбери число:", 
                              call.message.chat.id, call.message.message_id, reply_markup=dice_menu())
    elif call.data == "game_duel":
        bot.send_message(call.message.chat.id, 
            f"⚔️ ДУЭЛЬ ⚔️\n\n"
            f"Введи @username противника и сумму ставки через пробел\n"
            f"Пример: `@stormiky2k 200`\n\n"
            f"⭐ Победитель забирает ставку x2!\n"
            f"🔍 Имя можно писать с ЛЮБОЙ буквы!")
        bot.register_next_step_handler(call.message, create_duel)
    bot.answer_callback_query(call.id)

# ============ СЛОТЫ ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("slot_"))
def handle_slot(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    balance = user[3]
    
    bet = int(call.data.split("_")[1])
    if balance < bet:
        bot.answer_callback_query(call.id, f"❌ Не хватает! Нужно {bet} ⭐")
        return
    
    msg = bot.send_message(call.message.chat.id, "🎰 КРУТИМ БАРАБАНЫ...")
    for frame in ["🎰 █░░░░", "🎰 ██░░░", "🎰 ███░░", "🎰 ████░", "🎰 █████"]:
        time.sleep(0.2)
        bot.edit_message_text(frame, call.message.chat.id, msg.message_id)
    
    r1, r2, r3, win = slot_machine(bet)
    if win > 0:
        update_balance(user_id, win)
        result_text = f"✨🎉 {r1} | {r2} | {r3} 🎉✨\n⭐ ВЫИГРЫШ: +{win} ⭐"
    else:
        update_balance(user_id, -bet)
        result_text = f"😔 {r1} | {r2} | {r3} 😔\n💔 ПОТЕРЯНО: {bet} ⭐"
    
    new_user = get_user(user_id)
    bot.edit_message_text(f"{result_text}\n\n⭐ НОВЫЙ БАЛАНС: {new_user[3]} ⭐", 
                          call.message.chat.id, msg.message_id)
    bot.answer_callback_query(call.id)

# ============ РУЛЕТКА ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("roul_"))
def handle_roulette(call):
    user_id = call.from_user.id
    bet_type = call.data.split("_")[1]
    
    if bet_type == "custom":
        bot.send_message(call.message.chat.id, "🎲 Введите число от 0 до 36:")
        bot.register_next_step_handler(call.message, lambda m: process_custom_roulette(m, user_id))
    else:
        msg = bot.send_message(call.message.chat.id, "💫 Введите сумму ставки:")
        bot.register_next_step_handler(msg, lambda m: process_roulette(m, user_id, bet_type))
    bot.answer_callback_query(call.id)

def process_roulette(message, user_id, bet_type):
    try:
        bet = int(message.text)
        if bet < 10:
            bot.send_message(message.chat.id, "❌ Минимальная ставка: 10 ⭐")
            return
        user = get_user(user_id)
        if bet > user[3]:
            bot.send_message(message.chat.id, f"❌ Недостаточно! Нужно {bet} ⭐")
            return
    except:
        bot.send_message(message.chat.id, "❌ Введи число!")
        return
    
    number, color, win = roulette_spin(bet, bet_type)
    preds = {"red":"КРАСНОЕ", "black":"ЧЁРНОЕ", "zero":"0", "even":"ЧЁТ", "odd":"НЕЧЁТ"}
    pred = preds.get(bet_type, bet_type)
    
    msg = bot.send_message(message.chat.id, "🎲 КРУТИМ РУЛЕТКУ...")
    time.sleep(1)
    
    if win > 0:
        update_balance(user_id, win)
        bot.edit_message_text(f"✨🎉 ВЫПАЛО: {number} {color} 🎉✨\n⭐ ВЫИГРЫШ: +{win} ⭐\n(Ставка: {pred})", 
                              message.chat.id, msg.message_id)
    else:
        update_balance(user_id, -bet)
        bot.edit_message_text(f"😔 ВЫПАЛО: {number} {color} 😔\n💔 ПОТЕРЯНО: {bet} ⭐\n(Ставка: {pred})", 
                              message.chat.id, msg.message_id)
    
    new_user = get_user(user_id)
    bot.send_message(message.chat.id, f"⭐ НОВЫЙ БАЛАНС: {new_user[3]} ⭐")

def process_custom_roulette(message, user_id):
    try:
        number = int(message.text)
        if number < 0 or number > 36:
            bot.send_message(message.chat.id, "❌ Число от 0 до 36!")
            return
        bot.send_message(message.chat.id, "💫 Введите сумму ставки:")
        bot.register_next_step_handler(message, lambda m: finish_custom_roulette(m, user_id, number))
    except:
        bot.send_message(message.chat.id, "❌ Введи число!")

def finish_custom_roulette(message, user_id, number):
    try:
        bet = int(message.text)
        if bet < 10:
            bot.send_message(message.chat.id, "❌ Минимальная ставка: 10 ⭐")
            return
        user = get_user(user_id)
        if bet > user[3]:
            bot.send_message(message.chat.id, f"❌ Недостаточно! Нужно {bet} ⭐")
            return
    except:
        bot.send_message(message.chat.id, "❌ Введи число!")
        return
    
    roll, color, win = roulette_spin(bet, "number", number)
    
    msg = bot.send_message(message.chat.id, "🎲 КРУТИМ РУЛЕТКУ...")
    time.sleep(1)
    
    if win > 0:
        update_balance(user_id, win)
        bot.edit_message_text(f"✨🎉 ВЫПАЛО: {roll} {color} 🎉✨\n⭐ ВЫИГРЫШ: +{win} ⭐\n(Твоё число: {number})", 
                              message.chat.id, msg.message_id)
    else:
        update_balance(user_id, -bet)
        bot.edit_message_text(f"😔 ВЫПАЛО: {roll} {color} 😔\n💔 ПОТЕРЯНО: {bet} ⭐\n(Твоё число: {number})", 
                              message.chat.id, msg.message_id)
    
    new_user = get_user(user_id)
    bot.send_message(message.chat.id, f"⭐ НОВЫЙ БАЛАНС: {new_user[3]} ⭐")

# ============ РУССКАЯ РУЛЕТКА ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("rus_"))
def handle_russian(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    bet = int(call.data.split("_")[1])
    
    if user[3] < bet:
        bot.answer_callback_query(call.id, f"❌ Не хватает! Нужно {bet} ⭐")
        return
    
    msg = bot.send_message(call.message.chat.id, "🇷🇺 КРУТИМ БАРАБАН... 🔫")
    time.sleep(1)
    
    survived, win = russian_roulette(bet)
    if survived:
        update_balance(user_id, win)
        bot.edit_message_text(f"✨🎉 ПУЛЯ ПРОЛЕТЕЛА МИМО! 🎉✨\n\n⭐ ВЫИГРЫШ: +{win} ⭐",
                              call.message.chat.id, msg.message_id)
    else:
        update_balance(user_id, -bet)
        bot.edit_message_text(f"💀 БАХ! ВЫ ПРОИГРАЛИ! 💀\n\n💔 ПОТЕРЯНО: {bet} ⭐",
                              call.message.chat.id, msg.message_id)
    
    new_user = get_user(user_id)
    bot.send_message(call.message.chat.id, f"⭐ НОВЫЙ БАЛАНС: {new_user[3]} ⭐")
    bot.answer_callback_query(call.id)

# ============ КОЛЕСО ФОРТУНЫ ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("wheel_"))
def handle_wheel(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    bet = int(call.data.split("_")[1])
    
    if user[3] < bet:
        bot.answer_callback_query(call.id, f"❌ Не хватает! Нужно {bet} ⭐")
        return
    
    msg = bot.send_message(call.message.chat.id, "🎡 КРУТИМ КОЛЕСО ФОРТУНЫ...")
    for frame in ["🎡 ⚪", "🎡 🔴", "🎡 🟡", "🎡 🟢", "🎡 🔵"]:
        time.sleep(0.2)
        bot.edit_message_text(frame, call.message.chat.id, msg.message_id)
    
    sector, multiplier, win = fortune_wheel(bet)
    
    if win > 0:
        update_balance(user_id, win)
        bot.edit_message_text(f"🎡✨ ВЫПАЛ СЕКТОР: {sector} x{multiplier}! ✨🎡\n\n⭐ ВЫИГРЫШ: +{win} ⭐",
                              call.message.chat.id, msg.message_id)
    else:
        update_balance(user_id, -bet)
        bot.edit_message_text(f"💀 ВЫПАЛ СЕКТОР: {sector} 💀\n\n💔 ПОТЕРЯНО: {bet} ⭐",
                              call.message.chat.id, msg.message_id)
    
    new_user = get_user(user_id)
    bot.send_message(call.message.chat.id, f"⭐ НОВЫЙ БАЛАНС: {new_user[3]} ⭐")
    bot.answer_callback_query(call.id)

# ============ КОСТИ ============
@bot.callback_query_handler(func=lambda call: call.data.startswith("dice_"))
def handle_dice(call):
    user_id = call.from_user.id
    number = int(call.data.split("_")[1])
    bot.send_message(call.message.chat.id, f"💫 Введите сумму ставки для числа {number}:")
    bot.register_next_step_handler(call.message, lambda m: process_dice_bet(m, user_id, number))
    bot.answer_callback_query(call.id)

def process_dice_bet(message, user_id, number):
    try:
        bet = int(message.text)
        if bet < 10:
            bot.send_message(message.chat.id, "❌ Минимальная ставка: 10 ⭐")
            return
        user = get_user(user_id)
        if bet > user[3]:
            bot.send_message(message.chat.id, f"❌ Недостаточно! Нужно {bet} ⭐")
            return
    except:
        bot.send_message(message.chat.id, "❌ Введи число!")
        return
    
    roll = dice_game()
    msg = bot.send_message(message.chat.id, "🎲 БРОСАЕМ КОСТИ...")
    time.sleep(1)
    
    if roll == number:
        win = bet * 5
        update_balance(user_id, win)
        bot.edit_message_text(f"✨🎉 ВЫПАЛО ЧИСЛО: {roll}! 🎉✨\n⭐ ВЫИГРЫШ: +{win} ⭐", 
                              message.chat.id, msg.message_id)
    else:
        update_balance(user_id, -bet)
        bot.edit_message_text(f"😔 ВЫПАЛО ЧИСЛО: {roll} (Ты выбрал {number}) 😔\n💔 ПОТЕРЯНО: {bet} ⭐", 
                              message.chat.id, msg.message_id)
    
    new_user = get_user(user_id)
    bot.send_message(message.chat.id, f"⭐ НОВЫЙ БАЛАНС: {new_user[3]} ⭐")

# ============ ДУЭЛИ ============
def find_user_by_username(username):
    username = username.lower().replace('@', '')
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("SELECT user_id, first_name, username FROM users WHERE LOWER(username) = ? OR LOWER(first_name) = ?", 
              (username, username))
    user = c.fetchone()
    conn.close()
    return user

def create_duel(message):
    try:
        parts = message.text.split()
        if len(parts) != 2:
            bot.send_message(message.chat.id, "❌ Формат: @username 100\nПример: @stormiky2k 200")
            return
        
        target = parts[0].replace('@', '')
        bet = int(parts[1])
        
        if bet < 10:
            bot.send_message(message.chat.id, "❌ Минимальная ставка: 10 ⭐")
            return
        
        user = get_user(message.from_user.id)
        if bet > user[3]:
            bot.send_message(message.chat.id, f"❌ Не хватает! Нужно {bet} ⭐")
            return
        
        opponent = find_user_by_username(target)
        
        if not opponent or opponent[0] == message.from_user.id:
            bot.send_message(message.chat.id, f"❌ Игрок '{target}' не найден! Проверь username.")
            return
        
        duel_id = int(time.time())
        active_duels[duel_id] = {
            'challenger': message.from_user.id,
            'challenger_name': user[2],
            'opponent': opponent[0],
            'opponent_name': opponent[1],
            'bet': bet,
            'status': 'waiting'
        }
        
        markup = InlineKeyboardMarkup()
        markup.add(
            InlineKeyboardButton("✅ ПРИНЯТЬ", callback_data=f"duel_accept_{duel_id}"),
            InlineKeyboardButton("❌ ОТКАЗ", callback_data=f"duel_decline_{duel_id}")
        )
        
        bot.send_message(opponent[0], 
            f"⚔️ ВЫЗОВ НА ДУЭЛЬ! ⚔️\n\n"
            f"👤 {user[2]} вызывает тебя на дуэль!\n"
            f"💰 Ставка: {bet} ⭐\n\n"
            f"Победитель забирает {bet * 2} ⭐!\n\n"
            f"❓ Принимаешь вызов?",
            reply_markup=markup)
        
        bot.send_message(message.chat.id, f"⚔️ Вызов отправлен {opponent[1]}! Ожидаем ответа...")
        
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Ошибка! Пример: @stormiky2k 200")

@bot.callback_query_handler(func=lambda call: call.data.startswith("duel_"))
def handle_duel(call):
    parts = call.data.split("_")
    action = parts[1]
    duel_id = int(parts[2])
    
    if duel_id not in active_duels:
        bot.answer_callback_query(call.id, "❌ Дуэль уже завершена!")
        return
    
    duel = active_duels[duel_id]
    
    if action == "accept":
        if call.from_user.id != duel['opponent']:
            bot.answer_callback_query(call.id, "❌ Это не твоя дуэль!")
            return
        
        opponent = get_user(duel['opponent'])
        if duel['bet'] > opponent[3]:
            bot.answer_callback_query(call.id, f"❌ Недостаточно средств! Нужно {duel['bet']} ⭐")
            bot.edit_message_text(f"❌ {duel['opponent_name']} не может принять дуэль (недостаточно средств)", 
                                  call.message.chat.id, call.message.message_id)
            del active_duels[duel_id]
            return
        
        bot.edit_message_text("⚔️ ДУЭЛЬ НАЧИНАЕТСЯ! ⚔️\n\n🎲 Бросаем кубики...", 
                              call.message.chat.id, call.message.message_id)
        time.sleep(1.5)
        
        challenger_roll = random.randint(1, 100)
        opponent_roll = random.randint(1, 100)
        
        bot.edit_message_text(
            f"⚔️ РЕЗУЛЬТАТЫ БРОСКОВ ⚔️\n\n"
            f"👤 {duel['challenger_name']}: {challenger_roll}\n"
            f"👤 {duel['opponent_name']}: {opponent_roll}\n\n"
            f"⏳ Определяем победителя...",
            call.message.chat.id, call.message.message_id)
        time.sleep(1.5)
        
        if challenger_roll > opponent_roll:
            winner_id = duel['challenger']
            winner_name = duel['challenger_name']
            loser_id = duel['opponent']
        else:
            winner_id = duel['opponent']
            winner_name = duel['opponent_name']
            loser_id = duel['challenger']
        
        win_amount = duel['bet'] * 2
        update_balance(winner_id, win_amount)
        update_balance(loser_id, -duel['bet'])
        update_duel_stats(winner_id, loser_id)
        
        bot.edit_message_text(
            f"✨🎉 ПОБЕДИТЕЛЬ: {winner_name}! 🎉✨\n\n"
            f"🏆 ВЫИГРЫШ: +{win_amount} ⭐",
            call.message.chat.id, call.message.message_id)
        
        bot.send_message(winner_id, f"⚔️ ПОБЕДА! +{win_amount} ⭐")
        bot.send_message(loser_id, f"⚔️ ПОРАЖЕНИЕ... -{duel['bet']} ⭐")
        
        del active_duels[duel_id]
        
    elif action == "decline":
        if call.from_user.id != duel['opponent']:
            bot.answer_callback_query(call.id, "❌ Это не твоя дуэль!")
            return
        
        bot.edit_message_text(f"❌ {duel['opponent_name']} отклонил(а) вызов!", 
                              call.message.chat.id, call.message.message_id)
        bot.send_message(duel['challenger'], f"❌ {duel['opponent_name']} отклонил(а) дуэль!")
        del active_duels[duel_id]
    
    bot.answer_callback_query(call.id)

# ============ ЗАПУСК ============
if __name__ == "__main__":
    init_db()
    print("=" * 50)
    print("🎰✨ LEECHCASINO БОТ ЗАПУЩЕН! ✨🎰")
    print("⭐ ВАЛЮТА: ЗВЁЗДОЧКИ ⭐")
    print("=" * 50)
    
    while True:
        try:
            bot.infinity_polling(timeout=60)
        except Exception as e:
            print(f"Ошибка: {e}")
            time.sleep(5)