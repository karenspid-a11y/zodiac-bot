import logging
import asyncio
import sqlite3
import random
from datetime import datetime, timedelta
from telegram import Update, LabeledPrice, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    ConversationHandler, PreCheckoutQueryHandler, CallbackQueryHandler, ContextTypes
)
from apscheduler.schedulers.background import BackgroundScheduler

# ==================== НАСТРОЙКИ ====================
TOKEN = "9170520954:AAFAdtAzdu3BQkP2ssO5kgOe1X0KRyTNbXM"          # ← сюда свой токен
PRICES = {                        # Stars
    "trial": 1,   # 3 дня
    1: 150,
    3: 400,
    6: 750,
    12: 1400
}
TRIAL_DAYS = 3
DEFAULT_SEND_HOUR = 9
DEFAULT_SEND_MINUTE = 0
TIMEZONE = "Europe/Moscow"
# ===================================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NAME, GENDER, BIRTHDATE, ZODIAC_CONFIRM, BIRTHTIME = range(5)

def init_db():
    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            name TEXT,
            gender TEXT,
            birthdate TEXT,
            zodiac TEXT,
            sub_until TEXT,
            send_hour INTEGER DEFAULT 9,
            send_minute INTEGER DEFAULT 0
        )
    """)
    # миграция, если колонок ещё нет
    try:
        c.execute("ALTER TABLE users ADD COLUMN send_hour INTEGER DEFAULT 9")
    except:
        pass
    try:
        c.execute("ALTER TABLE users ADD COLUMN birth_time TEXT")
    except:
        pass
    conn.commit()
    conn.close()

def get_zodiac(date_str: str) -> str:
    try:
        d = datetime.strptime(date_str, "%d.%m.%Y")
        month, day = d.month, d.day
    except:
        return "Неизвестно"

    if (month == 3 and day >= 21) or (month == 4 and day <= 19):
        return "Овен"
    elif (month == 4 and day >= 20) or (month == 5 and day <= 20):
        return "Телец"
    elif (month == 5 and day >= 21) or (month == 6 and day <= 20):
        return "Близнецы"
    elif (month == 6 and day >= 21) or (month == 7 and day <= 22):
        return "Рак"
    elif (month == 7 and day >= 23) or (month == 8 and day <= 22):
        return "Лев"
    elif (month == 8 and day >= 23) or (month == 9 and day <= 22):
        return "Дева"
    elif (month == 9 and day >= 23) or (month == 10 and day <= 22):
        return "Весы"
    elif (month == 10 and day >= 23) or (month == 11 and day <= 21):
        return "Скорпион"
    elif (month == 11 and day >= 22) or (month == 12 and day <= 21):
        return "Стрелец"
    elif (month == 12 and day >= 22) or (month == 1 and day <= 19):
        return "Козерог"
    elif (month == 1 and day >= 20) or (month == 2 and day <= 18):
        return "Водолей"
    else:
        return "Рыбы"

# Генератор серьёзных напутствий (уникальные каждый день)
SIGN_THEMES = {
    "Овен": {
        "traits": ["решительность", "энергия", "прямота", "инициатива", "смелость"],
        "advice": [
            "сегодня полезно направить внутреннюю энергию в одно конкретное дело, а не распылять её на множество задач одновременно",
            "перед тем как начать действовать, стоит коротко сформулировать цель — это поможет сохранить фокус",
            "прямота сегодня может быть сильной стороной, если её сочетать с уважением к собеседнику",
            "лучше начинать с самого важного, пока силы ещё свежие",
            "импульсивные решения лучше отложить на несколько минут и посмотреть на ситуацию спокойнее",
            "сегодня хорошо проявлять инициативу в том, что давно откладывалось",
            "энергия знака помогает преодолевать препятствия, если не тратить её на мелкие конфликты",
            "полезно заранее продумать первый шаг и сразу его сделать",
            "честность с собой о приоритетах дня делает действия более эффективными",
            "вместо того чтобы спорить, можно просто обозначить свою позицию и двигаться дальше"
        ]
    },
    "Телец": {
        "traits": ["стабильность", "терпение", "практичность", "чувственность", "упорство"],
        "advice": [
            "сегодня стоит опираться на привычный ритм и не форсировать изменения",
            "практичные шаги приносят больше пользы, чем большие планы без реализации",
            "полезно уделить внимание комфорту и качеству того, что уже есть",
            "терпение помогает довести начатое до конца без лишнего напряжения",
            "лучше выбирать качество вместо количества в делах и общении",
            "сегодня хорошо укреплять то, что уже построено, а не начинать всё с нуля",
            "материальная и эмоциональная стабильность поддерживают друг друга",
            "стоит прислушаться к телу и не игнорировать сигналы усталости",
            "упорство особенно ценно в рутинных, но важных задачах",
            "маленькие улучшения в привычной обстановке дают ощутимый результат"
        ]
    },
    "Близнецы": {
        "traits": ["общительность", "гибкость", "любопытство", "быстрота ума", "адаптивность"],
        "advice": [
            "сегодня полезно выбрать одну-две главные темы и не переключаться слишком часто",
            "общение приносит пользу, если в нём есть конкретная цель",
            "гибкость помогает найти неожиданные решения, но важно не терять направление",
            "лучше фиксировать идеи сразу, чтобы они не растворились",
            "сегодня хорошо собирать информацию и потом спокойно её структурировать",
            "любопытство можно направить на понимание людей и ситуаций глубже",
            "адаптивность — сильная сторона, когда она служит делу, а не просто меняет планы",
            "стоит оставлять паузы между разговорами, чтобы мысли успевали оформиться",
            "полезно делиться мыслями, но и уметь выслушивать до конца",
            "ясность в формулировках сегодня важнее количества слов"
        ]
    },
    "Рак": {
        "traits": ["чувствительность", "забота", "интуиция", "привязанность", "эмоциональная глубина"],
        "advice": [
            "сегодня стоит доверять внутреннему ощущению, но проверять его фактами",
            "забота о себе так же важна, как забота о близких",
            "эмоциональная чувствительность помогает лучше понимать других, если не перегружать себя",
            "полезно создавать спокойную обстановку для важных разговоров",
            "интуиция сегодня может подсказать верное направление в личных вопросах",
            "лучше не принимать решения на пике эмоций, а дать себе время остыть",
            "домашняя и близкая среда поддерживает силы",
            "стоит выражать чувства спокойно и ясно, без ожидания, что другие догадаются",
            "защита своих границ сегодня помогает сохранить внутренний баланс",
            "маленькие акты заботы о себе дают больше ресурса на весь день"
        ]
    },
    "Лев": {
        "traits": ["уверенность", "щедрость", "творчество", "лидерство", "желание признания"],
        "advice": [
            "сегодня полезно проявлять инициативу спокойно, без необходимости доказывать свою правоту",
            "творческий подход помогает решать даже обычные задачи интереснее",
            "уверенность растёт, когда действия соответствуют внутренним ценностям",
            "полезно делиться вниманием и признанием с другими — это усиливает собственную позицию",
            "лучше фокусироваться на качестве результата, а не только на внешнем впечатлении",
            "лидерство сегодня проявляется в умении поддержать и направить, а не только вести",
            "стоит выбирать задачи, в которых можно проявить свои сильные стороны",
            "щедрость времени и внимания к близким укрепляет отношения",
            "полезно отмечать свои достижения, даже небольшие",
            "спокойная уверенность сегодня убедительнее громких заявлений"
        ]
    },
    "Дева": {
        "traits": ["внимательность", "аналитичность", "практичность", "стремление к порядку", "служение"],
        "advice": [
            "сегодня стоит сосредоточиться на конкретных, выполнимых шагах",
            "внимание к деталям помогает избежать ошибок, если не превращать его в самокритику",
            "полезно отделять важное от второстепенного и не пытаться улучшить всё сразу",
            "практический подход сегодня даёт больше результата, чем идеальные планы",
            "лучше завершать начатое, прежде чем браться за новое",
            "анализ ситуации полезен, когда после него следует действие",
            "стоит быть мягче к себе и к другим в вопросах совершенства",
            "порядок в одном ключевом деле уже улучшает общее состояние",
            "помощь другим сегодня особенно ценна, когда она конкретна и своевременна",
            "ясность в приоритетах снижает внутреннее напряжение"
        ]
    },
    "Весы": {
        "traits": ["дипломатичность", "стремление к гармонии", "справедливость", "эстетика", "партнёрство"],
        "advice": [
            "сегодня полезно искать решения, которые учитывают интересы всех сторон",
            "гармония достигается не избеганием сложных тем, а спокойным их обсуждением",
            "стоит прислушиваться к собственному мнению так же внимательно, как к чужому",
            "дипломатичность помогает сгладить острые углы, если оставаться честным",
            "лучше принимать решения после того, как собрана необходимая информация",
            "партнёрство сегодня укрепляется через ясность и взаимное уважение",
            "полезно создавать красивую и спокойную обстановку для важных дел",
            "справедливость начинается с честной оценки своих возможностей и границ",
            "стоит выбирать качество общения вместо количества контактов",
            "баланс между своими потребностями и потребностями других — ключевая задача дня"
        ]
    },
    "Скорпион": {
        "traits": ["глубина", "интенсивность", "проницательность", "трансформация", "верность"],
        "advice": [
            "сегодня стоит направлять внутреннюю силу на конструктивные изменения",
            "проницательность помогает видеть суть, если не зацикливаться на подозрениях",
            "полезно отпускать то, что уже не служит развитию",
            "глубина чувств — ресурс, когда она сопровождается ясностью намерений",
            "лучше сосредоточиться на одном важном вопросе, чем распыляться",
            "трансформация сегодня возможна через честный взгляд на ситуацию",
            "стоит сохранять верность своим принципам, не вступая в лишние противостояния",
            "интенсивность можно направить в работу или творчество с хорошим результатом",
            "полезно давать себе время на восстановление после эмоционально насыщенных моментов",
            "ясность в том, чего хочется на самом деле, упрощает выбор"
        ]
    },
    "Стрелец": {
        "traits": ["оптимизм", "свобода", "широта взглядов", "честность", "стремление к развитию"],
        "advice": [
            "сегодня полезно сочетать широкие идеи с конкретными шагами",
            "оптимизм поддерживает, когда он опирается на реальные возможности",
            "свобода выбора важна, но ответственность за последствия остаётся",
            "полезно расширять кругозор через общение или новую информацию",
            "честность с собой о целях помогает не отклоняться от пути",
            "лучше выбирать направление и двигаться, чем долго взвешивать все варианты",
            "стремление к развитию сегодня можно реализовать в небольшом, но значимом действии",
            "стоит сохранять открытость, не теряя при этом фокуса",
            "юмор и лёгкость помогают в общении, если не уходят от сути",
            "перспектива на будущее становится яснее, когда сделан хотя бы один шаг сегодня"
        ]
    },
    "Козерог": {
        "traits": ["дисциплина", "ответственность", "амбициозность", "практичность", "выносливость"],
        "advice": [
            "сегодня стоит опираться на дисциплину, но оставлять место для отдыха",
            "ответственность за свои задачи укрепляет позицию, если не брать на себя чужое",
            "практичные цели достигаются последовательными действиями",
            "полезно отмечать прогресс, даже если он кажется небольшим",
            "амбиции реализуются лучше, когда разбиты на конкретные этапы",
            "выносливость — сильная сторона, когда она не переходит в истощение",
            "лучше сосредоточиться на долгосрочной ценности, а не только на срочности",
            "стоит планировать день так, чтобы оставалось время на восстановление",
            "структура помогает, если она служит делу, а не становится самоцелью",
            "спокойная настойчивость сегодня эффективнее резких рывков"
        ]
    },
    "Водолей": {
        "traits": ["оригинальность", "независимость", "гуманизм", "интеллект", "открытость новому"],
        "advice": [
            "сегодня полезно сочетать оригинальные идеи с практической реализацией",
            "независимость мышления помогает находить нестандартные решения",
            "полезно делиться своими взглядами, оставаясь открытым к другим точкам зрения",
            "интеллектуальный подход сегодня особенно ценен в сложных вопросах",
            "лучше выбирать проекты, в которых можно принести пользу большему числу людей",
            "открытость новому не мешает сохранять свои принципы",
            "стоит давать идеям время на созревание, прежде чем действовать",
            "гуманистический взгляд помогает строить более честные отношения",
            "нестандартный подход может упростить то, что кажется сложным",
            "свобода самовыражения сегодня сочетается с ответственностью за результат"
        ]
    },
    "Рыбы": {
        "traits": ["интуиция", "сострадание", "творчество", "гибкость", "духовность"],
        "advice": [
            "сегодня стоит доверять интуиции, но дополнять её разумной проверкой",
            "сострадание к себе и другим помогает сохранять внутренний баланс",
            "творческий подход может подсказать выход из ситуации, где логика зашла в тупик",
            "полезно отделять свои эмоции от эмоций окружающих",
            "гибкость позволяет адаптироваться, не теряя собственного направления",
            "лучше давать себе время на размышление перед важными ответами",
            "духовная или эмоциональная подпитка сегодня поддерживает силы",
            "стоит выражать чувства ясно, чтобы избежать недопонимания",
            "воображение — ресурс, когда оно направлено на конструктивные образы",
            "спокойное присутствие в моменте помогает принимать более верные решения"
        ]
    }
}

def generate_advice(zodiac: str, name: str) -> str:
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo(TIMEZONE))
    weekday = now.weekday()  # 0=Mon
    month = now.month

    data = SIGN_THEMES.get(zodiac, SIGN_THEMES["Овен"])
    advices = data["advice"]

    # Сезонность
    if month in (12, 1, 2):
        season_note = "Зимний период располагает к более спокойному и собранному ритму."
    elif month in (3, 4, 5):
        season_note = "Весенняя энергия помогает начинать новое и обновляться."
    elif month in (6, 7, 8):
        season_note = "Летнее время поддерживает активность и открытость."
    else:
        season_note = "Осенний период хорошо подходит для завершения дел и подведения итогов."

    # День недели
    day_notes = [
        "Понедельник хорошо начинать с ясного плана на неделю.",
        "Вторник располагает к активным действиям и решениям.",
        "Среда — удачное время для середины пути и корректировки курса.",
        "Четверг помогает доводить начатое до хорошего результата.",
        "Пятница позволяет завершать дела и оставлять пространство для отдыха.",
        "Суббота больше про восстановление и личные дела.",
        "Воскресенье полезно для спокойного планирования и заботы о себе."
    ]
    day_note = day_notes[weekday]

    selected = random.sample(advices, min(7, len(advices)))
    sentences = []

    intro = random.choice([
        f"{name}, сегодня день, когда качества знака {zodiac} могут мягко поддержать тебя.",
        f"Привет, {name}. Сегодня полезно опираться на то, что в тебе уже есть сильного.",
        f"{name}, давай посмотрим, как лучше провести сегодняшний день, опираясь на твой знак.",
    ])
    sentences.append(intro)
    sentences.append(season_note)
    sentences.append(day_note)

    for a in selected:
        s = a[0].upper() + a[1:]
        if not s.endswith("."):
            s += "."
        sentences.append(s)

    connectors = [
        "При этом важно не торопить себя и оставлять пространство для передышки.",
        "Маленькие осознанные шаги сегодня будут ценнее больших рывков.",
        "Если что-то вызывает сопротивление, можно просто отметить это и двигаться дальше в своём темпе.",
        "Слушай себя: тело и настроение часто подсказывают, где сейчас твоя точка опоры.",
        "Не обязательно успевать всё. Достаточно сделать то, что действительно важно именно сегодня.",
    ]
    sentences.extend(random.sample(connectors, 2))

    conclusions = [
        "Такой спокойный и внимательный подход поможет провести день более гармонично.",
        "К вечеру ты, скорее всего, почувствуешь, что день прошёл осмысленнее.",
        "Главное сегодня — ясность и мягкая последовательность.",
        "Пусть день будет твоим, в том ритме, который тебе подходит.",
    ]
    sentences.append(random.choice(conclusions))

    return " ".join(sentences)

def get_daily_message(zodiac: str, name: str) -> str:
    return generate_advice(zodiac, name)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome = (
        "Привет! ✨\n\n"
        "Я присылаю ежедневные напутствия по твоему знаку зодиака — "
        "мягкие и полезные подсказки, как лучше провести день.\n\n"
        "Сначала давай познакомимся, а потом я покажу пример того, что ты будешь получать каждый день.\n\n"
        "Как тебя зовут? 😊"
    )
    await update.message.reply_text(welcome)
    return NAME

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["name"] = update.message.text
    keyboard = [
        [InlineKeyboardButton("Мужской", callback_data="gender_m")],
        [InlineKeyboardButton("Женский", callback_data="gender_f")],
        [InlineKeyboardButton("Другой", callback_data="gender_o")],
    ]
    await update.message.reply_text(
        f"Приятно познакомиться, {context.user_data['name']}!\nВыбери пол:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return GENDER

async def gender_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    gender_map = {"gender_m": "Мужской", "gender_f": "Женский", "gender_o": "Другой"}
    context.user_data["gender"] = gender_map.get(query.data, "Другой")
    await query.edit_message_text("Отлично! Теперь напиши дату рождения в формате ДД.ММ.ГГГГ (например, 15.03.1995)")
    return BIRTHDATE

async def get_birthdate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    birthdate = update.message.text.strip()
    try:
        datetime.strptime(birthdate, "%d.%m.%Y")
    except:
        await update.message.reply_text("Неправильный формат. Напиши так: 15.03.1995")
        return BIRTHDATE

    calculated = get_zodiac(birthdate)
    context.user_data["birthdate"] = birthdate
    context.user_data["calculated_zodiac"] = calculated

    keyboard = [
        [InlineKeyboardButton(f"Да, {calculated}", callback_data=f"zodiac_yes_{calculated}")],
        [InlineKeyboardButton("Нет, выбрать другой", callback_data="zodiac_no")],
    ]
    await update.message.reply_text(
        f"По дате рождения твой знак: **{calculated}**.\nЭто верно?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )
    return ZODIAC_CONFIRM

async def zodiac_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data.startswith("zodiac_yes_"):
        zodiac = query.data.replace("zodiac_yes_", "")
        context.user_data["zodiac"] = zodiac
        await query.edit_message_text(
            f"Знак: {zodiac}\n\n"
            "Теперь время рождения (необязательно). Напиши в формате ЧЧ:ММ (например, 14:30) "
            "или напиши «пропустить»."
        )
        return BIRTHTIME
    else:
        # показать список знаков
        signs = ["Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева",
                 "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы"]
        buttons = [[InlineKeyboardButton(s, callback_data=f"pick_{s}")] for s in signs]
        await query.edit_message_text("Выбери свой знак зодиака:", reply_markup=InlineKeyboardMarkup(buttons))
        return ZODIAC_CONFIRM

async def pick_zodiac(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data.startswith("pick_"):
        zodiac = query.data.replace("pick_", "")
        context.user_data["zodiac"] = zodiac
        await query.edit_message_text(
            f"Знак: {zodiac}\n\n"
            "Теперь время рождения (необязательно). Напиши в формате ЧЧ:ММ (например, 14:30) "
            "или напиши «пропустить»."
        )
        return BIRTHTIME
    return ZODIAC_CONFIRM

async def get_birthtime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().lower()
    birth_time = None
    if text not in ("пропустить", "нет", "skip", "-"):
        try:
            datetime.strptime(text, "%H:%M")
            birth_time = text
        except:
            await update.message.reply_text("Неправильный формат. Напиши ЧЧ:ММ или «пропустить».")
            return BIRTHTIME

    context.user_data["birth_time"] = birth_time

    user_id = update.effective_user.id
    name = context.user_data["name"]
    gender = context.user_data["gender"]
    birthdate = context.user_data["birthdate"]
    zodiac = context.user_data["zodiac"]

    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO users (user_id, name, gender, birthdate, zodiac, birth_time, sub_until, send_hour, send_minute)
        VALUES (?, ?, ?, ?, ?, ?, 
            COALESCE((SELECT sub_until FROM users WHERE user_id = ?), NULL),
            COALESCE((SELECT send_hour FROM users WHERE user_id = ?), 9),
            COALESCE((SELECT send_minute FROM users WHERE user_id = ?), 0)
        )
    """, (user_id, name, gender, birthdate, zodiac, birth_time, user_id, user_id, user_id))
    conn.commit()
    conn.close()

    time_info = f"\nВремя рождения: {birth_time}" if birth_time else "\nВремя рождения: не указано"

    # Пример напутствия
    example = generate_advice(zodiac, name)
    example_text = (
        f"Готово, {name}! ✨\n"
        f"Знак: {zodiac}{time_info}\n\n"
        f"Вот как выглядит твоё напутствие на сегодня:\n\n"
        f"{example}\n\n"
        f"Хочешь получать такие сообщения каждый день?"
    )

    keyboard = [
        [InlineKeyboardButton("Попробовать 3 дня за 1 ⭐", callback_data="sub_trial")],
        [InlineKeyboardButton("Подписка на месяц", callback_data="sub_1")],
        [InlineKeyboardButton("Посмотреть все варианты", callback_data="show_buy")],
    ]
    await update.message.reply_text(example_text, reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationHandler.END

async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton(f"Попробовать 3 дня — 1 ⭐", callback_data="sub_trial")],
        [InlineKeyboardButton(f"1 месяц — {PRICES[1]} ⭐", callback_data="sub_1")],
        [InlineKeyboardButton(f"3 месяца — {PRICES[3]} ⭐", callback_data="sub_3")],
        [InlineKeyboardButton(f"6 месяцев — {PRICES[6]} ⭐", callback_data="sub_6")],
        [InlineKeyboardButton(f"12 месяцев — {PRICES[12]} ⭐", callback_data="sub_12")],
    ]
    await update.message.reply_text(
        "Выбери, как хочешь начать 💫\n\n"
        "Можно сначала попробовать 3 дня всего за 1 звезду, "
        "а потом уже выбрать удобный срок.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_buy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton(f"Попробовать 3 дня — 1 ⭐", callback_data="sub_trial")],
        [InlineKeyboardButton(f"1 месяц — {PRICES[1]} ⭐", callback_data="sub_1")],
        [InlineKeyboardButton(f"3 месяца — {PRICES[3]} ⭐", callback_data="sub_3")],
        [InlineKeyboardButton(f"6 месяцев — {PRICES[6]} ⭐", callback_data="sub_6")],
        [InlineKeyboardButton(f"12 месяцев — {PRICES[12]} ⭐", callback_data="sub_12")],
    ]
    await query.edit_message_text(
        "Выбери удобный вариант 💫",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def buy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    choice = query.data.split("_")[1]

    if choice == "trial":
        price = PRICES["trial"]
        title = "Пробный период — 3 дня"
        desc = "3 дня ежедневных напутствий по твоему знаку"
        payload = f"sub_{update.effective_user.id}_trial_{int(datetime.now().timestamp())}"
        label = "Пробный период 3 дня"
    else:
        months = int(choice)
        price = PRICES[months]
        title = f"Подписка на {months} мес."
        desc = "Ежедневные напутствия по твоему знаку зодиака"
        payload = f"sub_{update.effective_user.id}_{months}_{int(datetime.now().timestamp())}"
        label = f"Подписка на {months} мес."

    prices = [LabeledPrice(label, price)]
    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title=title,
        description=desc,
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=prices
    )
    await query.edit_message_text("Счёт отправлен ✨")

async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.pre_checkout_query.answer(ok=True)

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    payload = update.message.successful_payment.invoice_payload
    parts = payload.split("_")
    kind = parts[2] if len(parts) > 2 else "1"

    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("SELECT sub_until FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    now = datetime.now()
    if row and row[0]:
        current = datetime.strptime(row[0], "%Y-%m-%d")
        start = current if current > now else now
    else:
        start = now

    if kind == "trial":
        until = (start + timedelta(days=TRIAL_DAYS)).strftime("%Y-%m-%d")
        period_text = "пробный период на 3 дня"
    else:
        months = int(kind)
        until = (start + timedelta(days=30 * months)).strftime("%Y-%m-%d")
        period_text = f"подписка на {months} мес."

    c.execute("UPDATE users SET sub_until = ? WHERE user_id = ?", (until, user_id))
    conn.commit()
    conn.close()

    await update.message.reply_text(
        f"Оплата прошла! {period_text.capitalize()} активен(а) до {until}.\n"
        f"Каждый день буду присылать напутствие (время можно изменить командой /time)."
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("SELECT name, zodiac, sub_until, send_hour, send_minute FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()

    if not row:
        await update.message.reply_text("Сначала пройди регистрацию через /start")
        return

    name, zodiac, sub_until, hour, minute = row
    time_str = f"{hour:02d}:{minute:02d}"
    if sub_until and datetime.strptime(sub_until, "%Y-%m-%d") >= datetime.now():
        text = f"{name}, знак: {zodiac}\nПодписка до {sub_until}\nВремя рассылки: {time_str}"
    else:
        text = f"{name}, знак: {zodiac}\nПодписка не активна.\nВремя рассылки: {time_str}\nОформи через /buy"
    await update.message.reply_text(text)

async def set_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Напиши время в формате /time ЧЧ:ММ\nПример: /time 08:30")
        return
    try:
        t = context.args[0]
        hour, minute = map(int, t.split(":"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except:
        await update.message.reply_text("Неправильный формат. Пример: /time 09:15")
        return

    user_id = update.effective_user.id
    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("UPDATE users SET send_hour = ?, send_minute = ? WHERE user_id = ?", (hour, minute, user_id))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"Время рассылки изменено на {hour:02d}:{minute:02d}")

def send_daily_horoscopes(app):
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo(TIMEZONE))
    current_hour = now.hour
    current_minute = now.minute
    today = now.strftime("%Y-%m-%d")

    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("""
        SELECT user_id, name, zodiac FROM users 
        WHERE sub_until >= ? AND send_hour = ? AND send_minute = ?
    """, (today, current_hour, current_minute))
    users = c.fetchall()
    conn.close()

    logger.info(f"Проверка рассылки: {current_hour:02d}:{current_minute:02d}, найдено пользователей: {len(users)}")

    for user_id, name, zodiac in users:
        try:
            msg = get_daily_message(zodiac, name)
            text_msg = f"Доброе утро, {name} ✨\n\n{msg}\n\nТвой знак: {zodiac}"
            # Надёжная отправка
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(app.bot.send_message(user_id, text_msg))
            loop.close()
            logger.info(f"Отправлено {user_id}")
        except Exception as e:
            logger.error(f"Не смог отправить {user_id}: {e}")

async def test_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /test — отправить напутствие прямо сейчас (для проверки)"""
    user_id = update.effective_user.id
    conn = sqlite3.connect("users.db")
    c = conn.cursor()
    c.execute("SELECT name, zodiac, sub_until FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        await update.message.reply_text("Сначала пройди регистрацию через /start")
        return
    name, zodiac, sub_until = row
    if not sub_until or datetime.strptime(sub_until, "%Y-%m-%d") < datetime.now():
        await update.message.reply_text("Нет активной подписки. Оформи через /buy")
        return
    msg = get_daily_message(zodiac, name)
    await update.message.reply_text(f"Тестовое напутствие:\n\n{msg}\n\nТвой знак: {zodiac}")

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            GENDER: [CallbackQueryHandler(gender_callback)],
            BIRTHDATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_birthdate)],
            ZODIAC_CONFIRM: [
                CallbackQueryHandler(zodiac_confirm, pattern="^zodiac_"),
                CallbackQueryHandler(pick_zodiac, pattern="^pick_"),
            ],
            BIRTHTIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_birthtime)],
        },
        fallbacks=[]
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("buy", buy))
    app.add_handler(CallbackQueryHandler(buy_callback, pattern="^sub_"))
    app.add_handler(CallbackQueryHandler(show_buy_callback, pattern="^show_buy$"))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("time", set_time))
    app.add_handler(CommandHandler("test", test_send))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))

    scheduler = BackgroundScheduler(timezone=TIMEZONE)
    # Проверяем каждую минуту, кому пора слать
    scheduler.add_job(send_daily_horoscopes, "cron", minute="*", args=[app])
    scheduler.start()

    print("Бот запущен...")
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    app.run_polling()

if __name__ == "__main__":
    main()
