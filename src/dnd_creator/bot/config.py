from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from aiogram.utils.token import TokenValidationError, validate_token

from dnd_creator.domain.result import Err, Ok, Result

TOKEN = "TELEGRAM_BOT_TOKEN"
DATA_DIR = "DND_DATA_DIR"
RETENTION_DAYS = "SESSION_RETENTION_DAYS"


@dataclass(frozen=True, slots=True)
class BotConfig:
    token: str = field(repr=False)
    data_dir: Path
    retention_days: int


def load_config(env: Mapping[str, str]) -> Result[BotConfig, str]:
    missing = [name for name in (TOKEN, DATA_DIR, RETENTION_DAYS) if not env.get(name)]
    if missing:
        return Err(f"required environment variable not set: {', '.join(missing)}")
    token = env[TOKEN]
    try:
        validate_token(token)
    except TokenValidationError:
        return Err(f"{TOKEN} is not a valid bot token (expected <digits>:<secret>)")
    days = env[RETENTION_DAYS]
    if not days.isdecimal() or int(days) < 1:
        return Err(f"{RETENTION_DAYS} must be a positive whole number of days")
    return Ok(BotConfig(token, Path(env[DATA_DIR]), int(days)))
