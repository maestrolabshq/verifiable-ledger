"""Input parsing/validation for /pick. No Telegram or DB dependency."""
import shlex
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

USAGE = (
    "Usage:\n/pick <fixture> <market> <selection> <odds> <stake> <kickoff ISO UTC>\n"
    'Use quotes for values with spaces.\nExample:\n'
    '/pick "Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z'
)
MIN_LEAD = timedelta(minutes=5)
MAX_LEAD = timedelta(days=60)


class PickError(ValueError):
    pass


_LIMITS = {"fixture": 140, "market": 50, "selection": 80}


def _text(value: str, name: str) -> str:
    value = " ".join(value.split())
    limit = _LIMITS.get(name.lower(), 50)
    if not value or len(value) > limit:
        raise PickError(f"{name} must be 1-{limit} characters.")
    if any(ord(c) < 32 for c in value):
        raise PickError(f"{name} contains invalid characters.")
    return value


def _dec(value: str, name: str, low: Decimal, high: Decimal, low_exclusive=False) -> Decimal:
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise PickError(f"{name} must be a number.")
    if not d.is_finite() or d != d.quantize(Decimal("0.01")):
        raise PickError(f"{name} must have at most 2 decimal places.")
    if d < low or d > high or (low_exclusive and d == low):
        raise PickError(f"{name} must be between {low} and {high}.")
    return d.quantize(Decimal("0.01"))


def parse_kickoff(value: str, now: datetime) -> datetime:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise PickError("Kickoff must be ISO 8601, e.g. 2026-12-05T15:00:00Z.")
    if dt.tzinfo is None:
        raise PickError("Kickoff must include a timezone (use Z for UTC).")
    dt = dt.astimezone(timezone.utc).replace(microsecond=0)
    if dt <= now:
        raise PickError("Kickoff is in the past.")
    if dt < now + MIN_LEAD:
        raise PickError(f"Kickoff must be at least {int(MIN_LEAD.total_seconds() // 60)} minutes from now.")
    if dt > now + MAX_LEAD:
        raise PickError("Kickoff is more than 60 days away.")
    return dt


_SMART_QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2018": "'", "\u2019": "'"})


def parse_pick(text: str, now: datetime) -> dict:
    """text = everything after the /pick command."""
    text = text.translate(_SMART_QUOTES)  # phone keyboards auto-curl quotes
    try:
        parts = shlex.split(text)
    except ValueError:
        raise PickError("Unbalanced quotes.\n\n" + USAGE)
    if len(parts) != 6:
        raise PickError(USAGE)
    fixture, market, selection, odds, stake, kickoff = parts
    return {
        "fixture": _text(fixture, "Fixture"),
        "market": _text(market, "Market"),
        "selection": _text(selection, "Selection"),
        "odds": _dec(odds, "Odds", Decimal("1.00"), Decimal("1000"), low_exclusive=True),
        "stake": _dec(stake, "Stake", Decimal("0.00"), Decimal("100"), low_exclusive=True),
        "kickoff": parse_kickoff(kickoff, now),
    }
