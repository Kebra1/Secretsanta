// Языки интерфейса: қазақша, русский, English. Ключ перевода — русский текст, он же запасной вариант.
// Словари лежат в i18n-dict.js (собирается из tools/translations.py).
const LANGS = [['kk', 'ҚАЗ', 'Қазақша'], ['ru', 'РУС', 'Русский'], ['en', 'ENG', 'English']];
const LOCALES = {kk: 'kk-KZ', ru: 'ru-RU', en: 'en-GB'};
const WEEK = {ru: ['пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс'], kk: ['дс', 'сс', 'ср', 'бс', 'жм', 'сб', 'жс'], en: ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']};
function codeLang(code) {  // как на сервере (app/i18n.py)
  const c = String(code || '').toLowerCase().slice(0, 2);
  return c === 'kk' ? 'kk' : !c || ['ru', 'uk', 'be', 'uz', 'ky', 'tg', 'az', 'hy', 'ka'].includes(c) ? 'ru' : 'en';
}
const savedLang = () => { try { const l = localStorage.getItem('lang'); return LOCALES[l] ? l : '' } catch { return '' } };
let lang = savedLang() || codeLang(window.Telegram?.WebApp?.initDataUnsafe?.user?.language_code || navigator.language);
const LOC = () => LOCALES[lang];
const NUM_LOC = () => lang === 'en' ? 'en-GB' : 'ru-RU';  // в Казахстане разряды отделяют пробелом

// даты по-казахски собираем сами: во встроенных браузерах Telegram казахских названий месяцев может не быть
const KK_MONTHS = ['қаңтар', 'ақпан', 'наурыз', 'сәуір', 'мамыр', 'маусым', 'шілде', 'тамыз', 'қыркүйек', 'қазан', 'қараша', 'желтоқсан'];
const KK_DAYS = ['жексенбі', 'дүйсенбі', 'сейсенбі', 'сәрсенбі', 'бейсенбі', 'жұма', 'сенбі'];
function dateText(iso, o = {day: 'numeric', month: 'long', year: 'numeric'}) {  // iso: ГГГГ-ММ-ДД
  const d = new Date(iso + 'T00:00:00Z');
  if (lang !== 'kk') return d.toLocaleDateString(LOC(), {timeZone: 'UTC', ...o}).replace(/ г\.$/, '');
  const m = KK_MONTHS[d.getUTCMonth()], y = d.getUTCFullYear();
  if (!o.day) return `${m} ${y}`;
  return (o.weekday ? KK_DAYS[d.getUTCDay()] + ', ' : '') + `${d.getUTCDate()} ${m}` + (o.year ? ` ${y}` : '');
}
function setLang(next, remember = true) {
  if (!LOCALES[next]) return;
  lang = next; document.documentElement.lang = next;
  if (remember) try { localStorage.setItem('lang', next) } catch {}
}
setLang(lang, false);

// перевод: tr('До вручения {n} {days}', {n, days}). Числа в сообщениях сервера ищутся как {0}, {1}
function tr(text, vars) {
  let out = text;
  const dict = lang !== 'ru' && typeof DICT !== 'undefined' ? DICT[lang] : null;
  if (dict && text) {
    if (dict[text]) out = dict[text];
    else {
      const nums = [], key = text.replace(/\d+/g, m => `{${nums.push(m) - 1}}`);
      if (nums.length && dict[key]) out = dict[key].replace(/\{(\d+)\}/g, (_, i) => nums[i]);
    }
  }
  return vars ? out.replace(/\{(\w+)\}/g, (m, k) => k in vars ? vars[k] : m) : out;
}

// слово после числа: в русском три формы, в казахском одна, в английском две
const PLURAL = {
  'день': {ru: ['день', 'дня', 'дней'], kk: 'күн', en: ['day', 'days']},
  'участник': {ru: ['участник', 'участника', 'участников'], kk: 'қатысушы', en: ['member', 'members']},
  'желание': {ru: ['желание', 'желания', 'желаний'], kk: 'тілек', en: ['wish', 'wishes']},
};
function pl(n, word) {
  const f = PLURAL[word]; if (!f) return word;
  if (lang === 'kk') return f.kk;
  if (lang === 'en') return n === 1 ? f.en[0] : f.en[1];
  const r = f.ru;
  return n % 10 === 1 && n % 100 !== 11 ? r[0] : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? r[1] : r[2];
}
