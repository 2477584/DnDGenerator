from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, getcontext
from pathlib import Path

from aiogram.utils.token import TokenValidationError, validate_token

from dnd_creator.domain.result import Err, Ok, Result
from dnd_creator.generation import DEFAULT_MAX_REPEATS, ExecutionPolicy, PriceTable

TOKEN = "TELEGRAM_BOT_TOKEN"
DATA_DIR = "DND_DATA_DIR"
RETENTION_DAYS = "SESSION_RETENTION_DAYS"
CRITIC_ENABLED = "DND_CRITIC_ENABLED"
MAX_REPEATS = "DND_MAX_REPEATS"
MASTER_ATTEMPTS = "DND_MASTER_ATTEMPTS"
PRICE_PART_CALL = "DND_PRICE_PART_CALL"
PRICE_IMAGE_CALL = "DND_PRICE_IMAGE_CALL"
PRICE_CHECK_CALL = "DND_PRICE_CHECK_CALL"
PRICE_ROUNDING_STEP = "DND_PRICE_ROUNDING_STEP"
PRICE_MARKUP = "DND_PRICE_MARKUP"

DEFAULT_MASTER_ATTEMPTS = 3
DEFAULT_POLICY = ExecutionPolicy(critic_enabled=True, max_repeats=DEFAULT_MAX_REPEATS, master_attempts=DEFAULT_MASTER_ATTEMPTS)
DEFAULT_PRICES = PriceTable(
    part_call=Decimal(0), image_call=Decimal(0), check_call=Decimal(0), rounding_step=Decimal(1), markup=Decimal(0),
)


@dataclass(frozen=True, slots=True)
class BotConfig:
    token: str = field(repr=False)
    data_dir: Path
    retention_days: int
    policy: ExecutionPolicy = DEFAULT_POLICY
    prices: PriceTable = DEFAULT_PRICES


def _flag(text: str) -> bool | None:
    return {"true": True, "false": False}.get(text)


def _count(text: str) -> int | None:
    if not text.isdecimal():
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _amount(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0:
        return None
    context = getcontext()
    in_range = value.is_zero() or context.Emin <= value.adjusted() <= context.Emax
    return value if in_range else None


def _positive_amount(text: str) -> Decimal | None:
    value = _amount(text)
    return value if value is not None and value > 0 else None


def _optional[T](
    env: Mapping[str, str], name: str, parse: Callable[[str], T | None], default: T, expected: str, errors: list[str],
) -> T:
    if name not in env:
        return default
    value = parse(env[name])
    if value is None:
        errors.append(f"{name} must be {expected}")
        return default
    return value


def load_config(env: Mapping[str, str]) -> Result[BotConfig, str]:
    missing = [name for name in (TOKEN, DATA_DIR, RETENTION_DAYS) if not env.get(name)]
    if missing:
        return Err(f"required environment variable not set: {', '.join(missing)}")
    token = env[TOKEN]
    try:
        validate_token(token)
    except TokenValidationError:
        return Err(f"{TOKEN} is not a valid bot token (expected <digits>:<secret>)")
    days = _count(env[RETENTION_DAYS])
    if days is None or days < 1:
        return Err(f"{RETENTION_DAYS} must be a positive whole number of days")
    errors: list[str] = []
    count = "a whole number of zero or more"
    amount = "a non-negative decimal number"
    policy = ExecutionPolicy(
        critic_enabled=_optional(env, CRITIC_ENABLED, _flag, DEFAULT_POLICY.critic_enabled, "true or false", errors),
        max_repeats=_optional(env, MAX_REPEATS, _count, DEFAULT_POLICY.max_repeats, count, errors),
        master_attempts=_optional(env, MASTER_ATTEMPTS, _count, DEFAULT_POLICY.master_attempts, count, errors),
    )
    prices = PriceTable(
        part_call=_optional(env, PRICE_PART_CALL, _amount, DEFAULT_PRICES.part_call, amount, errors),
        image_call=_optional(env, PRICE_IMAGE_CALL, _amount, DEFAULT_PRICES.image_call, amount, errors),
        check_call=_optional(env, PRICE_CHECK_CALL, _amount, DEFAULT_PRICES.check_call, amount, errors),
        rounding_step=_optional(
            env, PRICE_ROUNDING_STEP, _positive_amount, DEFAULT_PRICES.rounding_step, "a positive decimal number", errors,
        ),
        markup=_optional(env, PRICE_MARKUP, _amount, DEFAULT_PRICES.markup, amount, errors),
    )
    if errors:
        return Err("; ".join(errors))
    return Ok(BotConfig(token, Path(env[DATA_DIR]), days, policy, prices))
