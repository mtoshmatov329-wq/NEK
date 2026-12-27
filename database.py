import sqlite3
from datetime import datetime

DB_PATH = "shop.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        lang TEXT DEFAULT 'ru',
        balance REAL DEFAULT 0.0,
        spent REAL DEFAULT 0.0,
        orders_count INTEGER DEFAULT 0,
        referrer_id INTEGER,
        fraud_attempts INTEGER DEFAULT 0,
        is_banned INTEGER DEFAULT 0,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT DEFAULT 'games',
        name TEXT NOT NULL,
        code TEXT NOT NULL,
        input_type TEXT DEFAULT 'digits',
        has_regions INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS regions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        code TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (game_id) REFERENCES games(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL,
        region_id INTEGER DEFAULT 0,
        name TEXT NOT NULL,
        donatix_sku TEXT DEFAULT '',
        price REAL NOT NULL,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (game_id) REFERENCES games(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        order_type TEXT DEFAULT 'product',
        game_name TEXT,
        region_name TEXT,
        product_name TEXT,
        donatix_sku TEXT,
        target_id TEXT,
        quantity INTEGER DEFAULT 1,
        total_price REAL NOT NULL,
        pay_method TEXT,
        status TEXT DEFAULT 'pending',
        receipt_file_id TEXT,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS receipts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        phash TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        order_id INTEGER NOT NULL,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS requisites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bank_name TEXT NOT NULL,
        details TEXT NOT NULL,
        is_active INTEGER DEFAULT 1
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS promocodes (
        code TEXT PRIMARY KEY,
        promo_type TEXT NOT NULL,
        value REAL NOT NULL,
        game_id INTEGER DEFAULT 0,
        uses_left INTEGER NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS promo_uses (
        user_id INTEGER,
        code TEXT,
        PRIMARY KEY (user_id, code)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS buttons_cfg (
        btn_key TEXT PRIMARY KEY,
        label TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        style TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sections_media (
        section_key TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        photo_id TEXT DEFAULT '',
        caption TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS links_op (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        link_type TEXT NOT NULL,
        title TEXT NOT NULL,
        url TEXT NOT NULL,
        chat_id TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        message_text TEXT,
        is_open INTEGER DEFAULT 1,
        created_at TEXT
    )
    """)
    default_settings = {
        "bot_enabled": "1",
        "balance_pay_enabled": "1",
        "card_pay_enabled": "1",
        "night_mode": "0",
        "sleep_time": "01:00-08:00",
        "ref_bonus": "3.0",
        "min_topup": "50.0",
        "donatix_threshold": "50.0",
        "donatix_key": "dx_live__AWnqa7aM7OeuLzvyyQBYgfQbUyp6irHJSXc-76A87c",
    }
    for k, v in default_settings.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    default_buttons = [
        ("btn_games", "🎮 ИГРЫ", 1, ""),
        ("btn_telegram", "✈️ ТЕЛЕГРАМ", 1, ""),
        ("btn_profile", "👤 ПРОФИЛ", 1, ""),
        ("btn_promo", "🎟 ПРОМОКОД", 1, ""),
        ("btn_ref", "👥 РЕФЕРАЛ", 1, ""),
        ("btn_rules", "📜 ПРИВИЛА", 1, ""),
        ("btn_support", "🆘 ПОДДЕРЖКА", 1, ""),
        ("btn_top", "🏆 ТОП ПОКУПАТЕЛ", 1, ""),
        ("btn_topup", "➕ Пополнить баланс", 1, "success"),
        ("btn_my_orders", "📦 Мои заказы", 1, ""),
        ("btn_confirm_data", "✅ Да, всё верно", 1, "success"),
    ]
    for b_key, b_lbl, b_act, b_st in default_buttons:
        cur.execute(
            "INSERT OR IGNORE INTO buttons_cfg (btn_key, label, is_active, style) VALUES (?, ?, ?, ?)",
            (b_key, b_lbl, b_act, b_st)
        )

    default_sections = [
        ("main_menu", "🏠 Главное меню"),
        ("games", "🎮 Раздел Игры"),
        ("telegram", "✈️ Раздел Telegram"),
        ("profile", "👤 Профиль"),
        ("promo", "🎟 Промокод"),
        ("referral", "👥 Реферал"),
        ("rules", "📜 Правила"),
        ("support", "🆘 Поддержка"),
        ("top", "🏆 Топ покупателей"),
    ]
    for s_key, s_title in default_sections:
        cur.execute(
            "INSERT OR IGNORE INTO sections_media (section_key, title) VALUES (?, ?)",
            (s_key, s_title)
        )

    cur.execute("SELECT COUNT(*) FROM games")
    if cur.fetchone()[0] == 0:
        games_seed = [
            ("games", "🔥 FREE FIRE", "freefire", "digits", 1, 1),
            ("games", "🪂 PUBG MOBILE", "pubg", "digits", 0, 1),
            ("games", "🔫 STANDOFF 2", "standoff2", "digits", 0, 1),
            ("games", "⚔️ LEGENDS MOBILE", "mlbb", "digits", 0, 1),
            ("telegram", "⭐ ТГ ЗВЕЗДИ", "tg_stars", "username", 0, 1),
            ("telegram", "💎 ТГ ПРЕМИУМ", "tg_premium", "username", 0, 1),
        ]
        for g in games_seed:
            cur.execute(
                "INSERT INTO games (category, name, code, input_type, has_regions, is_active) VALUES (?, ?, ?, ?, ?, ?)",
                g
            )

        ff_regions = [
            (1, "🇷🇺 СНГ", "cis", 1),
            (1, "🇮🇩 Индонезия", "id", 1),
            (1, "🇧🇷 Бразилия", "br", 1),
        ]
        for r in ff_regions:
            cur.execute("INSERT INTO regions (game_id, name, code, is_active) VALUES (?, ?, ?, ?)", r)

        ff_products = [
            (1, 1, "💎 110 алмазов", "ff_cis_110", 11.0, 1),
            (1, 1, "💎 341 алмазов", "ff_cis_341", 32.0, 1),
            (1, 1, "💎 520+52 алмазов", "ff_cis_572", 50.0, 1),
            (1, 1, "💎 1100+66 алмазов", "ff_cis_1166", 100.0, 1),
            (1, 1, "🎫 Ваучер на неделю", "ff_cis_week", 20.0, 1),
            (1, 1, "🎫 Ваучер на месяц", "ff_cis_month", 70.0, 1),
            (2, 0, "💵 60 UC", "pubg_60", 11.0, 1),
            (2, 0, "💵 325 UC", "pubg_325", 52.0, 1),
            (2, 0, "💵 660 UC", "pubg_660", 102.0, 1),
            (3, 0, "🪙 100 Gold", "so2_100", 14.0, 1),
            (3, 0, "🪙 500 Gold", "so2_500", 65.0, 1),
            (4, 0, "💎 86 Алмазов", "mlbb_86", 16.0, 1),
            (4, 0, "💎 172 Алмазов", "mlbb_172", 31.0, 1),
            (5, 0, "⭐ 50 Stars", "stars_50", 10.0, 1),
            (5, 0, "⭐ 100 Stars", "stars_100", 19.0, 1),
            (5, 0, "⭐ 500 Stars", "stars_500", 92.0, 1),
            (6, 0, "💎 Premium 3 месяца", "prem_3m", 145.0, 1),
            (6, 0, "💎 Premium 6 месяцев", "prem_6m", 195.0, 1),
            (6, 0, "💎 Premium 12 месяцев", "prem_12m", 350.0, 1),
        ]
        for p in ff_products:
            cur.execute(
                "INSERT INTO products (game_id, region_id, name, donatix_sku, price, is_active) VALUES (?, ?, ?, ?, ?, ?)",
                p
            )

        cur.execute(
            "INSERT INTO requisites (bank_name, details, is_active) VALUES (?, ?, ?)",
            ("🏦 Душанбе Сити (DC Wallet)", "+992 00 000 00 00 (Имя Ф.)", 1)
        )
        cur.execute(
            "INSERT INTO requisites (bank_name, details, is_active) VALUES (?, ?, ?)",
            ("🟢 Алиф (Alif Mobi)", "+992 00 000 00 00 (Имя Ф.)", 1)
        )

    cur.execute("INSERT OR IGNORE INTO sqlite_sequence (name, seq) VALUES ('orders', 1000)")

    conn.commit()
    conn.close()


def get_setting(key: str, default: str = "") -> str:
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def get_user(user_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return row


def register_user(user_id: int, username: str, full_name: str, referrer_id: int = None) -> bool:
    conn = get_conn()
    existing = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if existing:
        conn.execute(
            "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
            (username or "", full_name or "", user_id)
        )
        conn.commit()
        conn.close()
        return False

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO users (user_id, username, full_name, referrer_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, username or "", full_name or "", referrer_id, now)
    )
    conn.commit()
    conn.close()
    return True
