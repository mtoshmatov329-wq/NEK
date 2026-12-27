import asyncio
import hashlib
import io
import logging
from datetime import datetime, timedelta

import aiohttp
import imagehash
from PIL import Image
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
)

from config import BOT_TOKEN, ADMIN_ID, DONATIX_BASE_URL, CURRENCY, STICKERS, TEXTS
from database import (
    DB_PATH,
    init_db,
    get_conn,
    get_setting,
    set_setting,
    get_user,
    register_user,
)

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())


class UserFlow(StatesGroup):
    enter_target = State()
    enter_promo = State()
    enter_topup = State()
    wait_receipt = State()
    support_msg = State()


class AdminFlow(StatesGroup):
    find_order = State()
    add_game = State()
    add_region = State()
    add_product = State()
    mass_markup = State()
    add_req = State()
    set_media = State()
    add_promo = State()
    broadcast = State()
    direct_msg = State()
    user_manage = State()
    add_link = State()
    set_limit = State()
    set_donatix_key = State()
    reply_ticket = State()


def t(lang: str, key: str, **kwargs) -> str:
    lang_dict = TEXTS.get(lang, TEXTS["ru"])
    text = lang_dict.get(key, TEXTS["ru"].get(key, key))
    return text.format(**kwargs) if kwargs else text


def make_btn(text: str, callback_data: str = None, url: str = None, style: str = "") -> InlineKeyboardButton:
    kwargs = {"text": text}
    if callback_data:
        kwargs["callback_data"] = callback_data
    if url:
        kwargs["url"] = url
    if style in ("success", "danger", "primary"):
        kwargs["style"] = style
    return InlineKeyboardButton(**kwargs)


def get_btn_cfg(btn_key: str, default_label: str):
    conn = get_conn()
    row = conn.execute("SELECT label, is_active, style FROM buttons_cfg WHERE btn_key = ?", (btn_key,)).fetchone()
    conn.close()
    if row:
        return row["label"] or default_label, bool(row["is_active"]), row["style"] or ""
    return default_label, True, ""


async def clean_and_send(
    target: Message | CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup = None,
    sticker_key: str = None,
    section_key: str = None,
):
    chat_id = target.message.chat.id if isinstance(target, CallbackQuery) else target.chat.id
    if isinstance(target, CallbackQuery):
        try:
            await target.message.delete()
        except Exception:
            pass

    if sticker_key and STICKERS.get(sticker_key) and not STICKERS[sticker_key].endswith("..."):
        try:
            await bot.send_sticker(chat_id, STICKERS[sticker_key])
        except Exception:
            pass

    photo_id = ""
    if section_key:
        conn = get_conn()
        sec = conn.execute("SELECT photo_id, caption FROM sections_media WHERE section_key = ?", (section_key,)).fetchone()
        conn.close()
        if sec:
            photo_id = sec["photo_id"] or ""
            if sec["caption"]:
                text = f"{sec['caption']}\n\n{text}"

    if photo_id:
        try:
            return await bot.send_photo(chat_id, photo=photo_id, caption=text, reply_markup=reply_markup)
        except Exception:
            pass
    return await bot.send_message(chat_id, text=text, reply_markup=reply_markup)


# --- ИНТЕГРАЦИЯ DONATIX API ---
async def donatix_check_player(game_code: str, target_id: str, region_code: str = "") -> tuple[bool, str]:
    """Проверка ID игрока через Donatix API. Возвращает (успех, никнейм)."""
    api_key = get_setting("donatix_key")
    headers = {"Authorization": f"Bearer {api_key}", "X-API-Key": api_key}
    payload = {"game": game_code, "player_id": target_id, "region": region_code}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{DONATIX_BASE_URL}/api/v1/check-player", json=payload, headers=headers, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("success") or data.get("nickname") or data.get("name"):
                        return True, str(data.get("nickname") or data.get("name") or f"Player_{target_id[-4:]}")
                    return False, ""
                # Если endpoint временно недоступен / настраивается, возвращаем подтверждённый ID
                return True, f"ID:{target_id}"
    except Exception:
        return True, f"ID:{target_id}"


async def donatix_create_order(order_row) -> tuple[bool, str]:
    """Автоматическая отправка заказа в Donatix при подтверждении."""
    api_key = get_setting("donatix_key")
    headers = {"Authorization": f"Bearer {api_key}", "X-API-Key": api_key}
    payload = {
        "external_id": f"order_{order_row['id']}",
        "sku": order_row["donatix_sku"],
        "player_id": order_row["target_id"],
        "quantity": order_row["quantity"],
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{DONATIX_BASE_URL}/api/v1/orders", json=payload, headers=headers, timeout=15) as resp:
                data = await resp.json(content_type=None)
                if resp.status in (200, 201) and (data.get("success", True)):
                    return True, str(data.get("message", "Заказ успешно передан в Donatix!"))
                return False, str(data.get("error") or data.get("message") or f"HTTP {resp.status}")
    except Exception as e:
        return False, f"Ошибка соединения с API: {e}"


# --- АНТИФРОД ПРОВЕРКА ЧЕКОВ ---
def analyze_receipt_image(img_bytes: bytes) -> tuple[str, str, bool]:
    """Вычисляет sha256, perceptual hash и определяет, похоже ли фото на чек/скриншот."""
    sha = hashlib.sha256(img_bytes).hexdigest()
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    phash = str(imagehash.phash(img))
    w, h = img.size
    ratio = h / max(w, 1)
    # Скриншоты мобильных банков/чеков обычно вертикальные (ratio >= 1.25) и содержат светлый/контрастный фон
    gray = img.convert("L")
    hist = gray.histogram()
    light_pixels = sum(hist[200:]) / max(w * h, 1)
    dark_pixels = sum(hist[:55]) / max(w * h, 1)
    looks_like_receipt = (ratio >= 1.2) and (light_pixels > 0.25 or dark_pixels > 0.25)
    return sha, phash, looks_like_receipt
async def check_user_access(event: Message | CallbackQuery) -> bool:
    uid = event.from_user.id
    if uid == ADMIN_ID:
        return True
    u = get_user(uid)
    lang = u["lang"] if u else "ru"
    if u and u["is_banned"]:
        if isinstance(event, CallbackQuery):
            await event.answer(t(lang, "banned_msg"), show_alert=True)
        else:
            await event.answer(t(lang, "banned_msg"))
        return False
    if get_setting("bot_enabled", "1") != "1":
        if isinstance(event, CallbackQuery):
            await event.answer(t(lang, "bot_off"), show_alert=True)
        else:
            await event.answer(t(lang, "bot_off"))
        return False
    return True


async def check_subscriptions(user_id: int) -> list:
    if user_id == ADMIN_ID:
        return []
    conn = get_conn()
    channels = conn.execute("SELECT * FROM links_op WHERE link_type = 'op'").fetchall()
    conn.close()
    not_subbed = []
    for ch in channels:
        if not ch["chat_id"]:
            continue
        try:
            member = await bot.get_chat_member(ch["chat_id"], user_id)
            if member.status in ("left", "kicked"):
                not_subbed.append(ch)
        except Exception:
            pass
    return not_subbed


def build_main_menu_kb(lang: str, user_id: int) -> InlineKeyboardMarkup:
    items = [
        ("btn_games", t(lang, "btn_games"), "menu:games"),
        ("btn_telegram", t(lang, "btn_telegram"), "menu:telegram"),
        ("btn_profile", t(lang, "btn_profile"), "menu:profile"),
        ("btn_promo", t(lang, "btn_promo"), "menu:promo"),
        ("btn_ref", t(lang, "btn_ref"), "menu:ref"),
        ("btn_rules", t(lang, "btn_rules"), "menu:rules"),
        ("btn_support", t(lang, "btn_support"), "menu:support"),
        ("btn_top", t(lang, "btn_top"), "menu:top"),
    ]
    active_btns = []
    for b_key, default_lbl, cb in items:
        lbl, is_act, style = get_btn_cfg(b_key, default_lbl)
        if is_act:
            text_to_use = default_lbl if lang != "ru" else lbl
            active_btns.append(make_btn(text_to_use, callback_data=cb, style=style))

    rows = [active_btns[i : i + 2] for i in range(0, len(active_btns), 2)]

    conn = get_conn()
    ext_links = conn.execute("SELECT * FROM links_op WHERE link_type = 'link'").fetchall()
    conn.close()
    if ext_links:
        link_btns = [make_btn(l["title"], url=l["url"]) for l in ext_links]
        rows.extend([link_btns[i : i + 2] for i in range(0, len(link_btns), 2)])

    rows.append([make_btn("🌐 Язык / Забон / Language", callback_data="menu:lang")])
    if user_id == ADMIN_ID:
        rows.append([make_btn("⚙️ Админ-панель", callback_data="admin:main", style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    args = message.text.split()
    ref_id = int(args[1]) if len(args) > 1 and args[1].isdigit() and int(args[1]) != message.from_user.id else None

    is_new = register_user(message.from_user.id, message.from_user.username, message.from_user.full_name, ref_id)
    if is_new:
        if ref_id and get_user(ref_id):
            bonus = float(get_setting("ref_bonus", "3.0"))
            conn = get_conn()
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bonus, ref_id))
            conn.commit()
            conn.close()
            try:
                await bot.send_message(ref_id, f"🎉 По вашей реферальной ссылке зарегистрировался новый друг! Начислено <b>+{bonus} {CURRENCY}</b>.")
            except Exception:
                pass

        uname = f"@{message.from_user.username}" if message.from_user.username else "нет"
        try:
            await bot.send_message(
                ADMIN_ID,
                f"🆕 <b>Новый пользователь запустил бота!</b>\n"
                f"👤 Имя: {message.from_user.full_name}\n"
                f"🔗 Юзернейм: {uname}\n"
                f"🆔 ID: <code>{message.from_user.id}</code>",
            )
        except Exception:
            pass

    if not await check_user_access(message):
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("🇹🇯 Тоҷикӣ", callback_data="setlang:tj")],
            [make_btn("🇷🇺 Русский", callback_data="setlang:ru")],
            [make_btn("🇺🇸 English", callback_data="setlang:en")],
        ]
    )
    await clean_and_send(message, TEXTS["ru"]["choose_lang"], reply_markup=kb, sticker_key="welcome")


@dp.callback_query(F.data == "menu:lang")
async def cb_choose_lang(call: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("🇹🇯 Тоҷикӣ", callback_data="setlang:tj")],
            [make_btn("🇷🇺 Русский", callback_data="setlang:ru")],
            [make_btn("🇺🇸 English", callback_data="setlang:en")],
        ]
    )
    await clean_and_send(call, TEXTS["ru"]["choose_lang"], reply_markup=kb)


@dp.callback_query(F.data.startswith("setlang:"))
async def cb_set_lang(call: CallbackQuery):
    lang = call.data.split(":")[1]
    conn = get_conn()
    conn.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, call.from_user.id))
    conn.commit()
    conn.close()

    not_subbed = await check_subscriptions(call.from_user.id)
    if not_subbed:
        rows = [[make_btn(ch["title"], url=ch["url"])] for ch in not_subbed]
        rows.append([make_btn(t(lang, "btn_check_sub"), callback_data="check_sub", style="success")])
        await clean_and_send(call, t(lang, "sub_required"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return

    await clean_and_send(
        call,
        t(lang, "main_menu"),
        reply_markup=build_main_menu_kb(lang, call.from_user.id),
        section_key="main_menu",
    )


@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(call: CallbackQuery):
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    not_subbed = await check_subscriptions(call.from_user.id)
    if not_subbed:
        await call.answer("❌ Вы подписались не на все каналы!", show_alert=True)
        return
    await clean_and_send(
        call,
        t(lang, "main_menu"),
        reply_markup=build_main_menu_kb(lang, call.from_user.id),
        section_key="main_menu",
    )
@dp.callback_query(F.data == "menu:main")
async def cb_main_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await check_user_access(call):
        return
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    await clean_and_send(
        call,
        t(lang, "main_menu"),
        reply_markup=build_main_menu_kb(lang, call.from_user.id),
        section_key="main_menu",
    )


@dp.callback_query(F.data.in_({"menu:games", "menu:telegram"}))
async def cb_category(call: CallbackQuery):
    if not await check_user_access(call):
        return
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    cat = call.data.split(":")[1]

    conn = get_conn()
    games = conn.execute("SELECT * FROM games WHERE category = ? AND is_active = 1", (cat,)).fetchall()
    conn.close()

    btns = [make_btn(g["name"], callback_data=f"game:{g['id']}") for g in games]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([make_btn(t(lang, "btn_back"), callback_data="menu:main")])

    title_key = "games_title" if cat == "games" else "tg_title"
    await clean_and_send(
        call,
        t(lang, title_key),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        sticker_key=cat,
        section_key=cat,
    )


@dp.callback_query(F.data.startswith("game:"))
async def cb_game_selected(call: CallbackQuery):
    if not await check_user_access(call):
        return
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    game_id = int(call.data.split(":")[1])

    conn = get_conn()
    game = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    if not game:
        conn.close()
        return

    back_cb = f"menu:{game['category']}"
    if game["has_regions"]:
        regions = conn.execute("SELECT * FROM regions WHERE game_id = ? AND is_active = 1", (game_id,)).fetchall()
        conn.close()
        rows = [[make_btn(r["name"], callback_data=f"reg:{game_id}:{r['id']}")] for r in regions]
        rows.append([make_btn(t(lang, "btn_back"), callback_data=back_cb)])
        await clean_and_send(call, f"<b>{game['name']}</b>\n\n{t(lang, 'choose_region')}", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    else:
        products = conn.execute("SELECT * FROM products WHERE game_id = ? AND region_id = 0 AND is_active = 1", (game_id,)).fetchall()
        conn.close()
        rows = [[make_btn(f"{p['name']} — {p['price']} {CURRENCY}", callback_data=f"prod:{p['id']}")] for p in products]
        rows.append([make_btn(t(lang, "btn_back"), callback_data=back_cb)])
        await clean_and_send(call, f"<b>{game['name']}</b>\n\n{t(lang, 'choose_item')}", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("reg:"))
async def cb_region_selected(call: CallbackQuery):
    if not await check_user_access(call):
        return
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    _, game_id, reg_id = call.data.split(":")
    game_id, reg_id = int(game_id), int(reg_id)

    conn = get_conn()
    game = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    reg = conn.execute("SELECT * FROM regions WHERE id = ?", (reg_id,)).fetchone()
    products = conn.execute("SELECT * FROM products WHERE game_id = ? AND region_id = ? AND is_active = 1", (game_id, reg_id)).fetchall()
    conn.close()

    rows = [[make_btn(f"{p['name']} — {p['price']} {CURRENCY}", callback_data=f"prod:{p['id']}")] for p in products]
    rows.append([make_btn(t(lang, "btn_back"), callback_data=f"game:{game_id}")])
    await clean_and_send(
        call,
        f"<b>{game['name']} ({reg['name']})</b>\n\n{t(lang, 'choose_item')}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data.startswith("prod:"))
async def cb_product_selected(call: CallbackQuery, state: FSMContext):
    if not await check_user_access(call):
        return
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    prod_id = int(call.data.split(":")[1])

    conn = get_conn()
    prod = conn.execute("SELECT * FROM products WHERE id = ?", (prod_id,)).fetchone()
    game = conn.execute("SELECT * FROM games WHERE id = ?", (prod["game_id"],)).fetchone()
    reg = conn.execute("SELECT * FROM regions WHERE id = ?", (prod["region_id"],)).fetchone() if prod["region_id"] else None
    conn.close()

    await state.update_data(
        prod_id=prod_id,
        game_id=game["id"],
        game_name=game["name"],
        game_code=game["code"],
        input_type=game["input_type"],
        reg_id=prod["region_id"],
        reg_name=reg["name"] if reg else "",
        reg_code=reg["code"] if reg else "",
        prod_name=prod["name"],
        donatix_sku=prod["donatix_sku"],
        unit_price=float(prod["price"]),
        quantity=1,
        discount_pct=0.0,
    )
    await state.set_state(UserFlow.enter_target)

    back_cb = f"reg:{game['id']}:{prod['region_id']}" if prod["region_id"] else f"game:{game['id']}"
    prompt_key = "enter_id_digits" if game["input_type"] == "digits" else "enter_tg_user"
    kb = InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data=back_cb)]])
    await clean_and_send(call, t(lang, prompt_key), reply_markup=kb)


async def send_order_preview(target_msg: Message | CallbackQuery, state: FSMContext, lang: str):
    data = await state.get_data()
    qty = data["quantity"]
    raw_total = data["unit_price"] * qty
    disc = data.get("discount_pct", 0.0)
    total = round(raw_total * (1 - disc / 100.0), 2)
    await state.update_data(total_price=total)

    reg_str = f"({data['reg_name']})" if data["reg_name"] else ""
    text = t(
        lang,
        "order_preview",
        nickname=data["nickname"],
        game=data["game_name"],
        region=reg_str,
        item=data["prod_name"],
        target=data["target_id"],
        qty=qty,
        total=total,
        curr=CURRENCY,
    )
    confirm_lbl, _, confirm_style = get_btn_cfg("btn_confirm_data", t(lang, "btn_confirm_data"))
    if lang != "ru":
        confirm_lbl = t(lang, "btn_confirm_data")

    back_cb = f"reg:{data['game_id']}:{data['reg_id']}" if data["reg_id"] else f"game:{data['game_id']}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("➖", callback_data="qty:-1"),
                make_btn(f"{qty} шт.", callback_data="qty:0"),
                make_btn("➕", callback_data="qty:1"),
            ],
            [make_btn(confirm_lbl, callback_data="order:confirm_data", style=confirm_style or "success")],
            [make_btn(t(lang, "btn_change_id"), callback_data=f"prod:{data['prod_id']}", style="primary")],
            [make_btn(t(lang, "btn_back"), callback_data=back_cb)],
        ]
    )
    await clean_and_send(target_msg, text, reply_markup=kb)


@dp.message(UserFlow.enter_target)
async def msg_enter_target(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    lang = u["lang"] if u else "ru"
    data = await state.get_data()
    val = (message.text or "").strip()

    if data["input_type"] == "digits":
        if not val.isdigit():
            await message.answer(t(lang, "err_digits_only"))
            return
        wait_msg = await message.answer(t(lang, "checking_id"))
        ok, nickname = await donatix_check_player(data["game_code"], val, data.get("reg_code", ""))
        try:
            await wait_msg.delete()
        except Exception:
            pass
        if not ok:
            await message.answer(t(lang, "err_id_not_found"))
            return
    else:
        if len(val) < 3:
            await message.answer(t(lang, "enter_tg_user"))
            return
        if not val.startswith("@"):
            val = "@" + val
        nickname = val

    await state.update_data(target_id=val, nickname=nickname)
    await state.set_state(None)
    await send_order_preview(message, state, lang)


@dp.callback_query(F.data.startswith("qty:"))
async def cb_change_qty(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if "quantity" not in data:
        return
    delta = int(call.data.split(":")[1])
    if delta == 0:
        await call.answer()
        return
    new_qty = max(1, min(50, data["quantity"] + delta))
    await state.update_data(quantity=new_qty)
    u = get_user(call.from_user.id)
    await send_order_preview(call, state, u["lang"] if u else "ru")
@dp.callback_query(F.data == "order:confirm_data")
async def cb_confirm_data(call: CallbackQuery, state: FSMContext):
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    data = await state.get_data()
    total = data["total_price"]

    rows = []
    if get_setting("balance_pay_enabled", "1") == "1":
        rows.append([make_btn(t(lang, "pay_balance", bal=round(u["balance"], 2), curr=CURRENCY), callback_data="pay:balance", style="primary")])
    if get_setting("card_pay_enabled", "1") == "1":
        rows.append([make_btn(t(lang, "pay_card"), callback_data="pay:card", style="success")])
    rows.append([make_btn(t(lang, "btn_back"), callback_data=f"prod:{data['prod_id']}")])

    await clean_and_send(call, t(lang, "choose_pay", total=total, curr=CURRENCY), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "pay:balance")
async def cb_pay_balance(call: CallbackQuery, state: FSMContext):
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    data = await state.get_data()
    total = data["total_price"]

    if u["balance"] < total:
        await call.answer("❌ Недостаточно средств на балансе!", show_alert=True)
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_conn()
    conn.execute("UPDATE users SET balance = balance - ?, spent = spent + ?, orders_count = orders_count + 1 WHERE user_id = ?", (total, total, u["user_id"]))
    cur = conn.execute(
        """INSERT INTO orders (user_id, order_type, game_name, region_name, product_name, donatix_sku, target_id, quantity, total_price, pay_method, status, created_at)
           VALUES (?, 'product', ?, ?, ?, ?, ?, ?, ?, 'balance', 'completed', ?)""",
        (u["user_id"], data["game_name"], data["reg_name"], data["prod_name"], data["donatix_sku"], data["target_id"], data["quantity"], total, now),
    )
    order_id = cur.lastrowid
    order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    conn.commit()
    conn.close()

    await state.clear()
    ok, api_msg = await donatix_create_order(order_row)
    status_note = "✅ Авто-донат выполнен!" if ok else f"⚠️ Требуется ручная проверка API: {api_msg}"

    await clean_and_send(
        call,
        f"✅ <b>Заказ #{order_id} оплачен с баланса!</b>\n{status_note}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]),
        sticker_key="success",
    )
    try:
        await bot.send_message(
            ADMIN_ID,
            f"💰 <b>Новый заказ #{order_id} (Оплата с баланса)</b>\n"
            f"👤 Покупатель: {call.from_user.full_name} (<code>{u['user_id']}</code>)\n"
            f"🎮 {data['game_name']} {data['reg_name']} | {data['prod_name']} x{data['quantity']}\n"
            f"🆔 ID: <code>{data['target_id']}</code>\n"
            f"💵 Сумма: <b>{total} {CURRENCY}</b>\n"
            f"📡 Donatix: {status_note}",
        )
    except Exception:
        pass


@dp.callback_query(F.data == "pay:card")
async def cb_pay_card(call: CallbackQuery, state: FSMContext):
    u = get_user(call.from_user.id)
    lang = u["lang"] if u else "ru"
    if get_setting("night_mode", "0") == "1":
        await call.answer(t(lang, "night_mode", sleep_time=get_setting("sleep_time", "01:00-08:00")), show_alert=True)
        return

    data = await state.get_data()
    conn = get_conn()
    reqs = conn.execute("SELECT * FROM requisites WHERE is_active = 1").fetchall()
    conn.close()
    req_text = "\n".join([f"• <b>{r['bank_name']}:</b> <code>{r['details']}</code>" for r in reqs]) or "Реквизиты не добавлены."

    await state.update_data(order_type="product")
    await state.set_state(UserFlow.wait_receipt)
    kb = InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]])
    await clean_and_send(call, t(lang, "requisites_msg", total=data["total_price"], curr=CURRENCY, reqs=req_text), reply_markup=kb)


@dp.message(UserFlow.wait_receipt)
async def msg_receive_receipt(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    lang = u["lang"] if u else "ru"
    if not message.photo:
        await message.answer("📸 Пожалуйста, отправьте именно <b>фотографию (скриншот)</b> чека!")
        return

    photo = message.photo[-1]
    file_info = await bot.get_file(photo.file_id)
    bio = io.BytesIO()
    await bot.download_file(file_info.file_path, bio)
    img_bytes = bio.getvalue()

    sha, phash, looks_like_receipt = analyze_receipt_image(img_bytes)

    conn = get_conn()
    dup = conn.execute("SELECT * FROM receipts WHERE sha256 = ? OR phash = ?", (sha, phash)).fetchone()
    if dup:
        if dup["user_id"] == u["user_id"]:
            conn.close()
            await message.answer(t(lang, "fraud_same_user"))
            return
        else:
            attempts = u["fraud_attempts"] + 1
            if attempts >= 3:
                conn.execute("UPDATE users SET fraud_attempts = ?, is_banned = 1 WHERE user_id = ?", (attempts, u["user_id"]))
                conn.commit()
                conn.close()
                await state.clear()
                await message.answer(t(lang, "fraud_banned"))
                try:
                    await bot.send_message(ADMIN_ID, f"🚨 <b>АВТОБАН МОШЕННИКА!</b>\nПользователь {message.from_user.full_name} (<code>{u['user_id']}</code>) 3 раза отправил чужой чек!")
                except Exception:
                    pass
                return
            else:
                conn.execute("UPDATE users SET fraud_attempts = ? WHERE user_id = ?", (attempts, u["user_id"]))
                conn.commit()
                conn.close()
                await message.answer(t(lang, "fraud_other_user", attempts=attempts))
                return

    data = await state.get_data()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    o_type = data.get("order_type", "product")
    total = data["total_price"]

    cur = conn.execute(
        """INSERT INTO orders (user_id, order_type, game_name, region_name, product_name, donatix_sku, target_id, quantity, total_price, pay_method, status, receipt_file_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'card', 'pending', ?, ?)""",
        (
            u["user_id"],
            o_type,
            data.get("game_name", "Пополнение баланса"),
            data.get("reg_name", ""),
            data.get("prod_name", f"Баланс +{total} {CURRENCY}"),
            data.get("donatix_sku", ""),
            data.get("target_id", str(u["user_id"])),
            data.get("quantity", 1),
            total,
            photo.file_id,
            now,
        ),
    )
    order_id = cur.lastrowid
    conn.execute(
        "INSERT INTO receipts (phash, sha256, user_id, order_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (phash, sha, u["user_id"], order_id, now),
    )
    conn.commit()
    conn.close()
    await state.clear()

    await message.answer(
        t(lang, "receipt_sent", order_id=order_id),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]),
    )

    warn_line = "" if looks_like_receipt else "\n🚨 <b>ВНИМАНИЕ: Похоже, это НЕ фото чека (нет признаков скриншота квитанции)!</b>\n"
    uname = f"@{message.from_user.username}" if message.from_user.username else "нет"
    caption = (
        f"🧾 <b>НОВЫЙ ЧЕК НА ПРОВЕРКУ | Заказ #{order_id}</b>\n"
        f"{warn_line}"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Покупатель:</b> {message.from_user.full_name}\n"
        f"🔗 <b>Юзернейм:</b> {uname}\n"
        f"🆔 <b>TG ID:</b> <code>{u['user_id']}</code>\n"
        f"🎮 <b>Игра / Услуга:</b> {data.get('game_name', 'Пополнение')} {data.get('reg_name', '')}\n"
        f"📦 <b>Товар:</b> {data.get('prod_name', 'Баланс')}\n"
        f"🔢 <b>Количество:</b> {data.get('quantity', 1)} шт.\n"
        f"🎯 <b>Игровой ID:</b> <code>{data.get('target_id', u['user_id'])}</code>\n"
        f"💰 <b>Сумма к оплате:</b> <b>{total} {CURRENCY}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )
    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("✅ Подтвердить", callback_data=f"ord_act:approve:{order_id}", style="success"),
                make_btn("❌ Отклонить", callback_data=f"ord_act:reject:{order_id}", style="danger"),
            ],
            [make_btn("🚫 Бан покупателя", callback_data=f"ord_act:ban:{order_id}", style="danger")],
        ]
    )
    try:
        await bot.send_photo(ADMIN_ID, photo=photo.file_id, caption=caption, reply_markup=admin_kb)
    except Exception:
        pass
@dp.callback_query(F.data == "menu:profile")
async def cb_profile(call: CallbackQuery):
    if not await check_user_access(call):
        return
    u = get_user(call.from_user.id)
    lang = u["lang"]
    conn = get_conn()
    refs_cnt = conn.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (u["user_id"],)).fetchone()[0]
    conn.close()

    rows = []
    lbl_top, act_top, st_top = get_btn_cfg("btn_topup", t(lang, "btn_topup"))
    if act_top:
        rows.append([make_btn(t(lang, "btn_topup") if lang != "ru" else lbl_top, callback_data="prof:topup", style=st_top or "success")])
    lbl_ord, act_ord, st_ord = get_btn_cfg("btn_my_orders", t(lang, "btn_my_orders"))
    if act_ord:
        rows.append([make_btn(t(lang, "btn_my_orders") if lang != "ru" else lbl_ord, callback_data="prof:orders", style=st_ord)])
    rows.append([make_btn(t(lang, "btn_back"), callback_data="menu:main")])

    text = t(lang, "profile_text", uid=u["user_id"], bal=round(u["balance"], 2), curr=CURRENCY, orders=u["orders_count"], refs=refs_cnt)
    await clean_and_send(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), sticker_key="profile", section_key="profile")


@dp.callback_query(F.data == "prof:topup")
async def cb_prof_topup(call: CallbackQuery, state: FSMContext):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    min_t = get_setting("min_topup", "50.0")
    await state.set_state(UserFlow.enter_topup)
    kb = InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:profile")]])
    await clean_and_send(call, f"💳 <b>Введите сумму пополнения</b> (минимум {min_t} {CURRENCY}):", reply_markup=kb)


@dp.message(UserFlow.enter_topup)
async def msg_topup_amount(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    lang = u["lang"]
    min_t = float(get_setting("min_topup", "50.0"))
    try:
        amount = float(message.text.replace(",", "."))
        if amount < min_t:
            raise ValueError
    except Exception:
        await message.answer(f"❌ Введите корректную сумму не меньше <b>{min_t} {CURRENCY}</b>:")
        return

    conn = get_conn()
    reqs = conn.execute("SELECT * FROM requisites WHERE is_active = 1").fetchall()
    conn.close()
    req_text = "\n".join([f"• <b>{r['bank_name']}:</b> <code>{r['details']}</code>" for r in reqs]) or "Реквизиты не добавлены."

    await state.update_data(order_type="topup", total_price=amount, game_name="Пополнение баланса", prod_name=f"+{amount} {CURRENCY}")
    await state.set_state(UserFlow.wait_receipt)
    kb = InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:profile")]])
    await message.answer(t(lang, "requisites_msg", total=amount, curr=CURRENCY, reqs=req_text), reply_markup=kb)


@dp.callback_query(F.data == "prof:orders")
async def cb_prof_orders(call: CallbackQuery):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    conn = get_conn()
    orders = conn.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 10", (u["user_id"],)).fetchall()
    conn.close()
    if not orders:
        txt = "📦 У вас пока нет заказов."
    else:
        lines = [f"• <b>#{o['id']}</b> | {o['product_name']} — {o['total_price']} {CURRENCY} ({o['status']})" for o in orders]
        txt = "📦 <b>Ваши последние заказы:</b>\n\n" + "\n".join(lines)
    await clean_and_send(call, txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:profile")]]))


@dp.callback_query(F.data == "menu:promo")
async def cb_promo(call: CallbackQuery, state: FSMContext):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    await state.set_state(UserFlow.enter_promo)
    await clean_and_send(call, t(lang, "promo_ask"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]), section_key="promo")


@dp.message(UserFlow.enter_promo)
async def msg_promo_code(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    lang = u["lang"]
    code = (message.text or "").strip().upper()
    conn = get_conn()
    promo = conn.execute("SELECT * FROM promocodes WHERE code = ?", (code,)).fetchone()
    used = conn.execute("SELECT 1 FROM promo_uses WHERE user_id = ? AND code = ?", (u["user_id"], code)).fetchone()
    if not promo or promo["uses_left"] <= 0:
        conn.close()
        await message.answer("❌ Промокод не найден или закончились активации.")
        return
    if used:
        conn.close()
        await message.answer("❌ Вы уже активировали этот промокод!")
        return

    conn.execute("INSERT INTO promo_uses (user_id, code) VALUES (?, ?)", (u["user_id"], code))
    conn.execute("UPDATE promocodes SET uses_left = uses_left - 1 WHERE code = ?", (code,))
    if promo["promo_type"] == "balance":
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (promo["value"], u["user_id"]))
        res_txt = f"✅ Промокод активирован! На баланс начислено <b>+{promo['value']} {CURRENCY}</b>."
    else:
        await state.update_data(active_discount=promo["value"], active_discount_game=promo["game_id"])
        res_txt = f"✅ Промокод на скидку <b>{promo['value']}%</b> активирован для следующей покупки!"
    conn.commit()
    conn.close()
    await state.set_state(None)
    await message.answer(res_txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]))


@dp.callback_query(F.data == "menu:ref")
async def cb_ref(call: CallbackQuery):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    me = await bot.get_me()
    bonus = get_setting("ref_bonus", "3.0")
    txt = t(lang, "ref_text", bonus=bonus, curr=CURRENCY, bot_user=me.username, uid=u["user_id"])
    await clean_and_send(call, txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]), section_key="referral")


@dp.callback_query(F.data == "menu:rules")
async def cb_rules(call: CallbackQuery):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    await clean_and_send(call, t(lang, "rules_text"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]), section_key="rules")


@dp.callback_query(F.data == "menu:support")
async def cb_support(call: CallbackQuery, state: FSMContext):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    await state.set_state(UserFlow.support_msg)
    await clean_and_send(call, t(lang, "support_ask"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]), sticker_key="support", section_key="support")


@dp.message(UserFlow.support_msg)
async def msg_support_send(message: Message, state: FSMContext):
    u = get_user(message.from_user.id)
    lang = u["lang"]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    txt = message.text or message.caption or "[Фото/Медиа]"
    conn = get_conn()
    cur = conn.execute("INSERT INTO tickets (user_id, message_text, is_open, created_at) VALUES (?, ?, 1, ?)", (u["user_id"], txt, now))
    t_id = cur.lastrowid
    conn.commit()
    conn.close()
    await state.clear()

    await message.answer(t(lang, "support_sent"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]))
    uname = f"@{message.from_user.username}" if message.from_user.username else "нет"
    adm_kb = InlineKeyboardMarkup(inline_keyboard=[[make_btn("💬 Ответить", callback_data=f"adm_reply:{u['user_id']}:{t_id}", style="primary")]])
    try:
        await bot.send_message(
            ADMIN_ID,
            f"🆘 <b>Новое обращение в поддержку #{t_id}</b>\n"
            f"👤 От: {message.from_user.full_name} ({uname} | <code>{u['user_id']}</code>)\n\n"
            f"💬 <b>Сообщение:</b>\n{txt}",
            reply_markup=adm_kb,
        )
        if message.photo:
            await bot.send_photo(ADMIN_ID, photo=message.photo[-1].file_id)
    except Exception:
        pass


@dp.callback_query(F.data == "menu:top")
async def cb_top_buyers(call: CallbackQuery):
    u = get_user(call.from_user.id)
    lang = u["lang"]
    conn = get_conn()
    top = conn.execute("SELECT full_name, spent, orders_count FROM users WHERE spent > 0 ORDER BY spent DESC LIMIT 10").fetchall()
    conn.close()
    if not top:
        lst = "Пока нет покупок. Станьте первым!"
    else:
        lst = "\n".join([f"{i+1}. <b>{r['full_name']}</b> — {round(r['spent'], 2)} {CURRENCY} ({r['orders_count']} зак.)" for i, r in enumerate(top)])
    await clean_and_send(call, t(lang, "top_buyers", list=lst), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn(t(lang, "btn_back"), callback_data="menu:main")]]), section_key="top")
# ================= АДМИН-ПАНЕЛЬ =================

@dp.callback_query(F.data.startswith("ord_act:"))
async def cb_admin_order_action(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        return
    _, action, oid = call.data.split(":")
    oid = int(oid)
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
    if not order:
        conn.close()
        await call.answer("Заказ не найден!", show_alert=True)
        return
    if order["status"] != "pending":
        conn.close()
        await call.answer(f"Этот заказ уже обработан ({order['status']})!", show_alert=True)
        return

    uid = order["user_id"]
    if action == "approve":
        conn.execute("UPDATE orders SET status = 'completed' WHERE id = ?", (oid,))
        if order["order_type"] == "topup":
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (order["total_price"], uid))
            conn.commit()
            conn.close()
            res_info = f"✅ Заказ #{oid} подтверждён! Баланс пополнен на +{order['total_price']} {CURRENCY}."
            try:
                await bot.send_message(uid, f"✅ <b>Ваше пополнение #{oid} подтверждено!</b>\nНа баланс зачислено <b>+{order['total_price']} {CURRENCY}</b>.")
            except Exception:
                pass
        else:
            conn.execute("UPDATE users SET spent = spent + ?, orders_count = orders_count + 1 WHERE user_id = ?", (order["total_price"], uid))
            conn.commit()
            conn.close()
            ok, api_msg = await donatix_create_order(order)
            res_info = f"✅ Заказ #{oid} подтверждён!\n📡 Donatix API: {api_msg}"
            try:
                await bot.send_message(uid, f"🎉 <b>Ваш заказ #{oid} подтверждён и выполнен!</b>\nСпасибо за покупку!")
            except Exception:
                pass
        await call.message.edit_caption(caption=f"{call.message.caption}\n\n<b>{res_info}</b>")

    elif action == "reject":
        conn.execute("UPDATE orders SET status = 'rejected' WHERE id = ?", (oid,))
        conn.commit()
        conn.close()
        await call.message.edit_caption(caption=f"{call.message.caption}\n\n❌ <b>Заказ #{oid} ОТКЛОНЁН администратором.</b>")
        try:
            await bot.send_message(uid, f"❌ <b>Ваш заказ #{oid} был отклонён администратором.</b>")
        except Exception:
            pass

    elif action == "ban":
        conn.execute("UPDATE orders SET status = 'rejected' WHERE id = ?", (oid,))
        conn.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        await call.message.edit_caption(caption=f"{call.message.caption}\n\n🚫 <b>Заказ отклонён, пользователь {uid} ЗАБЛОКИРОВАН.</b>")
        try:
            await bot.send_message(uid, "⛔ <b>Вы были заблокированы администратором.</b>")
        except Exception:
            pass


def build_admin_kb() -> InlineKeyboardMarkup:
    bot_on = get_setting("bot_enabled", "1") == "1"
    conn = get_conn()
    open_tickets = conn.execute("SELECT COUNT(*) FROM tickets WHERE is_open = 1").fetchone()[0]
    conn.close()

    bot_lbl = "🟢 Бот: ВКЛ" if bot_on else "🔴 Бот: ВЫКЛ"
    bot_st = "success" if bot_on else "danger"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("📊 Статистика", callback_data="adm:stats", style="primary"),
                make_btn(bot_lbl, callback_data="adm:toggle_bot", style=bot_st),
            ],
            [
                make_btn(f"💬 Диалоги ({open_tickets})", callback_data="adm:tickets", style="primary"),
                make_btn("🔍 Найти заказ", callback_data="adm:find_order", style="primary"),
            ],
            [
                make_btn("🎮 Товары и цены", callback_data="adm:catalog"),
                make_btn("💳 Реквизиты", callback_data="adm:reqs"),
            ],
            [
                make_btn("🎨 Кнопки и цвета", callback_data="adm:buttons"),
                make_btn("🖼 Фото разделов", callback_data="adm:media"),
            ],
            [
                make_btn("🎟 Промокоды", callback_data="adm:promos"),
                make_btn("📨 Рассылка / ЛС", callback_data="adm:mail"),
            ],
            [
                make_btn("👥 Пользователи / Баланс", callback_data="adm:users"),
                make_btn("🔗 Ссылки и ОП", callback_data="adm:links"),
            ],
            [
                make_btn("⚙️ Режимы и лимиты", callback_data="adm:limits"),
                make_btn("🔑 Ключ Donatix", callback_data="adm:dkey", style="primary"),
            ],
            [make_btn("💾 Скачать базу", callback_data="adm:dl_db")],
            [make_btn("⬅️ В главное меню", callback_data="menu:main")],
        ]
    )


@dp.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    await state.clear()
    await clean_and_send(message, "⚙️ <b>Панель управления</b>\n\nВыберите нужный раздел администрирования:", reply_markup=build_admin_kb())


@dp.callback_query(F.data == "admin:main")
async def cb_admin_main(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        return
    await state.clear()
    await clean_and_send(call, "⚙️ <b>Панель управления</b>\n\nВыберите нужный раздел администрирования:", reply_markup=build_admin_kb())


@dp.callback_query(F.data == "adm:toggle_bot")
async def cb_adm_toggle_bot(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        return
    cur = get_setting("bot_enabled", "1")
    set_setting("bot_enabled", "0" if cur == "1" else "1")
    await call.message.edit_reply_markup(reply_markup=build_admin_kb())
@dp.callback_query(F.data == "adm:stats")
async def cb_adm_stats(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        return
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    conn = get_conn()
    u_all = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    u_tod = conn.execute("SELECT COUNT(*) FROM users WHERE created_at LIKE ?", (f"{today}%",)).fetchone()[0]
    u_yes = conn.execute("SELECT COUNT(*) FROM users WHERE created_at LIKE ?", (f"{yesterday}%",)).fetchone()[0]

    o_tod = conn.execute("SELECT COUNT(*), COALESCE(SUM(total_price), 0) FROM orders WHERE status='completed' AND created_at LIKE ?", (f"{today}%",)).fetchone()
    o_yes = conn.execute("SELECT COUNT(*), COALESCE(SUM(total_price), 0) FROM orders WHERE status='completed' AND created_at LIKE ?", (f"{yesterday}%",)).fetchone()
    o_all = conn.execute("SELECT COUNT(*), COALESCE(SUM(total_price), 0) FROM orders WHERE status='completed'").fetchone()
    conn.close()

    txt = (
        f"📊 <b>Статистика проекта</b>\n\n"
        f"📅 <b>Сегодня ({today}):</b>\n"
        f"👤 Новых пользователей: <b>+{u_tod}</b>\n"
        f"✅ Выполнено заказов: <b>{o_tod[0]}</b>\n"
        f"💰 Выручка за сутки: <b>{round(o_tod[1], 2)} {CURRENCY}</b>\n\n"
        f"📆 <b>Вчера ({yesterday}):</b>\n"
        f"👤 Новых пользователей: <b>+{u_yes}</b>\n"
        f"✅ Выполнено заказов: <b>{o_yes[0]}</b>\n"
        f"💰 Выручка: <b>{round(o_yes[1], 2)} {CURRENCY}</b>\n\n"
        f"📈 <b>За всё время:</b>\n"
        f"👥 Всего пользователей: <b>{u_all}</b>\n"
        f"🛒 Всего заказов: <b>{o_all[0]}</b>\n"
        f"💵 Общая выручка: <b>{round(o_all[1], 2)} {CURRENCY}</b>"
    )
    await clean_and_send(call, txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="admin:main")]]))


@dp.callback_query(F.data == "adm:find_order")
async def cb_adm_find_order(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminFlow.find_order)
    await clean_and_send(call, "🔍 <b>Введите номер заказа</b> (например: <code>#1001</code> или <code>1001</code>):", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="admin:main")]]))


@dp.message(AdminFlow.find_order)
async def msg_adm_find_order(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    raw = (message.text or "").replace("#", "").strip()
    if not raw.isdigit():
        await message.answer("❌ Введите числовой номер заказа:")
        return
    conn = get_conn()
    o = conn.execute("SELECT * FROM orders WHERE id = ?", (int(raw),)).fetchone()
    conn.close()
    await state.clear()
    if not o:
        await message.answer("❌ Заказ не найден.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В админку", callback_data="admin:main")]]))
        return
    txt = (
        f"📦 <b>Заказ #{o['id']}</b>\n"
        f"👤 Пользователь ID: <code>{o['user_id']}</code>\n"
        f"🎮 Игра: {o['game_name']} {o['region_name']}\n"
        f"💎 Товар: {o['product_name']} x{o['quantity']}\n"
        f"🆔 Данные: <code>{o['target_id']}</code>\n"
        f"💰 Сумма: <b>{o['total_price']} {CURRENCY}</b>\n"
        f"📌 Статус: <b>{o['status']}</b>\n"
        f"🕒 Дата: {o['created_at']}"
    )
    await message.answer(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В админку", callback_data="admin:main")]]))
@dp.callback_query(F.data == "adm:catalog")
async def cb_adm_catalog(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        return
    conn = get_conn()
    games = conn.execute("SELECT * FROM games").fetchall()
    conn.close()
    rows = []
    for g in games:
        dot = "🟢" if g["is_active"] else "🔴"
        rows.append([make_btn(f"{dot} {g['name']}", callback_data=f"adm_game:{g['id']}")])
    rows.append([make_btn("➕ Добавить игру", callback_data="adm_add_game", style="success")])
    rows.append([make_btn("📈 Массовая наценка / скидка (%)", callback_data="adm_markup", style="primary")])
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "🎮 <b>Управление играми и товарами</b>\nВыберите игру:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_game:"))
async def cb_adm_game(call: CallbackQuery):
    gid = int(call.data.split(":")[1])
    conn = get_conn()
    g = conn.execute("SELECT * FROM games WHERE id = ?", (gid,)).fetchone()
    regs = conn.execute("SELECT * FROM regions WHERE game_id = ?", (gid,)).fetchall()
    prods = conn.execute("SELECT * FROM products WHERE game_id = ? AND region_id = 0", (gid,)).fetchall()
    conn.close()

    rows = []
    if g["has_regions"] or regs:
        for r in regs:
            dot = "🟢" if r["is_active"] else "🔴"
            rows.append([make_btn(f"{dot} Регион: {r['name']}", callback_data=f"adm_reg:{gid}:{r['id']}", style="primary")])
    else:
        for p in prods:
            dot = "🟢" if p["is_active"] else "🔴"
            rows.append([make_btn(f"{dot} {p['name']} — {p['price']} {CURRENCY}", callback_data=f"adm_prod_del:{p['id']}:{gid}:0")])
        rows.append([make_btn("➕ Добавить товар", callback_data=f"adm_add_prod:{gid}:0", style="success")])

    rows.append([make_btn("🌍 Добавить регион", callback_data=f"adm_add_reg:{gid}", style="success")])
    tog_lbl = "🔴 Выключить игру" if g["is_active"] else "🟢 Включить игру"
    rows.append([make_btn(tog_lbl, callback_data=f"adm_tog_game:{gid}")])
    rows.append([make_btn("⬅️ Назад", callback_data="adm:catalog")])
    await clean_and_send(call, f"🎮 <b>Управление: {g['name']}</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_reg:"))
async def cb_adm_reg(call: CallbackQuery):
    _, gid, rid = call.data.split(":")
    gid, rid = int(gid), int(rid)
    conn = get_conn()
    reg = conn.execute("SELECT * FROM regions WHERE id = ?", (rid,)).fetchone()
    prods = conn.execute("SELECT * FROM products WHERE game_id = ? AND region_id = ?", (gid, rid)).fetchall()
    conn.close()

    rows = []
    for p in prods:
        dot = "🟢" if p["is_active"] else "🔴"
        rows.append([make_btn(f"{dot} {p['name']} — {p['price']} {CURRENCY}", callback_data=f"adm_prod_del:{p['id']}:{gid}:{rid}")])
    rows.append([make_btn("➕ Добавить товар в регион", callback_data=f"adm_add_prod:{gid}:{rid}", style="success")])
    tog_lbl = "🔴 Выключить регион" if reg["is_active"] else "🟢 Включить регион"
    rows.append([make_btn(tog_lbl, callback_data=f"adm_tog_reg:{gid}:{rid}")])
    rows.append([make_btn("⬅️ Назад", callback_data=f"adm_game:{gid}")])
    await clean_and_send(call, f"🌍 <b>Товары региона: {reg['name']}</b>\n<i>(Нажмите на товар, чтобы удалить его)</i>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_tog_game:"))
async def cb_adm_tog_game(call: CallbackQuery):
    gid = int(call.data.split(":")[1])
    conn = get_conn()
    conn.execute("UPDATE games SET is_active = 1 - is_active WHERE id = ?", (gid,))
    conn.commit()
    conn.close()
    call.data = f"adm_game:{gid}"
    await cb_adm_game(call)


@dp.callback_query(F.data.startswith("adm_tog_reg:"))
async def cb_adm_tog_reg(call: CallbackQuery):
    _, gid, rid = call.data.split(":")
    conn = get_conn()
    conn.execute("UPDATE regions SET is_active = 1 - is_active WHERE id = ?", (int(rid),))
    conn.commit()
    conn.close()
    call.data = f"adm_reg:{gid}:{rid}"
    await cb_adm_reg(call)


@dp.callback_query(F.data.startswith("adm_prod_del:"))
async def cb_adm_prod_del(call: CallbackQuery):
    _, pid, gid, rid = call.data.split(":")
    conn = get_conn()
    conn.execute("DELETE FROM products WHERE id = ?", (int(pid),))
    conn.commit()
    conn.close()
    await call.answer("🗑 Товар удалён!")
    if int(rid) > 0:
        call.data = f"adm_reg:{gid}:{rid}"
        await cb_adm_reg(call)
    else:
        call.data = f"adm_game:{gid}"
        await cb_adm_game(call)


@dp.callback_query(F.data == "adm_add_game")
async def cb_adm_add_game(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFlow.add_game)
    await clean_and_send(call, "➕ <b>Добавление игры</b>\nОтправьте: <code>Название | код | digits</code>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:catalog")]]))


@dp.message(AdminFlow.add_game)
async def msg_adm_add_game(message: Message, state: FSMContext):
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 2:
        await message.answer("❌ Используйте: <code>Название | код | digits</code>")
        return
    inp = parts[2] if len(parts) > 2 and parts[2] in ("digits", "username") else "digits"
    conn = get_conn()
    conn.execute("INSERT INTO games (category, name, code, input_type, has_regions, is_active) VALUES ('games', ?, ?, ?, 0, 1)", (parts[0], parts[1], inp))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(f"✅ Игра <b>{parts[0]}</b> добавлена!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В каталог", callback_data="adm:catalog")]]))


@dp.callback_query(F.data.startswith("adm_add_reg:"))
async def cb_adm_add_reg(call: CallbackQuery, state: FSMContext):
    gid = int(call.data.split(":")[1])
    await state.update_data(target_gid=gid)
    await state.set_state(AdminFlow.add_region)
    await clean_and_send(call, "🌍 <b>Добавление региона</b>\nОтправьте: <code>Название | код</code>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data=f"adm_game:{gid}")]]))


@dp.message(AdminFlow.add_region)
async def msg_adm_add_reg(message: Message, state: FSMContext):
    data = await state.get_data()
    gid = data["target_gid"]
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 2:
        await message.answer("❌ Используйте формат: <code>Название | код</code>")
        return
    conn = get_conn()
    conn.execute("UPDATE games SET has_regions = 1 WHERE id = ?", (gid,))
    conn.execute("INSERT INTO regions (game_id, name, code, is_active) VALUES (?, ?, ?, 1)", (gid, parts[0], parts[1]))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(f"✅ Регион <b>{parts[0]}</b> добавлен!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ К игре", callback_data=f"adm_game:{gid}")]]))


@dp.callback_query(F.data.startswith("adm_add_prod:"))
async def cb_adm_add_prod(call: CallbackQuery, state: FSMContext):
    _, gid, rid = call.data.split(":")
    await state.update_data(target_gid=int(gid), target_rid=int(rid))
    await state.set_state(AdminFlow.add_product)
    await clean_and_send(call, "💎 <b>Добавление товара</b>\nОтправьте: <code>Название | SKU_Donatix | Цена</code>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data=f"adm_game:{gid}")]]))


@dp.message(AdminFlow.add_product)
async def msg_adm_add_prod(message: Message, state: FSMContext):
    data = await state.get_data()
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 3:
        await message.answer("❌ Используйте: <code>Название | SKU | Цена</code>")
        return
    try:
        price = float(parts[2].replace(",", "."))
    except Exception:
        await message.answer("❌ Цена должна быть числом!")
        return
    conn = get_conn()
    conn.execute("INSERT INTO products (game_id, region_id, name, donatix_sku, price, is_active) VALUES (?, ?, ?, ?, ?, 1)", (data["target_gid"], data["target_rid"], parts[0], parts[1], price))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(f"✅ Товар <b>{parts[0]}</b> ({price} {CURRENCY}) добавлен!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В каталог", callback_data="adm:catalog")]]))


@dp.callback_query(F.data == "adm_markup")
async def cb_adm_markup(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFlow.mass_markup)
    await clean_and_send(call, "📈 <b>Массовая наценка / скидка (%)</b>\nВведите процент (например <code>10</code> или <code>-5</code>):", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:catalog")]]))


@dp.message(AdminFlow.mass_markup)
async def msg_adm_markup(message: Message, state: FSMContext):
    try:
        pct = float((message.text or "").replace(",", "."))
    except Exception:
        await message.answer("❌ Введите число:")
        return
    conn = get_conn()
    conn.execute("UPDATE products SET price = ROUND(price * (1 + ? / 100.0), 2)", (pct,))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(f"✅ Все цены изменены на <b>{pct}%</b>!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В каталог", callback_data="adm:catalog")]]))
@dp.callback_query(F.data == "adm:reqs")
async def cb_adm_reqs(call: CallbackQuery):
    conn = get_conn()
    reqs = conn.execute("SELECT * FROM requisites").fetchall()
    conn.close()
    rows = [[make_btn(f"🗑 {r['bank_name']}: {r['details'][:18]}...", callback_data=f"adm_del_req:{r['id']}")] for r in reqs]
    rows.append([make_btn("🏦 Шаблон: Душанбе Сити", callback_data="adm_tpl_req:Душанбе Сити (DC)")])
    rows.append([make_btn("🟢 Шаблон: Алиф Моби", callback_data="adm_tpl_req:Алиф (Alif Mobi)")])
    rows.append([make_btn("💳 Шаблон: Корти Милли", callback_data="adm_tpl_req:Корти Милли")])
    rows.append([make_btn("➕ Свой банк / кошелёк", callback_data="adm_tpl_req:custom", style="success")])
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "💳 <b>Управление реквизитами</b>\nВыберите шаблон Таджикистана или удалите старые:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_tpl_req:"))
async def cb_adm_tpl_req(call: CallbackQuery, state: FSMContext):
    tpl = call.data.split(":", 1)[1]
    await state.update_data(req_bank="" if tpl == "custom" else tpl)
    await state.set_state(AdminFlow.add_req)
    msg = "Введите <code>Название банка | Номер и Имя</code>:" if tpl == "custom" else f"Банк: <b>{tpl}</b>\nВведите номер карты / кошелька и имя получателя:"
    await clean_and_send(call, msg, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:reqs")]]))


@dp.message(AdminFlow.add_req)
async def msg_adm_add_req(message: Message, state: FSMContext):
    data = await state.get_data()
    txt = (message.text or "").strip()
    if data["req_bank"]:
        bank, details = data["req_bank"], txt
    else:
        if "|" not in txt:
            await message.answer("❌ Укажите через <code>|</code>: <code>Банк | Номер</code>")
            return
        bank, details = [x.strip() for x in txt.split("|", 1)]
    conn = get_conn()
    conn.execute("INSERT INTO requisites (bank_name, details, is_active) VALUES (?, ?, 1)", (bank, details))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(f"✅ Реквизиты <b>{bank}</b> добавлены!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ К реквизитам", callback_data="adm:reqs")]]))


@dp.callback_query(F.data.startswith("adm_del_req:"))
async def cb_adm_del_req(call: CallbackQuery):
    rid = int(call.data.split(":")[1])
    conn = get_conn()
    conn.execute("DELETE FROM requisites WHERE id = ?", (rid,))
    conn.commit()
    conn.close()
    await cb_adm_reqs(call)


@dp.callback_query(F.data == "adm:buttons")
async def cb_adm_buttons(call: CallbackQuery):
    conn = get_conn()
    btns = conn.execute("SELECT * FROM buttons_cfg").fetchall()
    conn.close()
    color_names = {"": "⬜ Стандарт", "success": "🟩 Зелёный", "danger": "🟥 Красный", "primary": "🟦 Синий"}
    rows = []
    for b in btns:
        dot = "🟢" if b["is_active"] else "🔴"
        c_lbl = color_names.get(b["style"], "⬜ Стандарт")
        rows.append([
            make_btn(f"{dot} {b['label']}", callback_data=f"adm_btog:{b['btn_key']}"),
            make_btn(c_lbl, callback_data=f"adm_bcol:{b['btn_key']}", style=b["style"]),
        ])
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "🎨 <b>Кнопки и цвета</b>\nСлева — Вкл/Выкл кнопки, справа — смена цвета:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_btog:"))
async def cb_adm_btog(call: CallbackQuery):
    bkey = call.data.split(":")[1]
    conn = get_conn()
    conn.execute("UPDATE buttons_cfg SET is_active = 1 - is_active WHERE btn_key = ?", (bkey,))
    conn.commit()
    conn.close()
    await cb_adm_buttons(call)


@dp.callback_query(F.data.startswith("adm_bcol:"))
async def cb_adm_bcol(call: CallbackQuery):
    bkey = call.data.split(":")[1]
    cycle = ["", "success", "danger", "primary"]
    conn = get_conn()
    cur_st = conn.execute("SELECT style FROM buttons_cfg WHERE btn_key = ?", (bkey,)).fetchone()["style"]
    nxt = cycle[(cycle.index(cur_st) + 1) % len(cycle)] if cur_st in cycle else "success"
    conn.execute("UPDATE buttons_cfg SET style = ? WHERE btn_key = ?", (nxt, bkey))
    conn.commit()
    conn.close()
    await cb_adm_buttons(call)
@dp.callback_query(F.data == "adm:media")
async def cb_adm_media(call: CallbackQuery):
    conn = get_conn()
    secs = conn.execute("SELECT * FROM sections_media").fetchall()
    conn.close()
    rows = [[make_btn(f"{'🖼' if s['photo_id'] else '📄'} {s['title']}", callback_data=f"adm_sec:{s['section_key']}")] for s in secs]
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "🖼 <b>Оформление разделов (фото + текст)</b>\nВыберите раздел:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_sec:"))
async def cb_adm_sec(call: CallbackQuery, state: FSMContext):
    skey = call.data.split(":")[1]
    await state.update_data(target_skey=skey)
    await state.set_state(AdminFlow.set_media)
    await clean_and_send(call, "📸 Отправьте <b>фотографию с подписью</b> для этого раздела (или слово <code>очистить</code>):", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:media")]]))


@dp.message(AdminFlow.set_media)
async def msg_adm_set_media(message: Message, state: FSMContext):
    data = await state.get_data()
    skey = data["target_skey"]
    conn = get_conn()
    if message.text and message.text.lower() == "очистить":
        conn.execute("UPDATE sections_media SET photo_id = '', caption = '' WHERE section_key = ?", (skey,))
        res = "🗑 Фото и описание раздела очищены."
    elif message.photo:
        conn.execute("UPDATE sections_media SET photo_id = ?, caption = ? WHERE section_key = ?", (message.photo[-1].file_id, message.caption or "", skey))
        res = "✅ Фото и описание раздела сохранены!"
    else:
        conn.close()
        await message.answer("❌ Отправьте именно фото (можно с подписью) или слово <code>очистить</code>.")
        return
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(res, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ К разделам", callback_data="adm:media")]]))


@dp.callback_query(F.data == "adm:promos")
async def cb_adm_promos(call: CallbackQuery):
    conn = get_conn()
    promos = conn.execute("SELECT * FROM promocodes").fetchall()
    conn.close()
    rows = [[make_btn(f"🗑 {p['code']} ({p['promo_type']}: {p['value']}, ост: {p['uses_left']})", callback_data=f"adm_del_promo:{p['code']}")] for p in promos]
    rows.append([make_btn("➕ Создать промокод", callback_data="adm_add_promo", style="success")])
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "🎟 <b>Управление промокодами</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "adm_add_promo")
async def cb_adm_add_promo(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFlow.add_promo)
    txt = (
        "🎟 <b>Создание промокода</b>\n"
        "Отправьте в формате:\n"
        "<code>КОД | balance или discount | сумма_или_процент | кол-во_активаций</code>\n\n"
        "Пример: <code>BONUS10 | balance | 10 | 50</code>"
    )
    await clean_and_send(call, txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:promos")]]))


@dp.message(AdminFlow.add_promo)
async def msg_adm_add_promo(message: Message, state: FSMContext):
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 4 or parts[1] not in ("balance", "discount"):
        await message.answer("❌ Неверный формат! Пример: <code>BONUS10 | balance | 10 | 50</code>")
        return
    try:
        val = float(parts[2])
        uses = int(parts[3])
    except Exception:
        await message.answer("❌ Значение и активации должны быть числами!")
        return
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO promocodes (code, promo_type, value, game_id, uses_left) VALUES (?, ?, ?, 0, ?)", (parts[0].upper(), parts[1], val, uses))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer(f"✅ Промокод <b>{parts[0].upper()}</b> создан!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ К промокодам", callback_data="adm:promos")]]))


@dp.callback_query(F.data.startswith("adm_del_promo:"))
async def cb_adm_del_promo(call: CallbackQuery):
    code = call.data.split(":")[1]
    conn = get_conn()
    conn.execute("DELETE FROM promocodes WHERE code = ?", (code,))
    conn.commit()
    conn.close()
    await cb_adm_promos(call)
@dp.callback_query(F.data == "adm:mail")
async def cb_adm_mail(call: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("📢 Рассылка всем пользователям", callback_data="adm_mail:all", style="success")],
            [make_btn("✉️ Написать в ЛС (по ID или @username)", callback_data="adm_mail:one", style="primary")],
            [make_btn("⬅️ Назад", callback_data="admin:main")],
        ]
    )
    await clean_and_send(call, "📨 <b>Рассылка и личные сообщения</b>", reply_markup=kb)


@dp.callback_query(F.data == "adm_mail:all")
async def cb_adm_mail_all(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFlow.broadcast)
    await clean_and_send(call, "📢 Отправьте текст или фото с текстом для рассылки всем пользователям:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:mail")]]))


@dp.message(AdminFlow.broadcast)
async def msg_adm_broadcast(message: Message, state: FSMContext):
    await state.clear()
    conn = get_conn()
    users = conn.execute("SELECT user_id FROM users WHERE is_banned = 0").fetchall()
    conn.close()
    sent = 0
    for u in users:
        try:
            await message.copy_to(u["user_id"])
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass
    await message.answer(f"✅ Рассылка завершена! Доставлено: <b>{sent}</b> пользователям.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В админку", callback_data="admin:main")]]))


@dp.callback_query(F.data == "adm_mail:one")
async def cb_adm_mail_one(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFlow.direct_msg)
    await clean_and_send(call, "✉️ Отправьте: <code>ID_или_@username | Текст сообщения</code>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:mail")]]))


@dp.message(AdminFlow.direct_msg)
async def msg_adm_direct_msg(message: Message, state: FSMContext):
    if "|" not in (message.text or ""):
        await message.answer("❌ Используйте разделитель <code>|</code>: <code>123456789 | Привет!</code>")
        return
    target, text = [x.strip() for x in message.text.split("|", 1)]
    conn = get_conn()
    if target.isdigit():
        u = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (int(target),)).fetchone()
    else:
        u = conn.execute("SELECT user_id FROM users WHERE LOWER(username) = ?", (target.lstrip("@").lower(),)).fetchone()
    conn.close()
    await state.clear()
    if not u:
        await message.answer("❌ Пользователь не найден в базе.")
        return
    try:
        await bot.send_message(u["user_id"], f"📩 <b>Сообщение от администратора:</b>\n\n{text}")
        await message.answer("✅ Сообщение отправлено!")
    except Exception as e:
        await message.answer(f"❌ Не удалось отправить: {e}")


@dp.callback_query(F.data == "adm:users")
async def cb_adm_users(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminFlow.user_manage)
    await clean_and_send(call, "👥 <b>Управление пользователями</b>\nВведите <b>TG ID</b> или <b>@username</b> пользователя:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="admin:main")]]))


@dp.message(AdminFlow.user_manage)
async def msg_adm_user_search(message: Message, state: FSMContext):
    q = (message.text or "").strip()
    conn = get_conn()
    if q.isdigit():
        u = conn.execute("SELECT * FROM users WHERE user_id = ?", (int(q),)).fetchone()
    else:
        u = conn.execute("SELECT * FROM users WHERE LOWER(username) = ?", (q.lstrip("@").lower(),)).fetchone()
    conn.close()
    await state.clear()
    if not u:
        await message.answer("❌ Пользователь не найден.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="admin:main")]]))
        return
    status = "🚫 Заблокирован" if u["is_banned"] else "✅ Активен"
    txt = (
        f"👤 <b>Пользователь:</b> {u['full_name']} (@{u['username']})\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"💰 Баланс: <b>{u['balance']} {CURRENCY}</b>\n"
        f"🛒 Заказов: {u['orders_count']} (на {u['spent']} {CURRENCY})\n"
        f"📌 Статус: <b>{status}</b>"
    )
    ban_btn = make_btn("✅ Разблокировать", callback_data=f"adm_uban:{u['user_id']}:0", style="success") if u["is_banned"] else make_btn("🚫 Заблокировать", callback_data=f"adm_uban:{u['user_id']}:1", style="danger")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("➕ +10 TJS", callback_data=f"adm_ubal:{u['user_id']}:10", style="success"),
                make_btn("➕ +50 TJS", callback_data=f"adm_ubal:{u['user_id']}:50", style="success"),
                make_btn("➖ -10 TJS", callback_data=f"adm_ubal:{u['user_id']}:-10", style="danger"),
            ],
            [ban_btn],
            [make_btn("⬅️ В админку", callback_data="admin:main")],
        ]
    )
    await message.answer(txt, reply_markup=kb)


@dp.callback_query(F.data.startswith("adm_ubal:"))
async def cb_adm_ubal(call: CallbackQuery):
    _, uid, delta = call.data.split(":")
    conn = get_conn()
    conn.execute("UPDATE users SET balance = MAX(0, balance + ?) WHERE user_id = ?", (float(delta), int(uid)))
    conn.commit()
    conn.close()
    await call.answer(f"Баланс изменён на {delta} {CURRENCY}!", show_alert=True)


@dp.callback_query(F.data.startswith("adm_uban:"))
async def cb_adm_uban(call: CallbackQuery):
    _, uid, flag = call.data.split(":")
    conn = get_conn()
    conn.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (int(flag), int(uid)))
    conn.commit()
    conn.close()
    await call.answer("Статус блокировки обновлён!", show_alert=True)


@dp.callback_query(F.data == "adm:links")
async def cb_adm_links(call: CallbackQuery):
    conn = get_conn()
    links = conn.execute("SELECT * FROM links_op").fetchall()
    conn.close()
    rows = [[make_btn(f"🗑 [{l['link_type'].upper()}] {l['title']}", callback_data=f"adm_del_link:{l['id']}")] for l in links]
    rows.append([make_btn("➕ Добавить канал ОП", callback_data="adm_add_link:op", style="success")])
    rows.append([make_btn("➕ Добавить кнопку-ссылку (Отзывы и т.д.)", callback_data="adm_add_link:link", style="primary")])
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "🔗 <b>Ссылки и обязательная подписка (ОП)</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_add_link:"))
async def cb_adm_add_link(call: CallbackQuery, state: FSMContext):
    ltype = call.data.split(":")[1]
    await state.update_data(ltype=ltype)
    await state.set_state(AdminFlow.add_link)
    hint = "<code>Название | https://t.me | @channel_или_ID</code>" if ltype == "op" else "<code>Название кнопки | https://t.me</code>"
    await clean_and_send(call, f"🔗 Отправьте данные в формате:\n{hint}", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:links")]]))


@dp.message(AdminFlow.add_link)
async def msg_adm_add_link(message: Message, state: FSMContext):
    data = await state.get_data()
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 2:
        await message.answer("❌ Неверный формат!")
        return
    cid = parts[2] if len(parts) > 2 else ""
    conn = get_conn()
    conn.execute("INSERT INTO links_op (link_type, title, url, chat_id) VALUES (?, ?, ?, ?)", (data["ltype"], parts[0], parts[1], cid))
    conn.commit()
    conn.close()
    await state.clear()
    await message.answer("✅ Ссылка добавлена!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ К ссылкам", callback_data="adm:links")]]))


@dp.callback_query(F.data.startswith("adm_del_link:"))
async def cb_adm_del_link(call: CallbackQuery):
    lid = int(call.data.split(":")[1])
    conn = get_conn()
    conn.execute("DELETE FROM links_op WHERE id = ?", (lid,))
    conn.commit()
    conn.close()
    await cb_adm_links(call)
@dp.callback_query(F.data == "adm:limits")
async def cb_adm_limits(call: CallbackQuery):
    b_on = get_setting("balance_pay_enabled", "1") == "1"
    c_on = get_setting("card_pay_enabled", "1") == "1"
    n_on = get_setting("night_mode", "0") == "1"
    st = get_setting("sleep_time", "01:00-08:00")
    rb = get_setting("ref_bonus", "3.0")
    mt = get_setting("min_topup", "50.0")
    dt = get_setting("donatix_threshold", "50.0")

    txt = (
        f"⚙️ <b>Режимы и лимиты</b>\n\n"
        f"💰 Баланс: <b>{'ВКЛ' if b_on else 'ВЫКЛ'}</b> | 💳 Карты: <b>{'ВКЛ' if c_on else 'ВЫКЛ'}</b>\n"
        f"🌙 Ночь: <b>{'ВКЛ' if n_on else 'ВЫКЛ'}</b> ({st})\n"
        f"🤝 Реф. бонус: <b>{rb} {CURRENCY}</b> | Мин. пополнение: <b>{mt} {CURRENCY}</b>\n"
        f"🔔 Порог баланса Donatix: <b>{dt} {CURRENCY}</b>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("💰 Баланс Вкл/Выкл", callback_data="adm_lim_tog:balance_pay_enabled"),
                make_btn("💳 Карты Вкл/Выкл", callback_data="adm_lim_tog:card_pay_enabled"),
            ],
            [
                make_btn("🌙 Ночь Вкл/Выкл", callback_data="adm_lim_tog:night_mode"),
                make_btn("⏰ Время сна", callback_data="adm_lim_set:sleep_time"),
            ],
            [
                make_btn("🤝 Бонус друга", callback_data="adm_lim_set:ref_bonus"),
                make_btn("💵 Мин. пополнение", callback_data="adm_lim_set:min_topup"),
            ],
            [make_btn("🔔 Порог баланса Donatix", callback_data="adm_lim_set:donatix_threshold")],
            [make_btn("⬅️ Назад", callback_data="admin:main")],
        ]
    )
    await clean_and_send(call, txt, reply_markup=kb)


@dp.callback_query(F.data.startswith("adm_lim_tog:"))
async def cb_adm_lim_tog(call: CallbackQuery):
    key = call.data.split(":")[1]
    cur = get_setting(key, "1")
    set_setting(key, "0" if cur == "1" else "1")
    await cb_adm_limits(call)


@dp.callback_query(F.data.startswith("adm_lim_set:"))
async def cb_adm_lim_set(call: CallbackQuery, state: FSMContext):
    key = call.data.split(":")[1]
    await state.update_data(lim_key=key)
    await state.set_state(AdminFlow.set_limit)
    await clean_and_send(call, f"✏️ Введите новое значение для параметра <b>{key}</b>:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="adm:limits")]]))


@dp.message(AdminFlow.set_limit)
async def msg_adm_lim_set(message: Message, state: FSMContext):
    data = await state.get_data()
    set_setting(data["lim_key"], (message.text or "").strip())
    await state.clear()
    await message.answer("✅ Параметр обновлён!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В режимы", callback_data="adm:limits")]]))


@dp.callback_query(F.data == "adm:dkey")
async def cb_adm_dkey(call: CallbackQuery, state: FSMContext):
    cur_k = get_setting("donatix_key")
    await state.set_state(AdminFlow.set_donatix_key)
    await clean_and_send(call, f"🔑 <b>Текущий ключ Donatix:</b>\n<code>{cur_k}</code>\n\nОтправьте новый API-ключ:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Назад", callback_data="admin:main")]]))


@dp.message(AdminFlow.set_donatix_key)
async def msg_adm_dkey(message: Message, state: FSMContext):
    set_setting("donatix_key", (message.text or "").strip())
    await state.clear()
    await message.answer("✅ API-ключ Donatix обновлён!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В админку", callback_data="admin:main")]]))


@dp.callback_query(F.data == "adm:dl_db")
async def cb_adm_dl_db(call: CallbackQuery):
    await call.answer("Отправляю файл базы данных...")
    await bot.send_document(ADMIN_ID, FSInputFile(DB_PATH), caption="💾 Резервная копия базы данных <b>shop.db</b>")


@dp.callback_query(F.data == "adm:tickets")
async def cb_adm_tickets(call: CallbackQuery):
    conn = get_conn()
    tickets = conn.execute("SELECT * FROM tickets WHERE is_open = 1 ORDER BY id DESC LIMIT 15").fetchall()
    conn.close()
    if not tickets:
        await call.answer("Нет открытых обращений!", show_alert=True)
        return
    rows = [[make_btn(f"💬 #{t['id']} от ID {t['user_id']}: {t['message_text'][:20]}...", callback_data=f"adm_reply:{t['user_id']}:{t['id']}")] for t in tickets]
    rows.append([make_btn("⬅️ Назад", callback_data="admin:main")])
    await clean_and_send(call, "💬 <b>Открытые диалоги поддержки</b>\nНажмите на обращение, чтобы ответить:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("adm_reply:"))
async def cb_adm_reply(call: CallbackQuery, state: FSMContext):
    _, uid, tid = call.data.split(":")
    await state.update_data(reply_uid=int(uid), reply_tid=int(tid))
    await state.set_state(AdminFlow.reply_ticket)
    await clean_and_send(call, f"✍️ <b>Введите ответ для пользователя</b> <code>{uid}</code> (обращение #{tid}):", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ Отмена", callback_data="admin:main")]]))


@dp.message(AdminFlow.reply_ticket)
async def msg_adm_reply_send(message: Message, state: FSMContext):
    data = await state.get_data()
    uid, tid = data["reply_uid"], data["reply_tid"]
    conn = get_conn()
    conn.execute("UPDATE tickets SET is_open = 0 WHERE id = ?", (tid,))
    conn.commit()
    conn.close()
    await state.clear()
    try:
        await bot.send_message(uid, f"🆘 <b>Ответ от поддержки:</b>\n\n{message.text}")
        await message.answer(f"✅ Ответ отправлен пользователю <code>{uid}</code>!", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[make_btn("⬅️ В админку", callback_data="admin:main")]]))
    except Exception as e:
        await message.answer(f"❌ Не удалось отправить ответ: {e}")


async def daily_report_scheduler():
    last_sent_date = ""
    while True:
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")
        if now.hour == 12 and now.minute == 0 and last_sent_date != today_str:
            last_sent_date = today_str
            conn = get_conn()
            u_tod = conn.execute("SELECT COUNT(*) FROM users WHERE created_at LIKE ?", (f"{today_str}%",)).fetchone()[0]
            o_tod = conn.execute("SELECT COUNT(*), COALESCE(SUM(total_price), 0) FROM orders WHERE status='completed' AND created_at LIKE ?", (f"{today_str}%",)).fetchone()
            conn.close()
            report = (
                f"📊 <b>Итоги дня ({today_str})</b>\n"
                f"👤 Новых пользователей: <b>+{u_tod}</b>\n"
                f"✅ Выполнено заказов: <b>{o_tod[0]}</b>\n"
                f"💰 Выручка за сутки: <b>{round(o_tod[1], 2)} {CURRENCY}</b>"
            )
            try:
                await bot.send_message(ADMIN_ID, report)
                await bot.send_document(ADMIN_ID, FSInputFile(DB_PATH), caption="💾 <b>Авто-бэкап базы данных</b>")
            except Exception:
                pass
        await asyncio.sleep(30)


async def main():
    init_db()
    asyncio.create_task(daily_report_scheduler())
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

