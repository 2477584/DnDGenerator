from dnd_creator.domain.model import OrderType
from dnd_creator.generation.planner import PLACEMENT_PARENT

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
    "Это канон — генератор держится его. Только если вы оставите пожелание к месту, которое с ним расходится, "
    "в этом месте пожелание будет сильнее."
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


PLACE_LABELS: dict[OrderType, str] = {
    OrderType.WORLD_MAP: "Карта мира",
    OrderType.REGION: "Регион",
    OrderType.LOCATION: "Локация",
    OrderType.SUB_LOCATION: "Подлокация",
    OrderType.QUEST: "Квест",
}

BTN_DEPTH_AUTO = "На откуп"
BTN_DEPTH_ALL = "Всё"
BTN_DEPTH_MAIN = "Основные линии"
BTN_DEPTH_NOTHING = "Ничего"
BTN_REST_AUTO = "Дальше на откуп"
BTN_NO_WISH = "Без пожеланий"
BTN_KEEP_WISH = "Оставить пожелание"
BTN_CHANGE_WISH = "Изменить"

REFINE_INTRO = "Объём понятен. Теперь пройдём по местам сверху вниз — решите, что проработать вместе."
DEPTH_HINT = (
    "Что спросить у вас по этому месту до генерации? «Всё» — откроет и места внутри него, "
    "«Основные линии» или «Ничего» — только это место, «На откуп» — решит генератор."
)
WISH_QUESTION = "Напишите пожелание к этому месту или нажмите «Без пожеланий»."
CANON_CHECK_FAILED = "Не удалось сверить пожелание с правилами мира — пожелание сохранено как есть."
PLAN_CONFLICT = "Ответы об объёме противоречат друг другу, поправьте их:"
STUB_CANON_MARKER = "!канон"
STUB_CANON_CONFLICT = "Пожелание помечено как противоречащее правилам мира."


def _preview(text: str) -> str:
    return text if len(text) <= SAVED_PREVIEW_LIMIT else text[: SAVED_PREVIEW_LIMIT - 1] + "…"


def place_name(part_type: OrderType, number: str) -> str:
    label = PLACE_LABELS[part_type]
    return label if part_type is OrderType.WORLD_MAP else f"{label} {number}"


def depth_question(name: str) -> str:
    return f"{name}.\n{DEPTH_HINT}"


def wish_question(name: str, entered: str | None) -> str:
    base = f"{name}. {WISH_QUESTION}"
    return base if entered is None else f"{base}\nВы написали: {_preview(entered)}"


def canon_warning(name: str, entered: str, conflict: str) -> str:
    return (
        f"{name}. Пожелание расходится с правилами мира: {_preview(conflict)}\n"
        f"Ваше пожелание: {_preview(entered)}\n"
        "Если оставить, в этом месте пожелание будет сильнее правил мира. Оставить его или изменить?"
    )


PLAN_CONFLICT_COMBAT = "Бои есть, а существ в бестиарии — ноль: врагам неоткуда взяться."
PLAN_CONFLICT_BESTIARY = "Существа в бестиарии есть, а боёв и мест, где их встретить, нет."
PLAN_CONFLICT_OTHER = "Ответы об объёме не сходятся между собой."

PART_NAMES_NOMINATIVE: dict[OrderType, str] = {
    OrderType.WORLD_MAP: "карты мира",
    OrderType.REGION: "регионы",
    OrderType.LOCATION: "локации",
    OrderType.SUB_LOCATION: "подлокации",
    OrderType.QUEST: "квесты",
    OrderType.CHARACTER: "персонажи",
    OrderType.COMBAT: "бои",
    OrderType.BESTIARY: "существа в бестиарии",
    OrderType.ITEM: "предметы",
    OrderType.EVENT: "события",
}

PART_NAMES_GENITIVE: dict[OrderType, str] = {**PART_NAMES, OrderType.WORLD_MAP: "карт мира"}


def needs_parent(child: OrderType, parent: OrderType) -> str:
    return (
        f"Заказаны {PART_NAMES_NOMINATIVE[child]}, а {PART_NAMES_GENITIVE[parent]} — ноль: "
        f"их негде разместить."
    )


def volume_too_large(limit: int) -> str:
    return f"Слишком много: не больше {limit} частей одного вида. Введите число от 0 до {limit}."


PLANNER_WORDING: dict[str, str] = {
    **{
        f"{child} needs {parent}, but {parent} is ordered 0": needs_parent(child, parent)
        for child, parent in PLACEMENT_PARENT.items()
    },
    "combat needs bestiary enemies, but bestiary is ordered 0": PLAN_CONFLICT_COMBAT,
    "bestiary needs a combat or a location to be encountered in, but none is ordered": PLAN_CONFLICT_BESTIARY,
}


def plan_conflict(errors: list[str]) -> str:
    shown = (PLANNER_WORDING.get(error, PLAN_CONFLICT_OTHER) for error in errors[:20])
    return "\n".join((PLAN_CONFLICT, *(f"— {line}" for line in shown)))


PART_WORLD_MAP = "Карта мира"
PART_QUEST = "Квест"
PART_CHARACTER = "Персонаж"
PART_COMBAT = "Бой"
BTN_DELIVER_AS_IS = "Выдать как есть"
BTN_RETRY_RENDER = "Собрать документ ещё раз"
BTN_NEXT_PAGE = "Дальше"
BTN_PREV_PAGE = "Назад"
REVIEW_INTRO = "Приключение собрано, но у критика есть замечания. Можно поправить их до выдачи:"
KIND_CONSISTENCY = "противоречие"
KIND_QUALITY = "качество"
FROZEN_FINDING = "заморожено"
FROZEN_FINDINGS_NOTE = "Места с пометкой «заморожено» исправить нельзя — замечания к ним будут помечены в документе."
CORRECTION_STARTED = "Исправляю… Пришлю результат, как только он будет готов."
CORRECTING = "Исправление уже идёт — пришлю результат, как только он будет готов."
CORRECTION_FAILED = "Не получилось исправить это место. Попытка потрачена, приключение осталось прежним."
CORRECTION_REFUSED = "Это место сейчас нельзя исправить. Попытка не потрачена."
CORRECTION_FROZEN = "Это место вы заморозили — его нельзя переделать. Попытка не потрачена."


def correction_frozen_conflict(place: str) -> str:
    return (
        f"Это исправление изменило бы замороженное вами место «{_cut(place, PART_NAME_LIMIT)}» — "
        "поэтому оно не применено. Попытка потрачена, приключение осталось прежним. "
        "Если разморозить это место, такое исправление станет возможным."
    )


CORRECTION_RECOVERED = (
    "Исправление прервалось из-за перезапуска бота. Попытка потрачена, приключение осталось прежним."
)
RENDER_FAILED = "Не получилось собрать документ. Приключение сохранено — можно попробовать собрать документ ещё раз."
FINDING_PREVIEW_LIMIT = 250
PART_NAME_LIMIT = 60


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def fix_label(number: int) -> str:
    return f"Исправить {number}"


def review_line(number: int, consistency: bool, name: str, text: str, frozen: bool) -> str:
    kind = KIND_CONSISTENCY if consistency else KIND_QUALITY
    line = f"{number}. [{kind}] {_cut(name, PART_NAME_LIMIT)}: {_cut(text, FINDING_PREVIEW_LIMIT)}"
    return f"{line} [{FROZEN_FINDING}]" if frozen else line


def review(lines: list[str], any_frozen: bool, page: int, pages: int, attempts_left: int) -> str:
    parts = [REVIEW_INTRO, *lines]
    if any_frozen:
        parts.append(FROZEN_FINDINGS_NOTE)
    if pages > 1:
        parts.append(f"Страница {page} из {pages}")
    parts.append(f"Осталось попыток на поправку: {attempts_left}")
    parts.append("Не исправленные замечания будут помечены в документе.")
    return "\n".join(parts)
