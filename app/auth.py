import hashlib, hmac, json, time
from urllib.parse import parse_qsl

def verify_init_data(init_data: str, token: str, max_age=86400):
    data = dict(parse_qsl(init_data, keep_blank_values=True))
    got = data.pop("hash", "")
    check = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    want = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    if not token or not hmac.compare_digest(got, want):
        return None
    if time.time() - int(data.get("auth_date", 0)) > max_age:
        return None
    return json.loads(data["user"])
