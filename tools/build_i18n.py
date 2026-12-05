"""Собирает static/i18n-dict.js из tools/translations.py и проверяет, что переведены все строки интерфейса.
Запуск: python tools/build_i18n.py   (проверка без записи: python tools/build_i18n.py --check)"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from translations import T  # noqa: E402

SCRIPTS = ["auth.js", "app.js", "wishlist.js", "datepicker.js", "keyboard.js"]
CYR = re.compile("[А-Яа-яЁё]")

def ui_keys() -> list[str]:
    keys: list[str] = []
    add = lambda k: k not in keys and keys.append(k)
    for name in SCRIPTS:
        s = (ROOT / "static" / name).read_text(encoding="utf-8")
        for m in re.finditer(r"tr\(\s*'((?:[^'\\]|\\.)*)'", s):
            add(m.group(1))
        for m in re.finditer(r"tr\([^'\n]*\? '([^']*)' : '([^']*)'", s):
            add(m.group(1)); add(m.group(2))
        for const in ("STATUS", "WHERE", "TABS", "GUIDE"):  # переводятся при выводе
            m = re.search(rf"const {const} = (\{{.*?\}}|\[.*?\]\]);", s, re.S)
            if m:
                for v in re.findall(r"'([^']*)'", m.group(1)):
                    if CYR.search(v):
                        add(v)
    return keys

def server_keys() -> list[str]:
    """Сообщения сервера: клиент переводит их сам. Числа в них заменяются на {0}, {1}…"""
    keys = []
    for f in sorted((ROOT / "app").glob("*.py")):
        s = f.read_text(encoding="utf-8")
        for m in re.finditer(r'HTTPException\(\s*\d+,\s*(f?)"([^"]*)"', s):
            text = m.group(2)
            if m.group(1):
                n = iter(range(10))
                text = re.sub(r"\{[^}]+\}", lambda _: "{%d}" % next(n), text)
            keys.append(text)
        keys += re.findall(r'DrawImpossible\("([^"]*)"\)', s)
    return keys

def main():
    table = {ru: (kk, en) for ru, kk, en in T}
    missing = [k for k in ui_keys() + server_keys() if k not in table]
    for ru, kk, en in T:  # подстановки должны совпадать во всех языках
        want = sorted(re.findall(r"\{\w+\}", ru))
        for other in (kk, en):
            if sorted(re.findall(r"\{\w+\}", other)) != want:
                missing.append(f"плейсхолдеры не совпадают: {ru!r} → {other!r}")
    if missing:
        print("Нет перевода:\n  " + "\n  ".join(missing))
        sys.exit(1)
    if "--check" in sys.argv:
        return
    dic = {"kk": {ru: kk for ru, kk, _ in T}, "en": {ru: en for ru, _, en in T}}
    out = ("// Сгенерировано tools/build_i18n.py из tools/translations.py — правьте переводы там.\n"
           f"const DICT = {json.dumps(dic, ensure_ascii=False, indent=0)};\n")
    (ROOT / "static" / "i18n-dict.js").write_text(out, encoding="utf-8")
    print(f"i18n-dict.js: {len(T)} строк × 2 языка")

if __name__ == "__main__":
    main()
