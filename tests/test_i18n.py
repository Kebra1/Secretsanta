import subprocess, sys
from pathlib import Path
from app.i18n import TEXTS, code_lang, text, user_lang

ROOT = Path(__file__).resolve().parent.parent

def test_every_screen_string_is_translated():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_i18n.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout

def test_dictionary_file_is_fresh():
    import importlib.util, json, re
    spec = importlib.util.spec_from_file_location("translations", ROOT / "tools" / "translations.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    built = (ROOT / "static" / "i18n-dict.js").read_text(encoding="utf-8")
    data = json.loads(re.search(r"const DICT = (\{.*\});", built, re.S).group(1))
    assert data["kk"] == {ru: kk for ru, kk, _ in mod.T}, "запустите python tools/build_i18n.py"

def test_bot_texts_in_three_languages():
    for key, entry in TEXTS.items():
        assert set(entry) == {"kk", "ru", "en"}, key
    assert text("reminder_1", "kk", name="Офис") == "⏰ «Офис»: сыйлық тапсыру ертең!"
    assert "automatic draw failed" in text("auto_draw_failed", "en", name="X", error="Нужно минимум 3 участника")
    assert "At least 3" in text("auto_draw_failed", "en", name="X", error="Нужно минимум 3 участника")
    assert code_lang("kk") == "kk" and code_lang("ru-RU") == "ru" and code_lang("de") == "en" and code_lang(None) == "ru"
    assert user_lang({"lang": None, "language_code": "kk"}) == "kk" and user_lang({"lang": "en", "language_code": "kk"}) == "en"
