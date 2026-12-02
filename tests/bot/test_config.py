from pathlib import Path

from dnd_creator.bot.config import BotConfig, load_config
from dnd_creator.domain.result import Err, Ok

SENTINEL = "123456:SENTINEL-config-token"


def _env(**overrides: str) -> dict[str, str]:
    env = {"TELEGRAM_BOT_TOKEN": SENTINEL, "DND_DATA_DIR": "/data", "SESSION_RETENTION_DAYS": "90"}
    env.update(overrides)
    return {k: v for k, v in env.items() if v != "<unset>"}


def test_loads_all_variables() -> None:
    assert load_config(_env()) == Ok(BotConfig(SENTINEL, Path("/data"), 90))


def test_missing_variable_is_named() -> None:
    for name in ("TELEGRAM_BOT_TOKEN", "DND_DATA_DIR", "SESSION_RETENTION_DAYS"):
        match load_config(_env(**{name: "<unset>"})):
            case Err(error):
                assert name in error
            case other:
                raise AssertionError(other)


def test_invalid_values_are_named_without_echoing_the_token() -> None:
    cases = {
        "TELEGRAM_BOT_TOKEN": ("no-colon-SENTINEL", "12 3:SENTINEL", ""),
        "DND_DATA_DIR": ("",),
        "SESSION_RETENTION_DAYS": ("0", "-1", "ten", "1.5", ""),
    }
    for name, values in cases.items():
        for value in values:
            match load_config(_env(**{name: value})):
                case Err(error):
                    assert name in error
                    assert "SENTINEL" not in error
                case other:
                    raise AssertionError((name, value, other))


def test_token_excluded_from_repr_and_str() -> None:
    match load_config(_env()):
        case Ok(config):
            assert SENTINEL not in repr(config)
            assert SENTINEL not in str(config)
            assert config.token == SENTINEL
        case other:
            raise AssertionError(other)
