from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from database import init_db, get_question_by_number, get_all_questions

BOT_TOKEN = "8442090746:AAGkreejmsJo_mEou7JV6StC4GBgm7Q7uEE"

TOTAL_QUESTIONS = 100

# Хранилище состояний пользователей: {user_id: {"current_question": int, "answers": {}}}
user_sessions: dict[int, dict] = {}


def _get_rating_keyboard() -> ReplyKeyboardMarkup:
    """Формирует фиксированную клавиатуру с оценками 1–5."""
    buttons = [["1", "2", "3", "4", "5"]]
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


def _get_rating_with_navigation_keyboard() -> ReplyKeyboardMarkup:
    """Формирует клавиатуру с оценками 1-5 и кнопками навигации."""
    buttons = [
        ["1", "2", "3", "4", "5"],
        ["◀️ Назад", "Вперёд ▶️"]
    ]
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


def _get_start_keyboard() -> ReplyKeyboardMarkup:
    """Формирует стартовую клавиатуру с доступными командами."""
    buttons = [["/test"], ["/results"], ["/help"]]
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


def _get_or_create_session(user_id: int) -> dict:
    """Получает или создаёт сессию пользователя, восстанавливая max_answered из answers."""
    if user_id not in user_sessions:
        user_sessions[user_id] = {"current_question": 1, "answers": {}}

    session = user_sessions[user_id]
    # Восстанавливаем max_answered из фактических ответов
    session["max_answered"] = max(session["answers"].keys(), default=0)
    return session


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start — сброс прогресса и приветствие."""
    user_id = update.effective_user.id
    # Полностью сбрасываем сессию пользователя
    user_sessions[user_id] = {"current_question": 1, "answers": {}}

    text = (
        "👋 Добро пожаловать в бот для психологического тестирования!\n\n"
        "Ваш прогресс сброшен. Тест начат заново.\n\n"
        "📋 Доступные команды:\n"
        "/test — начать тест\n"
        "/results — посмотреть текущие результаты\n"
        "/help — справка по боту\n\n"
        "Готовы начать? Отправьте /test!"
    )
    await update.message.reply_text(
        text, reply_markup=_get_start_keyboard()
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /help."""
    text = (
        "📖 Справка\n\n"
        "Бот проведёт вас через 100 вопросов, охватывающих 8 блоков:\n"
        "1. Темперамент\n"
        "2. Характер\n"
        "3. Ценности и убеждения\n"
        "4. Эмоциональная сфера\n"
        "5. Когнитивные особенности\n"
        "6. Способности и одарённость\n"
        "7. Мотивация и направленность\n"
        "8. Самосознание и самооценка\n\n"
        "На каждый вопрос ответьте числом от 1 до 5:\n"
        "1 — совсем не согласен\n"
        "2 — скорее не согласен\n"
        "3 — затрудняюсь ответить\n"
        "4 — скорее согласен\n"
        "5 — полностью согласен\n\n"
        "Команды:\n"
        "/start — главное меню\n"
        "/test — начать / продолжить тест\n"
        "/results — текущие результаты"
    )
    await update.message.reply_text(text, reply_markup=_get_start_keyboard())


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /test — начинает тест или продолжает с последнего вопроса."""
    user_id = update.effective_user.id

    session = _get_or_create_session(user_id)
    question_number = session["current_question"]

    if question_number > TOTAL_QUESTIONS:
        await update.message.reply_text(
            "🎉 Вы уже прошли все 100 вопросов! Используйте /results для просмотра результатов.",
            reply_markup=_get_start_keyboard(),
        )
        return

    await _show_question(update, session, question_number)


async def _show_question(update: Update, session: dict, question_number: int):
    """Показывает вопрос с соответствующей клавиатурой в зависимости от того, отвечен ли он."""
    question = get_question_by_number(question_number)
    if not question:
        await update.message.reply_text(
            f"❌ Вопрос #{question_number} не найден в базе данных.",
            reply_markup=_get_start_keyboard(),
        )
        return

    # Определяем, отвечен ли этот вопрос
    is_answered = question_number in session["answers"]

    # Формируем текст
    text = (
        f"📝 Вопрос {question_number} из {TOTAL_QUESTIONS}\n"
        f"📂 Категория: {question['category']}\n\n"
        f"{question['text']}"
    )

    # Если вопрос уже отвечен, показываем его текущий ответ
    if is_answered:
        current_answer = session["answers"][question_number]
        text += f"\n\n💬 Ваш текущий ответ: {current_answer}"

    # Выбираем клавиатуру: с навигацией если есть отвеченные вопросы
    has_answered = session["max_answered"] > 0
    keyboard = _get_rating_with_navigation_keyboard() if has_answered else _get_rating_keyboard()

    await update.message.reply_text(text, reply_markup=keyboard)


async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает ответ пользователя или команды навигации."""
    user_id = update.effective_user.id
    answer_text = update.message.text.strip()

    session = _get_or_create_session(user_id)

    # Обработка навигации — только если есть отвеченные вопросы
    if answer_text == "◀️ Назад":
        if session["max_answered"] == 0:
            await update.message.reply_text(
                "Сначала ответьте хотя бы на один вопрос.",
                reply_markup=_get_rating_keyboard(),
            )
            return
        await _handle_back(update, session)
        return

    if answer_text == "Вперёд ▶️":
        if session["max_answered"] == 0:
            await update.message.reply_text(
                "Сначала ответьте хотя бы на один вопрос.",
                reply_markup=_get_rating_keyboard(),
            )
            return
        await _handle_forward(update, session)
        return

    # Обработка ответа (1-5)
    if answer_text not in ("1", "2", "3", "4", "5"):
        has_answered = session["max_answered"] > 0
        keyboard = _get_rating_with_navigation_keyboard() if has_answered else _get_rating_keyboard()
        await update.message.reply_text(
            "Пожалуйста, выберите число от 1 до 5 с помощью клавиатуры.",
            reply_markup=keyboard,
        )
        return

    question_number = session["current_question"]
    session["answers"][question_number] = int(answer_text)
    session["max_answered"] = max(session["max_answered"], question_number)

    # Переходим к следующему вопросу
    session["current_question"] += 1

    if session["current_question"] > TOTAL_QUESTIONS:
        await update.message.reply_text(
            "🎉 Поздравляем! Вы завершили все 100 вопросов!\n\n"
            "Используйте /results для просмотра результатов.",
            reply_markup=_get_start_keyboard(),
        )
        return

    await _show_question(update, session, session["current_question"])


async def _handle_back(update: Update, session: dict):
    """Обработка кнопки 'Назад'."""
    current = session["current_question"]

    # Можно двигаться назад только до 1-го вопроса
    if current <= 1:
        await update.message.reply_text(
            "Вы уже на первом вопросе. Назад двигаться некуда.",
            reply_markup=_get_rating_with_navigation_keyboard(),
        )
        return

    session["current_question"] = current - 1
    await _show_question(update, session, session["current_question"])


async def _handle_forward(update: Update, session: dict):
    """Обработка кнопки 'Вперёд'."""
    current = session["current_question"]

    # Можно двигаться вперёд только до max_answered + 1
    max_allowed = session["max_answered"] + 1

    if current >= max_allowed:
        await update.message.reply_text(
            "Вперёд можно двигаться только до следующего неотвеченного вопроса. Сначала ответьте на текущий вопрос.",
            reply_markup=_get_rating_with_navigation_keyboard(),
        )
        return

    session["current_question"] = current + 1
    await _show_question(update, session, session["current_question"])


def _get_answer(answers: dict, q_num: int, default: int = 3) -> int:
    """Получить ответ на вопрос или значение по умолчанию."""
    return answers.get(q_num, default)


def _reverse(score: int) -> int:
    """Реверс балла: 1→5, 2→4, 3→3, 4→2, 5→1."""
    return 6 - score


def _avg(answers: dict, questions: list[int], reverse_map: dict[int, bool] = None) -> float:
    """Средний балл по списку вопросов. reverse_map — {q_num: True} для обратных вопросов."""
    if not questions:
        return 0.0
    total = 0
    for q in questions:
        score = _get_answer(answers, q, 3)
        if reverse_map and q in reverse_map:
            score = _reverse(score)
        total += score
    return total / len(questions)


def _level(score: float) -> str:
    """Определить уровень выраженности."""
    if score < 2.5:
        return "низкий"
    elif score < 3.5:
        return "средний"
    else:
        return "высокий"


def _analyze_temperament(answers: dict) -> list[str]:
    """Анализ блока «Темперамент» (1-12)."""
    results = []

    impulse = _avg(answers, [1, 5])
    switch = _avg(answers, [2, 6])
    emo_sens = _avg(answers, [4, 8])
    tempo = _avg(answers, [3, 7, 10, 11])

    results.append(f"Импульсивность: {impulse:.2f} ({_level(impulse)})")
    results.append(f"Переключаемость: {switch:.2f} ({_level(switch)})")
    results.append(f"Эмоц. чувствительность: {emo_sens:.2f} ({_level(emo_sens)})")
    results.append(f"Темп/ритм: {tempo:.2f} ({_level(tempo)})")

    # Тип темперамента
    if impulse > 3.5 and tempo < 2.5:
        temp_type = "Холерик"
    elif switch > 3.5 and emo_sens < 2.5:
        temp_type = "Сангвиник"
    elif tempo > 3.5 and impulse < 2.5:
        temp_type = "Флегматик"
    elif emo_sens > 3.5 and switch < 2.5:
        temp_type = "Меланхолик"
    else:
        temp_type = "Смешанный тип"

    results.insert(0, f"🧠 Тип темперамента: {temp_type}")
    return results


def _analyze_character(answers: dict) -> list[str]:
    """Анализ блока «Характер» (13-25)."""
    results = []

    comm = _avg(answers, [13, 24])
    will = _avg(answers, [14, 17, 23, 25])
    emo = _avg(answers, [15, 22])
    moral = _avg(answers, [16, 18, 21])
    depend = _avg(answers, [19, 20])

    results.append(f"Коммуникативность: {comm:.2f} ({_level(comm)})")
    results.append(f"Волевые качества: {will:.2f} ({_level(will)})")
    results.append(f"Эмоциональные черты: {emo:.2f} ({_level(emo)})")
    results.append(f"Морально-этические: {moral:.2f} ({_level(moral)})")
    results.append(f"Зависимость/уступчивость: {depend:.2f} ({_level(depend)})")

    # Интегральные характеристики
    if will > 3.5 and depend < 2.5:
        results.append("💪 Сильный волевой характер")
    if depend > 3.5 and will < 2.5:
        results.append("🤝 Мягкий, конформный характер")
    if emo > 3.5:
        results.append("⚡ Эмоционально неустойчивый характер")
    if moral > 3.5 and comm > 3.5:
        results.append("🌟 Социально зрелый характер")

    return results


def _analyze_values(answers: dict) -> list[str]:
    """Анализ блока «Ценности и убеждения» (26-37)."""
    results = []

    social = _avg(answers, [26, 32, 37])
    prof = _avg(answers, [27, 36])
    ethics = _avg(answers, [28, 35])
    personal = _avg(answers, [29, 30, 31, 34])
    altruism = _avg(answers, [33])

    vals = {
        "Социальные ценности (семья, дружба)": social,
        "Профессиональные и статусные": prof,
        "Этические принципы": ethics,
        "Личные ценности (духовность, комфорт)": personal,
        "Альтруистические": altruism,
    }

    for name, score in vals.items():
        results.append(f"{name}: {score:.2f} ({_level(score)})")

    # Ведущая ориентация
    max_name = max(vals, key=vals.get)
    if vals[max_name] > 3.5:
        results.append(f"🎯 Ведущая ориентация: {max_name}")

    return results


def _analyze_emotional(answers: dict) -> list[str]:
    """Анализ блока «Эмоциональная сфера» (38-50)."""
    results = []

    intensity = _avg(answers, [38, 46])
    optimism = _avg(answers, [39, 50])
    anxiety = _avg(answers, [42])
    eq = _avg(answers, [40, 48])
    regulation = _avg(answers, [41, 44, 49])
    expressiveness = _avg(answers, [47])
    lability = _avg(answers, [43])

    # Реверс 45
    q45 = _reverse(_get_answer(answers, 45, 3))

    results.append(f"Интенсивность переживаний: {intensity:.2f} ({_level(intensity)})")
    results.append(f"Оптимизм: {optimism:.2f} ({_level(optimism)})")
    results.append(f"Тревожность: {anxiety:.2f} ({_level(anxiety)})")
    results.append(f"Эмоциональный интеллект: {eq:.2f} ({_level(eq)})")
    results.append(f"Эмоциональная регуляция: {regulation:.2f} ({_level(regulation)})")
    results.append(f"Экспрессивность: {expressiveness:.2f} ({_level(expressiveness)})")
    results.append(f"Лабильность настроения: {lability:.2f} ({_level(lability)})")
    results.append(f"Эмпатия (реверс 45): {q45} ({_level(q45)})")

    # Интеграция
    if intensity > 3.5 and regulation < 2.5:
        results.append("⚠️ Эмоциональная нестабильность")
    if eq > 3.5 and regulation > 3.5:
        results.append("✅ Зрелая эмоциональная сфера")
    if anxiety > 3.5 and optimism < 2.5:
        results.append("😰 Склонность к дистрессу")

    return results


def _analyze_cognitive(answers: dict) -> list[str]:
    """Анализ блока «Когнитивные особенности» (51-62)."""
    results = []

    speed = _avg(answers, [51, 58])
    analytic = _avg(answers, [52, 53, 62])
    intuitive = _avg(answers, [54, 59])
    flexibility = _avg(answers, [61])
    rigidity = _avg(answers, [55])
    critical = _avg(answers, [57])
    creative = _avg(answers, [56])
    concentration = _avg(answers, [60])

    results.append(f"Скорость мышления: {speed:.2f} ({_level(speed)})")
    results.append(f"Аналитический стиль: {analytic:.2f} ({_level(analytic)})")
    results.append(f"Интуитивный стиль: {intuitive:.2f} ({_level(intuitive)})")
    results.append(f"Когнитивная гибкость: {flexibility:.2f} ({_level(flexibility)})")
    results.append(f"Когнитивная ригидность: {rigidity:.2f} ({_level(rigidity)})")
    results.append(f"Критическое мышление: {critical:.2f} ({_level(critical)})")
    results.append(f"Креативность: {creative:.2f} ({_level(creative)})")
    results.append(f"Концентрация внимания: {concentration:.2f} ({_level(concentration)})")

    # Интеграция
    if analytic > 3.5 and intuitive < 2.5:
        results.append("🔍 Аналитический тип мышления")
    if intuitive > 3.5 and creative > 3.5:
        results.append("🎨 Интуитивно-творческий тип")
    if flexibility > 3.5 and rigidity < 2.5:
        results.append("🔄 Гибкий когнитивный стиль")

    return results


def _analyze_abilities(answers: dict) -> list[str]:
    """Анализ блока «Способности и одарённость» (63-74)."""
    results = []

    general = _avg(answers, [63, 68, 71])
    math = _avg(answers, [64])
    linguistic = _avg(answers, [69])
    music = _avg(answers, [65])
    motor = _avg(answers, [70])
    creative = _avg(answers, [66, 72, 73])
    social = _avg(answers, [74])
    observation = _avg(answers, [67])

    abilities = {
        "Общая обучаемость": general,
        "Математические": math,
        "Лингвистические": linguistic,
        "Музыкальные": music,
        "Моторные/телесные": motor,
        "Творческие": creative,
        "Социальные": social,
        "Наблюдательность": observation,
    }

    for name, score in abilities.items():
        results.append(f"{name}: {score:.2f} ({_level(score)})")

    # Одарённость
    gifted = [name for name, score in abilities.items() if score >= 4.5]
    if gifted:
        results.append(f"⭐ Высокий потенциал: {', '.join(gifted)}")

    return results


def _analyze_motivation(answers: dict) -> list[str]:
    """Анализ блока «Мотивация и направленность» (75-87)."""
    results = []

    safety = _avg(answers, [75, 87])
    recognition = _avg(answers, [76, 83])
    self_real = _avg(answers, [77, 86])
    altruism = _avg(answers, [79])
    goals = _avg(answers, [78])
    challenge = _avg(answers, [80])
    autonomy = _avg(answers, [82])
    avoid_fail = _avg(answers, [81])
    external = _avg(answers, [84])
    impulsive = _avg(answers, [85])

    motivations = {
        "Безопасность": safety,
        "Признание/статус": recognition,
        "Самореализация/любопытство": self_real,
        "Альтруизм": altruism,
        "Долгосрочные цели": goals,
        "Вызов/преодоление": challenge,
        "Автономия": autonomy,
        "Избегание неудачи": avoid_fail,
        "Внешний контроль": external,
        "Импульсивность": impulsive,
    }

    for name, score in motivations.items():
        results.append(f"{name}: {score:.2f} ({_level(score)})")

    # Доминирующая мотивация
    max_name = max(motivations, key=motivations.get)
    if motivations[max_name] > 3.5:
        results.append(f"🎯 Доминирующая мотивация: {max_name}")

    return results


def _analyze_self_awareness(answers: dict) -> list[str]:
    """Анализ блока «Самосознание и самооценка» (88-100)."""
    results = []

    # Реверсы
    q92 = _reverse(_get_answer(answers, 92, 3))
    q93 = _reverse(_get_answer(answers, 93, 3))
    q97 = _reverse(_get_answer(answers, 97, 3))

    self_image = _avg(answers, [88, 96])
    self_esteem = ( _get_answer(answers, 89, 3) + q92 + q93 ) / 3
    adequacy = _avg(answers, [94, 100])  # 97 уже реверсирован отдельно
    aspirations = _avg(answers, [90])
    aspiration_match = _avg(answers, [100])
    reflection = _avg(answers, [91, 98, 99])
    time_perspective = _avg(answers, [95])

    results.append(f"Образ «Я» (ясность): {self_image:.2f} ({_level(self_image)})")
    results.append(f"Уровень самооценки: {self_esteem:.2f} ({_level(self_esteem)})")
    results.append(f"Адекватность/стабильность: {adequacy:.2f} ({_level(adequacy)})")
    results.append(f"Уровень притязаний: {aspirations:.2f} ({_level(aspirations)})")
    results.append(f"Соответствие способностям: {aspiration_match:.2f} ({_level(aspiration_match)})")
    results.append(f"Рефлексия: {reflection:.2f} ({_level(reflection)})")
    results.append(f"Временная перспектива: {time_perspective:.2f} ({_level(time_perspective)})")

    # Интерпретация самооценки
    if self_esteem < 2.5:
        results.append("📉 Низкая самооценка")
    elif self_esteem < 4.0:
        results.append("✅ Адекватная самооценка")
    else:
        results.append("📈 Завышенная самооценка")

    # Адекватность
    adequacy_full = (_get_answer(answers, 94, 3) + q97 + _get_answer(answers, 100, 3)) / 3
    if adequacy_full > 3.5:
        results.append("🎯 Реалистичная самооценка и стабильность")

    # Общий уровень самосознания
    total_scores = [
        _get_answer(answers, 88, 3),
        _get_answer(answers, 89, 3),
        q92, q93,
        _get_answer(answers, 94, 3),
        q97,
        _get_answer(answers, 95, 3),
        _get_answer(answers, 96, 3),
        _get_answer(answers, 98, 3),
        _get_answer(answers, 99, 3),
        _get_answer(answers, 100, 3),
        _get_answer(answers, 90, 3),
        _get_answer(answers, 91, 3),
    ]
    total_avg = sum(total_scores) / len(total_scores)
    if total_avg > 3.5:
        results.append("🧠 Развитая рефлексия и целостная Я-концепция")

    return results


def _determine_temperament(answers: dict) -> str:
    """Определяет тип темперамента на основе правил из notes.md."""
    # Холерик: высокие баллы по 1,5 + низкие по 3,7
    chol_high = _get_answer(answers, 1) >= 4 and _get_answer(answers, 5) >= 4
    chol_low = _get_answer(answers, 3) <= 2 and _get_answer(answers, 7) <= 2
    chol_score = int(chol_high) + int(chol_low)

    # Сангвиник: высокие по 2,6 + низкие по 8
    sang_high = _get_answer(answers, 2) >= 4 and _get_answer(answers, 6) >= 4
    sang_low = _get_answer(answers, 8) <= 2
    sang_score = int(sang_high) + int(sang_low)

    # Флегматик: высокие по 11,12
    phleg_score = int(_get_answer(answers, 11) >= 4) + int(_get_answer(answers, 12) >= 4)

    # Меланхолик: высокие по 4,8,10
    mel_score = int(_get_answer(answers, 4) >= 4) + int(_get_answer(answers, 8) >= 4) + int(_get_answer(answers, 10) >= 4)

    scores = {
        "Холерик": chol_score,
        "Сангвиник": sang_score,
        "Флегматик": phleg_score,
        "Меланхолик": mel_score,
    }

    max_score = max(scores.values())
    if max_score == 0:
        return "Не определён (недостаточно данных)"

    # Если несколько типов с одинаковым максимальным баллом
    top_types = [t for t, s in scores.items() if s == max_score]
    if len(top_types) > 1:
        return f"Смешанный тип: {' / '.join(top_types)}"

    return top_types[0]


def _assess_self_esteem(answers: dict) -> str:
    """Оценивает адекватность самооценки на основе правил из notes.md."""
    # 89 — общая самооценка (средние или чуть выше = 3-4)
    q89 = _get_answer(answers, 89)
    # 88, 96, 98 — самосознание (высокие = 4-5)
    q88 = _get_answer(answers, 88)
    q96 = _get_answer(answers, 96)
    q98 = _get_answer(answers, 98)
    # 92, 93, 97 — отсутствие крайних значений (не 1-2 и не 5)
    q92 = _get_answer(answers, 92)
    q93 = _get_answer(answers, 93)
    q97 = _get_answer(answers, 97)

    issues = []

    # Проверка 89
    if q89 < 3:
        issues.append("заниженная общая самооценка (вопр. 89)")

    # Проверка 88, 96, 98 — должны быть высокими
    if q88 < 4:
        issues.append("низкое представление о своих сторонах (вопр. 88)")
    if q96 < 4:
        issues.append("трудности с честностью о своих мотивах (вопр. 96)")
    if q98 < 4:
        issues.append("слабая способность смотреть на жизнь со стороны (вопр. 98)")

    # Проверка 92, 93, 97 — не должны быть крайними
    if q92 >= 4:
        issues.append("трудности с принятием комплиментов (вопр. 92)")
    if q93 >= 4:
        issues.append("склонность сравнивать себя не в свою пользу (вопр. 93)")
    if q97 >= 4:
        issues.append("склонность переоценивать свои возможности (вопр. 97)")

    if not issues:
        return "Адекватная и устойчивая самооценка ✅"
    else:
        return "Зоны внимания:\n" + "\n".join(f"  • {issue}" for issue in issues)


async def results(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /results — показывает детальные результаты по всем блокам."""
    user_id = update.effective_user.id

    if user_id not in user_sessions or not user_sessions[user_id]["answers"]:
        await update.message.reply_text(
            "Вы ещё не ответили ни на один вопрос. Начните тест командой /test.",
            reply_markup=_get_start_keyboard(),
        )
        return

    session = user_sessions[user_id]
    answers = session["answers"]
    answered = len(answers)

    # Отправляем сводку
    summary = f"📊 Ваши результаты\n\nОтвечено вопросов: {answered} из {TOTAL_QUESTIONS}\n"

    # Средние баллы по категориям
    categories: dict[str, list[int]] = {}
    for q_num, score in answers.items():
        q = get_question_by_number(q_num)
        if q:
            cat = q["category"]
            categories.setdefault(cat, []).append(score)

    for cat, scores in categories.items():
        avg = sum(scores) / len(scores)
        summary += f"📂 {cat}: средний балл {avg:.2f} ({len(scores)} вопр.)\n"

    await update.message.reply_text(summary, reply_markup=_get_start_keyboard())

    # Блок 1: Темперамент (1-12)
    if set(range(1, 13)).issubset(answers.keys()):
        text = "🧠 Темперамент\n" + "\n".join(_analyze_temperament(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 2: Характер (13-25)
    if set(range(13, 26)).issubset(answers.keys()):
        text = "🎭 Характер\n" + "\n".join(_analyze_character(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 3: Ценности (26-37)
    if set(range(26, 38)).issubset(answers.keys()):
        text = "💎 Ценности и убеждения\n" + "\n".join(_analyze_values(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 4: Эмоциональная сфера (38-50)
    if set(range(38, 51)).issubset(answers.keys()):
        text = "❤️ Эмоциональная сфера\n" + "\n".join(_analyze_emotional(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 5: Когнитивные особенности (51-62)
    if set(range(51, 63)).issubset(answers.keys()):
        text = "🧩 Когнитивные особенности\n" + "\n".join(_analyze_cognitive(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 6: Способности (63-74)
    if set(range(63, 75)).issubset(answers.keys()):
        text = "⭐ Способности и одарённость\n" + "\n".join(_analyze_abilities(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 7: Мотивация (75-87)
    if set(range(75, 88)).issubset(answers.keys()):
        text = "🔥 Мотивация и направленность\n" + "\n".join(_analyze_motivation(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())

    # Блок 8: Самосознание (88-100)
    if set(range(88, 101)).issubset(answers.keys()):
        text = "🪞 Самосознание и самооценка\n" + "\n".join(_analyze_self_awareness(answers))
        await update.message.reply_text(text, reply_markup=_get_start_keyboard())


def main():
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("test", test_command))
    app.add_handler(CommandHandler("results", results))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_answer))
    app.run_polling()


if __name__ == "__main__":
    main()
