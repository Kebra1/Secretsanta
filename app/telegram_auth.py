"""Проверка Telegram Mini App initData:
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app"""
import hashlib, hmac, json, os, re, time
from urllib.parse import parse_qsl

FUTURE_SKEW = 60

class InvalidInitData(ValueError):
    def __init__(self, reason, expired=False):
        super().__init__(reason)
        self.expired = expired

def max_age() -> int:
    return int(os.getenv("TELEGRAM_AUTH_MAX_AGE") or 900)

def verify_init_data(init_data: str, token: str, age_limit: int | None = None) -> dict:
    if not token:
        raise InvalidInitData("no bot token")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise InvalidInitData("malformed query")
    data = dict(pairs)
    if len(data) != len(pairs):
        raise InvalidInitData("duplicate parameters")
    got = data.pop("hash", "")
    if not re.fullmatch(r"[0-9a-f]{64}", got):
        raise InvalidInitData("bad hash")
    check = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(got, hmac.new(key, check.encode(), hashlib.sha256).hexdigest()):
        raise InvalidInitData("signature mismatch")
    stamp = data.get("auth_date", "")
    if not re.fullmatch(r"\d{1,12}", stamp):
        raise InvalidInitData("bad auth_date")
    passed = time.time() - int(stamp)
    if passed > (max_age() if age_limit is None else age_limit):
        raise InvalidInitData("expired", expired=True)
    if passed < -FUTURE_SKEW:
        raise InvalidInitData("auth_date in the future")
    try:
        user = json.loads(data["user"])
    except (KeyError, ValueError):
        raise InvalidInitData("bad user")
    if not isinstance(user, dict) or type(user.get("id")) is not int or not 0 < user["id"] < 2**63:
        raise InvalidInitData("bad user id")
    if not isinstance(user.get("first_name"), str) or not user["first_name"]:
        raise InvalidInitData("bad first_name")
    return user
