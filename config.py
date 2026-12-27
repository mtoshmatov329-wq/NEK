BOT_TOKEN = "9095479970:AAGigq2G52DuLTNVF9ZXxbxHFtfUAJ0EK2Q"
ADMIN_ID = 6553876557

DONATIX_API_KEY = "dx_live__AWnqa7aM7OeuLzvyyQBYgfQbUyp6irHJSXc-76A87c"
DONATIX_BASE_URL = "https://donatix.tj"

CURRENCY = "TJS"

STICKERS = {
    "welcome": "CAACAgIAAxkBAAEL5xZm...",
    "games": "CAACAgIAAxkBAAEL5xhm...",
    "telegram": "CAACAgIAAxkBAAEL5xpm...",
    "profile": "CAACAgIAAxkBAAEL5xxm...",
    "support": "CAACAgIAAxkBAAEL5x5m...",
    "success": "CAACAgIAAxkBAAEL5yBm...",
}

TEXTS = {
    "ru": {
        "choose_lang": "🌐 Выберите язык интерфейса / Забонро интихоб кунед / Choose language:",
        "main_menu": "🏠 <b>Главное меню</b>\n\nДобро пожаловать! Выберите нужный раздел ниже:",
        "btn_games": "🎮 ИГРЫ",
        "btn_telegram": "✈️ ТЕЛЕГРАМ",
        "btn_profile": "👤 ПРОФИЛ",
        "btn_promo": "🎟 ПРОМОКОД",
        "btn_ref": "👥 РЕФЕРАЛ",
        "btn_rules": "📜 ПРИВИЛА",
        "btn_support": "🆘 ПОДДЕРЖКА",
        "btn_top": "🏆 ТОП ПОКУПАТЕЛ",
        "btn_back": "⬅️ Назад",
        "games_title": "🎮 <b>Раздел ИГРЫ</b>\n\nВыберите игру для пополнения:",
        "tg_title": "✈️ <b>Раздел ТЕЛЕГРАМ</b>\n\nВыберите услугу:",
        "choose_region": "🌍 Выберите регион вашего игрового аккаунта:",
        "choose_item": "💎 Выберите пакет пополнения:",
        "enter_id_digits": "🔢 <b>Введите ваш игровой ID</b> (только цифры):",
        "enter_tg_user": "👤 <b>Введите ваш @username в Telegram</b> (например, @durov):",
        "err_digits_only": "❌ <b>Ошибка!</b> Игровой ID должен состоять <b>только из цифр</b>. Попробуйте ещё раз:",
        "err_id_not_found": "❌ <b>Игрок с таким ID не найден!</b> Проверьте правильность цифр и введите заново:",
        "checking_id": "⏳ Проверяем игровой ID в системе...",
        "order_preview": (
            "✨ <b>КАРТОЧКА ОФОРМЛЕНИЯ ЗАКАЗА</b> ✨\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👤 <b>Ник в игре:</b> <code>{nickname}</code>\n"
            "🎮 <b>Игра:</b> {game} {region}\n"
            "📦 <b>Товар:</b> {item}\n"
            "🆔 <b>ID / Аккаунт:</b> <code>{target}</code>\n"
            "🔢 <b>Количество:</b> {qty} шт.\n"
            "💰 <b>Итого к оплате:</b> <b>{total} {curr}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <i>Внимательно проверьте данные и выбранный регион! При ошибке возврат невозможен.</i>"
        ),
        "btn_confirm_data": "✅ Да, всё верно",
        "btn_change_id": "✏️ Изменить ID",
        "choose_pay": "💳 <b>Выберите способ оплаты</b>\n\nСумма к оплате: <b>{total} {curr}</b>",
        "pay_balance": "💰 С баланса ({bal} {curr})",
        "pay_card": "🏦 Перевод по реквизитам",
        "requisites_msg": (
            "🏦 <b>Оплата по реквизитам</b>\n\n"
            "Сумма: <b>{total} {curr}</b>\n"
            "Реквизиты для перевода:\n{reqs}\n\n"
            "📸 <b>После оплаты отправьте скриншот (фото) чека в этот чат!</b>"
        ),
        "fraud_same_user": "🚫 <b>Ошибка!</b> Вы уже отправляли этот чек ранее. Отправьте актуальный чек новой оплаты!",
        "fraud_other_user": "⚠️ <b>ВНИМАНИЕ! Попытка обмана!</b>\nЭтот чек уже был использован другим пользователем! Попытка {attempts}/3. После 3 попыток ваш аккаунт будет заблокирован навсегда.",
        "fraud_banned": "⛔ <b>Вы заблокированы навсегда за многократную отправку чужих чеков!</b>",
        "receipt_sent": "✅ <b>Чек принят на проверку!</b>\nНомер вашего заказа: <b>#{order_id}</b>\nОжидайте подтверждения, донат придёт автоматически.",
        "profile_text": (
            "👤 <b>Ваш ПРОФИЛ</b>\n\n"
            "🆔 ID: <code>{uid}</code>\n"
            "💰 Баланс: <b>{bal} {curr}</b>\n"
            "🛒 Куплено заказов: <b>{orders}</b>\n"
            "👥 Приглашено друзей: <b>{refs}</b>"
        ),
        "btn_topup": "➕ Пополнить баланс",
        "btn_my_orders": "📦 Мои заказы",
        "promo_ask": "🎟 <b>Введите промокод:</b>",
        "ref_text": (
            "👥 <b>Реферальная система</b>\n\n"
            "Приглашайте друзей и получайте <b>{bonus} {curr}</b> на баланс за каждого приглашённого!\n\n"
            "🔗 Ваша ссылка:\n<code>https://t.me{bot_user}?start={uid}</code>"
        ),
        "rules_text": "📜 <b>ПРАВИЛА СЕРВИСА</b>\n\n1. Проверяйте игровой ID и регион перед оплатой.\n2. Запрещена отправка поддельных и повторных чеков (автобан).\n3. Пополнение выполняется автоматически после проверки платежа.",
        "support_ask": "🆘 <b>Поддержка</b>\n\nНапишите ваш вопрос или отправьте фото — оператор ответит вам прямо здесь:",
        "support_sent": "✅ Ваше обращение отправлено в поддержку! Ожидайте ответа.",
        "top_buyers": "🏆 <b>ТОП ПОКУПАТЕЛ</b>\n\n{list}",
        "bot_off": "🛠 <b>Технические работы!</b> Бот временно отключен администратором.",
        "night_mode": "🌙 <b>Ночной режим!</b> Приём заказов по картам временно приостановлен ({sleep_time}). Вы можете оплатить с баланса или зайти позже.",
        "banned_msg": "⛔ <b>Ваш аккаунт заблокирован администратором.</b>",
        "sub_required": "📢 <b>Для использования бота подпишитесь на наши каналы:</b>",
        "btn_check_sub": "✅ Я подписался",
    },
    "tj": {
        "choose_lang": "🌐 Забонро интихоб кунед / Выберите язык / Choose language:",
        "main_menu": "🏠 <b>Менюи асосӣ</b>\n\nХуш омадед! Бахши лозимиро интихоб кунед:",
        "btn_games": "🎮 ИГРЫ",
        "btn_telegram": "✈️ ТЕЛЕГРАМ",
        "btn_profile": "👤 ПРОФИЛ",
        "btn_promo": "🎟 ПРОМОКОД",
        "btn_ref": "👥 РЕФЕРАЛ",
        "btn_rules": "📜 ПРИВИЛА",
        "btn_support": "🆘 ПОДДЕРЖКА",
        "btn_top": "🏆 ТОП ПОКУПАТЕЛ",
        "btn_back": "⬅️ Ба қафо",
        "games_title": "🎮 <b>Бахши БОЗИҲО</b>\n\nБозиро барои пур кардан интихоб кунед:",
        "tg_title": "✈️ <b>Бахши ТЕЛЕГРАМ</b>\n\nХизматрасониро интихоб кунед:",
        "choose_region": "🌍 Минтақаи (регион) аккаунти худро интихоб кунед:",
        "choose_item": "💎 Бастаи лозимиро интихоб кунед:",
        "enter_id_digits": "🔢 <b>ID-и бозии худро ворид кунед</b> (танҳо рақамҳо):",
        "enter_tg_user": "👤 <b>@username-и худро дар Telegram ворид кунед</b>:",
        "err_digits_only": "❌ <b>Хатогӣ!</b> ID бояд <b>танҳо аз рақамҳо</b> иборат бошад. Аз нав кӯшиш кунед:",
        "err_id_not_found": "❌ <b>Бозингар бо чунин ID ёфт нашуд!</b> Рақамҳоро санҷида, аз нав ворид кунед:",
        "checking_id": "⏳ ID-и бозӣ санҷида шуда истодааст...",
        "order_preview": (
            "✨ <b>МАЪЛУМОТИ ФАРМОИШ</b> ✨\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👤 <b>Ном дар бозӣ:</b> <code>{nickname}</code>\n"
            "🎮 <b>Бозӣ:</b> {game} {region}\n"
            "📦 <b>Мол:</b> {item}\n"
            "🆔 <b>ID / Аккаунт:</b> <code>{target}</code>\n"
            "🔢 <b>Миқдор:</b> {qty} дона\n"
            "💰 <b>Ҳамагӣ барои пардохт:</b> <b>{total} {curr}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <i>ID ва минтақаро бодиққат санҷед! Дар ҳолати хатогӣ маблағ баргардонида намешавад.</i>"
        ),
        "btn_confirm_data": "✅ Бале, ҳамааш дуруст аст",
        "btn_change_id": "✏️ Иваз кардани ID",
        "choose_pay": "💳 <b>Тарзи пардохтро интихоб кунед</b>\n\nМаблағ: <b>{total} {curr}</b>",
        "pay_balance": "💰 Аз баланс ({bal} {curr})",
        "pay_card": "🏦 Гузаронидан ба корт / ҳамён",
        "requisites_msg": (
            "🏦 <b>Пардохт тавассути реквизитҳо</b>\n\n"
            "Маблағ: <b>{total} {curr}</b>\n"
            "Реквизитҳо:\n{reqs}\n\n"
            "📸 <b>Пас аз пардохт акси (скриншоти) чекро ба ҳамин чат фиристед!</b>"
        ),
        "fraud_same_user": "🚫 <b>Хатогӣ!</b> Шумо ин чекро аллакай фиристода будед. Чеки навро фиристед!",
        "fraud_other_user": "⚠️ <b>ДИҚҚАТ! Кӯшиши фиреб!</b>\nИн чек аллакай аз ҷониби дигар кас истифода шудааст! Кӯшиши {attempts}/3. Пас аз 3 кӯшиш аккаунти шумо баста мешавад.",
        "fraud_banned": "⛔ <b>Шумо барои фиристодани чекҳои бегона ҳамешагӣ баста (бан) шудед!</b>",
        "receipt_sent": "✅ <b>Чек барои санҷиш қабул шуд!</b>\nРақами фармоиш: <b>#{order_id}</b>\nТасдиқро интизор шавед, донат ба таври худкор мегузарад.",
        "profile_text": (
            "👤 <b>ПРОФИЛИ шумо</b>\n\n"
            "🆔 ID: <code>{uid}</code>\n"
            "💰 Баланс: <b>{bal} {curr}</b>\n"
            "🛒 Фармоишҳо: <b>{orders}</b>\n"
            "👥 Дӯстони даъватшуда: <b>{refs}</b>"
        ),
        "btn_topup": "➕ Пур кардани баланс",
        "btn_my_orders": "📦 Фармоишҳои ман",
        "promo_ask": "🎟 <b>Промокодро ворид кунед:</b>",
        "ref_text": (
            "👥 <b>Системаи рефералӣ</b>\n\n"
            "Дӯстонро даъват кунед ва барои ҳар як дӯст <b>{bonus} {curr}</b> гиред!\n\n"
            "🔗 Пайванди шумо:\n<code>https://t.me{bot_user}?start={uid}</code>"
        ),
        "rules_text": "📜 <b>ҚОИДАҲОИ ХИЗМАТРАСОНӢ</b>\n\n1. Пеш аз пардохт ID ва минтақаро санҷед.\n2. Фиристодани чекҳои қалбакӣ ва такрорӣ манъ аст (автобан).\n3. Донат пас аз тасдиқи пардохт ба таври худкор мегузарад.",
        "support_ask": "🆘 <b>Дастгирӣ (Поддержка)</b>\n\nСаволи худро нависед ё акс фиристед — оператор ба шумо ҷавоб медиҳад:",
        "support_sent": "✅ Муроҷиати шумо фиристода шуд! Ҷавобро интизор шавед.",
        "top_buyers": "🏆 <b>ТОП ХАРИДОРОН</b>\n\n{list}",
        "bot_off": "🛠 <b>Корҳои техникӣ!</b> Бот муваққатан хомӯш карда шудааст.",
        "night_mode": "🌙 <b>Реҷаи шабона!</b> Қабули фармоишҳо тавассути корт муваққатан боздошта шудааст ({sleep_time}).",
        "banned_msg": "⛔ <b>Аккаунти шумо аз ҷониби администратор баста шудааст.</b>",
        "sub_required": "📢 <b>Барои истифодаи бот ба каналҳои мо обуна шавед:</b>",
        "btn_check_sub": "✅ Ман обуна шудам",
    },
    "en": {
        "choose_lang": "🌐 Choose your language / Выберите язык / Забонро интихоб кунед:",
        "main_menu": "🏠 <b>Main Menu</b>\n\nWelcome! Choose a section below:",
        "btn_games": "🎮 ИГРЫ",
        "btn_telegram": "✈️ ТЕЛЕГРАМ",
        "btn_profile": "👤 ПРОФИЛ",
        "btn_promo": "🎟 ПРОМОКОД",
        "btn_ref": "👥 РЕФЕРАЛ",
        "btn_rules": "📜 ПРИВИЛА",
        "btn_support": "🆘 ПОДДЕРЖКА",
        "btn_top": "🏆 ТОП ПОКУПАТЕЛ",
        "btn_back": "⬅️ Back",
        "games_title": "🎮 <b>GAMES Section</b>\n\nSelect a game to top up:",
        "tg_title": "✈️ <b>TELEGRAM Section</b>\n\nSelect a service:",
        "choose_region": "🌍 Select your game account region:",
        "choose_item": "💎 Choose a top-up package:",
        "enter_id_digits": "🔢 <b>Enter your Player ID</b> (digits only):",
        "enter_tg_user": "👤 <b>Enter your Telegram @username</b> (e.g. @durov):",
        "err_digits_only": "❌ <b>Error!</b> Player ID must contain <b>digits only</b>. Try again:",
        "err_id_not_found": "❌ <b>Player ID not found!</b> Please check and try again:",
        "checking_id": "⏳ Verifying player ID...",
        "order_preview": (
            "✨ <b>ORDER SUMMARY</b> ✨\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👤 <b>In-game Nickname:</b> <code>{nickname}</code>\n"
            "🎮 <b>Game:</b> {game} {region}\n"
            "📦 <b>Item:</b> {item}\n"
            "🆔 <b>ID / Account:</b> <code>{target}</code>\n"
            "🔢 <b>Quantity:</b> {qty} pcs.\n"
            "💰 <b>Total to pay:</b> <b>{total} {curr}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <i>Verify your ID and region carefully! No refunds for wrong details.</i>"
        ),
        "btn_confirm_data": "✅ Yes, all correct",
        "btn_change_id": "✏️ Change ID",
        "choose_pay": "💳 <b>Select Payment Method</b>\n\nAmount: <b>{total} {curr}</b>",
        "pay_balance": "💰 From Balance ({bal} {curr})",
        "pay_card": "🏦 Bank / Wallet Transfer",
        "requisites_msg": (
            "🏦 <b>Payment Details</b>\n\n"
            "Amount: <b>{total} {curr}</b>\n"
            "Transfer to:\n{reqs}\n\n"
            "📸 <b>After payment, send a screenshot of the receipt to this chat!</b>"
        ),
        "fraud_same_user": "🚫 <b>Error!</b> You have already submitted this receipt. Send a new payment receipt!",
        "fraud_other_user": "⚠️ <b>WARNING! Fraud attempt detected!</b>\nThis receipt was already used by another user! Attempt {attempts}/3. After 3 attempts, you will be banned permanently.",
        "fraud_banned": "⛔ <b>You have been permanently banned for submitting duplicate receipts!</b>",
        "receipt_sent": "✅ <b>Receipt submitted!</b>\nOrder ID: <b>#{order_id}</b>\nPlease wait for confirmation, top-up is automatic.",
        "profile_text": (
            "👤 <b>Your PROFILE</b>\n\n"
            "🆔 ID: <code>{uid}</code>\n"
            "💰 Balance: <b>{bal} {curr}</b>\n"
            "🛒 Completed orders: <b>{orders}</b>\n"
            "👥 Invited friends: <b>{refs}</b>"
        ),
        "btn_topup": "➕ Top Up Balance",
        "btn_my_orders": "📦 My Orders",
        "promo_ask": "🎟 <b>Enter your promo code:</b>",
        "ref_text": (
            "👥 <b>Referral System</b>\n\n"
            "Invite friends and earn <b>{bonus} {curr}</b> for each referral!\n\n"
            "🔗 Your link:\n<code>https://t.me{bot_user}?start={uid}</code>"
        ),
        "rules_text": "📜 <b>TERMS & RULES</b>\n\n1. Check your Player ID and region before payment.\n2. Fake or duplicate receipts result in an automatic permanent ban.\n3. Delivery is automatic right after payment approval.",
        "support_ask": "🆘 <b>Support</b>\n\nSend your message or photo — our operator will reply here:",
        "support_sent": "✅ Your message has been sent to support! Please wait for a reply.",
        "top_buyers": "🏆 <b>TOP BUYERS</b>\n\n{list}",
        "bot_off": "🛠 <b>Maintenance!</b> The bot is temporarily disabled by admin.",
        "night_mode": "🌙 <b>Night Mode!</b> Card payments are temporarily paused ({sleep_time}).",
        "banned_msg": "⛔ <b>Your account has been banned by the administrator.</b>",
        "sub_required": "📢 <b>Please subscribe to our channels to use the bot:</b>",
        "btn_check_sub": "✅ I Subscribed",
    }
}
