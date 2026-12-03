from decimal import Decimal
from pathlib import Path

from dnd_creator.bot.config import BotConfig, load_config
from dnd_creator.domain.result import Err, Ok
from dnd_creator.generation import DEFAULT_MAX_REPEATS, ExecutionPolicy, PriceTable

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


def test_untouched_configuration_gives_default_policy_and_free_prices() -> None:
    match load_config(_env()):
        case Ok(config):
            assert config.policy == ExecutionPolicy(critic_enabled=True, max_repeats=DEFAULT_MAX_REPEATS, master_attempts=3)
            assert config.prices == PriceTable(Decimal(0), Decimal(0), Decimal(0), Decimal(1), Decimal(0))
        case other:
            raise AssertionError(other)


def test_policy_and_prices_overridable_by_environment() -> None:
    env = _env(
        DND_CRITIC_ENABLED="false", DND_MAX_REPEATS="0", DND_MASTER_ATTEMPTS="1",
        DND_PRICE_PART_CALL="0.5", DND_PRICE_IMAGE_CALL="2", DND_PRICE_CHECK_CALL="0.1",
        DND_PRICE_ROUNDING_STEP="10", DND_PRICE_MARKUP="0.3",
    )
    match load_config(env):
        case Ok(config):
            assert config.policy == ExecutionPolicy(critic_enabled=False, max_repeats=0, master_attempts=1)
            assert config.prices == PriceTable(
                Decimal("0.5"), Decimal("2"), Decimal("0.1"), Decimal("10"), Decimal("0.3"),
            )
        case other:
            raise AssertionError(other)


def test_invalid_policy_and_price_values_are_named() -> None:
    huge_int = "9" * 5000
    cases = {
        "SESSION_RETENTION_DAYS": (huge_int, "0"),
        "DND_CRITIC_ENABLED": ("yes", "1", "", "True"),
        "DND_MAX_REPEATS": ("-1", "two", "1.5", "", huge_int),
        "DND_MASTER_ATTEMPTS": ("-1", "x", "", huge_int),
        "DND_PRICE_PART_CALL": ("-0.1", "NaN", "Infinity", "abc", ""),
        "DND_PRICE_IMAGE_CALL": ("-1", "sNaN"),
        "DND_PRICE_CHECK_CALL": ("-1", "1e999999999", "-1e-999999999"),
        "DND_PRICE_MARKUP": ("-0.5", "inf"),
        "DND_PRICE_ROUNDING_STEP": ("0", "-1", "NaN", "", "1e-999999999"),
    }
    for name, values in cases.items():
        for value in values:
            match load_config(_env(**{name: value})):
                case Err(error):
                    assert name in error, (name, value, error)
                case other:
                    raise AssertionError((name, value, other))
