from dnd_creator.domain.model import OrderType

PART_NAMES: dict[OrderType, str] = {
    OrderType.REGION: "регионов",
    OrderType.LOCATION: "локаций",
    OrderType.SUB_LOCATION: "подлокаций",
    OrderType.QUEST: "квестов",
    OrderType.CHARACTER: "персонажей",
    OrderType.COMBAT: "боёв",
    OrderType.BESTIARY: "существ в бестиарии",
    OrderType.ITEM: "предметов",
    OrderType.EVENT: "событий",
}

WORLD_RULES_QUESTION = (
    "Опишите общие правила мира: жанр, тон, законы мира. "
    "Это канон — генератор не будет ему противоречить."
)
INVALID_WORLD_RULES = "Нужен текст с правилами мира — пустой ответ не подходит."
INVALID_VOLUME = (
    "Нужно целое число от 0 и больше, либо кнопка «На усмотрение генератора» или «Не нужно»."
)
NOTHING_TO_KEEP = "Сохранённого ответа на этот вопрос нет — ответьте заново."

BTN_AUTO = "На усмотрение генератора"
BTN_NONE = "Не нужно"
BTN_GO = "Да, запускать"
BTN_EDIT = "Изменить"
BTN_CANCEL_YES = "Да, удалить"
BTN_CANCEL_NO = "Нет, оставить"

DEMO_LABEL = "тестовый запуск без моделей, бесплатно"
STALE_BUTTON = "Эта кнопка устарела. Ответьте на последнее сообщение."
ESTIMATE_FAILED = "Не получилось оценить стоимость. Напишите что-нибудь, чтобы попробовать ещё раз."
QUOTE_CHANGED = "Условия запуска изменились — вот новая оценка."
GENERATION_FAILED = "Не получилось собрать приключение. Можно попробовать ещё раз или изменить ответы."
STORE_FAILED = "Не удалось прочитать или сохранить ваш опрос. Попробуйте чуть позже."
GENERATING = "Приключение уже собирается — пришлю документ, как только он будет готов."
RECOVERED = "Сборка приключения прервалась из-за перезапуска бота. Запустить заново?"
CANCEL_CONFIRM = "Удалить сохранённый опрос и начать с нуля?"
CANCEL_NOT_NOW = "Сейчас удалить нельзя: приключение собирается или ждёт отправки."
CANCELLED = "Опрос удалён. Напишите /start, чтобы начать заново."
CANCEL_KEPT = "Хорошо, всё сохранено."
NO_SESSION = "Напишите /start, чтобы начать."
GENERATION_STARTED = "Генерация началась — пришлю документ, как только он будет готов."
UNKNOWN_COMMAND = "Такой команды нет. Доступны /start и /cancel."
STUB_AMOUNT = "оценка недоступна: модели не подключены"
KEEP_LABEL_LIMIT = 40
SAVED_PREVIEW_LIMIT = 1000
DOCUMENT_FILENAME = "adventure.html"


def keep_label(saved: str) -> str:
    shown = saved if len(saved) <= KEEP_LABEL_LIMIT else saved[: KEEP_LABEL_LIMIT - 1] + "…"
    return f"Оставить: {shown}"


def volume_question(part_type: OrderType) -> str:
    return f"Сколько {PART_NAMES[part_type]} должно быть в приключении?"


def question(part_type: OrderType | None, saved: str | None) -> str:
    base = WORLD_RULES_QUESTION if part_type is None else volume_question(part_type)
    if saved is None:
        return base
    shown = saved if len(saved) <= SAVED_PREVIEW_LIMIT else saved[: SAVED_PREVIEW_LIMIT - 1] + "…"
    return f"{base}\nСейчас: {shown}"


def volume_text(count: int | None) -> str:
    match count:
        case None:
            return BTN_AUTO
        case 0:
            return BTN_NONE
        case _:
            return str(count)


def quote(amount_text: str, demo: bool) -> str:
    suffix = f" ({DEMO_LABEL})" if demo else ""
    return f"Опрос готов. Стоимость генерации: {amount_text}{suffix}. Запускать?"
