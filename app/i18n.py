"""Тексты бота на трёх языках. Язык берётся из выбора в приложении, иначе из языка Telegram."""
LANGS = ("kk", "ru", "en")

def user_lang(row) -> str:
    """row: строка users (или dict) с полями lang и language_code."""
    keys = row.keys() if hasattr(row, "keys") else ()
    chosen = row["lang"] if "lang" in keys else None
    if chosen in LANGS:
        return chosen
    return code_lang(row["language_code"] if "language_code" in keys else None)

def code_lang(code) -> str:
    code = (code or "").lower()[:2]
    if code == "kk":
        return "kk"
    if not code or code in ("ru", "uk", "be", "uz", "ky", "tg", "az", "hy", "ka"):
        return "ru"
    return "en"

TEXTS = {
    "joined": {"ru": "🎄 {who} вступает в группу «{name}»", "kk": "🎄 {who} «{name}» тобына қосылды", "en": "🎄 {who} joined “{name}”"},
    "deleted": {"ru": "Группа «{name}» удалена организатором", "kk": "«{name}» тобын ұйымдастырушы жойды",
                "en": "The organizer deleted the group “{name}”"},
    "deleted_drawn": {"ru": "Группа «{name}» удалена организатором. Обмен подарками и чаты этой группы больше недоступны.",
                      "kk": "«{name}» тобын ұйымдастырушы жойды. Бұл топтың сыйлық алмасуы мен чаттары енді қолжетімсіз.",
                      "en": "The organizer deleted the group “{name}”. Its gift exchange and chats are no longer available."},
    "cancelled": {"ru": "Группа «{name}» отменена организатором", "kk": "«{name}» тобын ұйымдастырушы тоқтатты",
                  "en": "The organizer cancelled the group “{name}”"},
    "rebalanced": {"ru": "«{name}»: состав группы изменился, и часть ваших настроек «не ставить в пару» снята, чтобы жеребьёвка оставалась возможной.",
                   "kk": "«{name}»: топ құрамы өзгерді, жеребе мүмкін болып қалуы үшін «жұптастырмау» баптауларыңыздың бір бөлігі алынды.",
                   "en": "“{name}”: the group changed, so some of your “don't pair” settings were removed to keep the draw possible."},
    "removed": {"ru": "Вас убрали из группы «{name}»", "kk": "Сізді «{name}» тобынан шығарды", "en": "You were removed from “{name}”"},
    "drawn": {"ru": "🎄 «{name}»: жеребьёвка прошла! Откройте приложение и узнайте, кому дарите подарок.",
              "kk": "🎄 «{name}»: жеребе тартылды! Қолданбаны ашып, кімге сыйлық беретініңізді біліңіз.",
              "en": "🎄 “{name}”: the draw is done! Open the app to see who you're giving a gift to."},
    "from_santa": {"ru": "✉️ «{name}»: новое сообщение от Qūpia Santa", "kk": "✉️ «{name}»: Qūpia Santa-дан жаңа хабарлама",
                   "en": "✉️ “{name}”: new message from your Qūpia Santa"},
    "recipient_replied": {"ru": "✉️ «{name}»: ваш получатель ответил Санте", "kk": "✉️ «{name}»: сыйлық алушыңыз Сантаға жауап берді",
                          "en": "✉️ “{name}”: your recipient replied to Santa"},
    "all_received": {"ru": "🎉 «{name}»: все получили подарки! Загляните в приложение: можно раскрыть Сант.",
                     "kk": "🎉 «{name}»: барлығы сыйлықтарын алды! Қолданбаға кіріңіз: Санталарды ашуға болады.",
                     "en": "🎉 “{name}”: everyone got their gifts! Open the app to reveal the Santas."},
    "santa_ready": {"ru": "🎁 «{name}»: ваш Тайный Санта готов раскрыться. Загляните в приложение.",
                    "kk": "🎁 «{name}»: Құпия Сантаңыз өзін ашуға дайын. Қолданбаға кіріңіз.",
                    "en": "🎁 “{name}”: your Secret Santa is ready to reveal themselves. Open the app."},
    "group_message": {"ru": "💬 «{name}»: новое сообщение в общем чате", "kk": "💬 «{name}»: ортақ чатта жаңа хабарлама",
                      "en": "💬 “{name}”: new message in the group chat"},
    "recipient_changed": {"ru": "«{name}»: участник удалил аккаунт, у вас изменился получатель подарка. Откройте приложение.",
                          "kk": "«{name}»: бір қатысушы аккаунтын жойды, сыйлық алушыңыз өзгерді. Қолданбаны ашыңыз.",
                          "en": "“{name}”: a member deleted their account, so your gift recipient changed. Open the app."},
    "redraw": {"ru": "«{name}»: участник удалил аккаунт, пары нужно распределить заново. Проверьте приложение.",
               "kk": "«{name}»: бір қатысушы аккаунтын жойды, жұптарды қайта бөлу керек. Қолданбаны тексеріңіз.",
               "en": "“{name}”: a member deleted their account, so pairs have to be redistributed. Check the app."},
    "auto_draw_failed": {"ru": "«{name}»: автожеребьёвка не прошла. {error}", "kk": "«{name}»: автоматты жеребе өтпеді. {error}",
                         "en": "“{name}”: the automatic draw failed. {error}"},
    "reminder_0": {"ru": "⏰ «{name}»: вручение подарков сегодня!", "kk": "⏰ «{name}»: сыйлық тапсыру бүгін!", "en": "⏰ “{name}”: gift exchange is today!"},
    "reminder_1": {"ru": "⏰ «{name}»: вручение подарков завтра!", "kk": "⏰ «{name}»: сыйлық тапсыру ертең!", "en": "⏰ “{name}”: gift exchange is tomorrow!"},
    "reminder_3": {"ru": "⏰ «{name}»: вручение подарков через 3 дня!", "kk": "⏰ «{name}»: сыйлық тапсыруға 3 күн қалды!",
                   "en": "⏰ “{name}”: gift exchange is in 3 days!"},
    "start": {"ru": "Хо-хо-хо! Готовы к обмену подарками?", "kk": "Хо-хо-хо! Сыйлық алмасуға дайынсыз ба?", "en": "Ho-ho-ho! Ready to swap gifts?"},
    "open_app": {"ru": "🎄 Открыть Qūpia Santa", "kk": "🎄 Qūpia Santa ашу", "en": "🎄 Open Qūpia Santa"},
    # ошибки жеребьёвки: уходят и в уведомление организатору
    "Нужно минимум 3 участника": {"ru": "Нужно минимум 3 участника", "kk": "Кемінде 3 қатысушы керек", "en": "At least 3 members are needed"},
    "С такими исключениями жеребьёвка невозможна. Уберите часть исключений или добавьте участников.": {
        "ru": "С такими исключениями жеребьёвка невозможна. Уберите часть исключений или добавьте участников.",
        "kk": "Мұндай шектеулермен жеребе мүмкін емес. Шектеулердің бір бөлігін алып тастаңыз немесе қатысушы қосыңыз.",
        "en": "The draw is impossible with these exclusions. Remove some of them or add more members."},
}

def text(key: str, lang: str, **kw) -> str:
    entry = TEXTS.get(key)
    if not entry:
        return key.format(**kw) if kw else key
    return entry.get(lang, entry["ru"]).format(**{k: TEXTS.get(v, {}).get(lang, v) if isinstance(v, str) and v in TEXTS else v
                                                 for k, v in kw.items()})
