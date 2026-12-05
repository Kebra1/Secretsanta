// Выбор даты: быстрые кнопки и русский календарь. Даты везде строки ГГГГ-ММ-ДД, без часовых поясов.
const utc = iso => new Date(iso + 'T00:00:00Z');
const plusDays = (iso, n) => { const d = utc(iso); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10) };
const ru = (iso, options) => utc(iso).toLocaleDateString('ru', {timeZone: 'UTC', ...options});
const pretty = iso => ru(iso, {weekday: 'short', day: 'numeric', month: 'long', year: 'numeric'});

function dateField(label, name, {value = '', min = '', locked = false, quick = () => [], onpick} = {}) {
  const title = el('span', {class: 'date-label'}, label);
  if (locked) return el('div', {class: 'date'}, title, el('div', {class: 'date-value locked'}, value ? pretty(value) : '—'));
  const hidden = el('input', {type: 'hidden', name});
  const shown = el('button', {type: 'button', class: 'date-value', 'aria-expanded': 'false'});
  const chips = el('div', {class: 'date-chips'}), calendar = el('div', {class: 'calendar', hidden: ''});
  const root = el('div', {class: 'date', 'data-name': name}, title, hidden, shown, chips, calendar);
  let month = '';
  function paint() {
    shown.replaceChildren(ico('calendar'), hidden.value ? pretty(hidden.value) : 'Выберите дату');
    shown.classList.toggle('empty', !hidden.value);
    chips.replaceChildren(...quick(min).filter(([, d]) => d >= min).map(([text, d]) =>
      el('button', {type: 'button', class: 'date-chip' + (d === hidden.value ? ' on' : ''), onclick: () => pick(d)}, text)));
    if (calendar.hidden) return;
    const first = month + '-01', offset = (utc(first).getUTCDay() + 6) % 7;
    const days = new Date(Date.UTC(+month.slice(0, 4), +month.slice(5), 0)).getUTCDate();
    const step = n => el('button', {type: 'button', class: 'cal-nav', 'aria-label': n < 0 ? 'Предыдущий месяц' : 'Следующий месяц',
      ...(n < 0 && min && month <= min.slice(0, 7) ? {disabled: ''} : {}), onclick: () => { month = plusDays(first, n < 0 ? -1 : 32).slice(0, 7); paint() }}, n < 0 ? '‹' : '›');
    calendar.replaceChildren(
      el('div', {class: 'cal-head'}, step(-1), el('b', {}, ru(first, {month: 'long', year: 'numeric'}).replace(' г.', '')), step(1)),
      el('div', {class: 'cal-grid'}, ['пн','вт','ср','чт','пт','сб','вс'].map(d => el('span', {class: 'cal-week'}, d)),
        Array.from({length: offset}, () => el('span', {})),
        Array.from({length: days}, (_, i) => { const d = `${month}-${String(i + 1).padStart(2, '0')}`;
          return el('button', {type: 'button', class: 'cal-day' + (d === hidden.value ? ' on' : '') + (d === todayISO() ? ' today' : ''),
            'aria-label': pretty(d), ...(d < min ? {disabled: ''} : {}), onclick: () => pick(d)}, String(i + 1)) })));
  }
  function show(open) { calendar.hidden = !open; shown.setAttribute('aria-expanded', String(open)); if (open) month = (hidden.value || min || todayISO()).slice(0, 7); paint() }
  function pick(d) { hidden.value = d; show(false); onpick?.(d) }
  shown.onclick = () => show(calendar.hidden);
  root.setMin = d => { min = d; if (hidden.value && hidden.value < min) hidden.value = ''; paint() };
  hidden.value = value; paint();
  return root;
}
function groupDates(x, locked) {
  const today = todayISO(), year = today.slice(0, 4);
  const exchange = dateField('Когда дарим подарки', 'exchange_date', {value: x.exchange_date || '', min: x.draw_date && x.draw_date > today ? x.draw_date : today,
    quick: min => [['Через неделю после жеребьёвки', plusDays(min, 7)], ['25 декабря', year + '-12-25'], ['31 декабря', year + '-12-31']]});
  const draw = dateField('Когда жеребьёвка', 'draw_date', {value: x.draw_date || '', min: today, locked,
    quick: () => [['Сегодня', today], ['Завтра', plusDays(today, 1)], ['Через 3 дня', plusDays(today, 3)], ['Через неделю', plusDays(today, 7)]],
    onpick: d => exchange.setMin(d)});
  return [draw, el('p', {class: 'date-hint'}, 'Жеребьёвка пройдёт сама в 20:00 выбранного дня.'), exchange];
}
