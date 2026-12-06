const view = document.getElementById('view'), nav = document.getElementById('nav');
let gid = null, g = null, tab = 'tree', chatSide = 'santa', timer = null, back = null, title = '';

// весь пользовательский текст идёт через textContent, без innerHTML
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k.startsWith('on') ? n[k] = v : n.setAttribute(k, v);
  n.append(...kids.flat().filter(x => x != null && x !== false && x !== '')); return n;
}
const say = text => tg?.initData && tg.showAlert ? tg.showAlert(text) : alert(text);
const ask = text => new Promise(ok => tg?.initData && tg.showConfirm ? tg.showConfirm(text, ok) : ok(confirm(text)));
let busy = false;
const run = fn => async e => {
  e?.preventDefault(); if (busy) return; busy = true; document.body.classList.add('busy');
  try { await fn(e) } catch (x) { if (auth.state === 'authenticated') say(x.message) } finally { busy = false; document.body.classList.remove('busy') }
};
const ico = name => el('img', {class: 'ic', src: `img/i/${name}.webp`, alt: ''});
const btn = (text, fn, cls = '', icon) => el('button', {type: 'button', class: cls, onclick: run(fn)}, icon && ico(icon), text);
const line = (icon, ...text) => el('p', {class: 'line'}, ico(icon), el('span', {}, ...text));
const title2 = (icon, text) => el('h2', {class: 'line'}, ico(icon), el('span', {}, text));
// данные экранов держим в памяти: вкладка открывается сразу, свежие данные подтягиваются следом
const cache = new Map();
let shows = 0;  // растёт при каждой отрисовке: запоздавший ответ не перерисует другой экран
const inflight = new Map();  // один запрос на адрес: предзагрузка и экран не дублируют друг друга
async function read(path, soft) {
  if (soft && cache.has(path)) return cache.get(path);
  if (!inflight.has(path)) inflight.set(path, api(path).then(data => { cache.set(path, data); return data }).finally(() => inflight.delete(path)));
  return inflight.get(path);
}
const goNow = (...a) => go(...a).catch(x => { if (auth.state === 'authenticated') say(x.message) });  // вкладки не ждут чужих запросов
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const typing = () => view.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
const card = (...k) => el('div', {class: 'card'}, k.flat());
const avatar = m => m.avatar ? el('img', {class: 'avatar', src: m.avatar, alt: '', referrerpolicy: 'no-referrer'}) : el('span', {class: 'avatar', 'aria-hidden': 'true'}, (m.name || m.display_name)[0]);
const loadImage = file => new Promise((ok, no) => { const i = new Image(); i.onload = () => { URL.revokeObjectURL(i.src); ok(i) };
  i.onerror = () => no(new Error(tr('Не удалось открыть фото'))); i.src = URL.createObjectURL(file) });
async function shrink(file) {  // квадратный аватар
  const i = await loadImage(file), c = el('canvas', {width: 128, height: 128}), s = Math.min(i.width, i.height);
  c.getContext('2d').drawImage(i, (i.width - s) / 2, (i.height - s) / 2, s, s, 0, 0, 128, 128); return c.toDataURL('image/jpeg', .8);
}
async function compress(file) {  // фото желания: уменьшаем, пока не влезет в лимит сервера
  const i = await loadImage(file);
  for (let side = 900; side >= 300; side -= 150) {
    const k = Math.min(1, side / Math.max(i.width, i.height)), c = el('canvas', {width: Math.round(i.width * k) || 1, height: Math.round(i.height * k) || 1});
    const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(i, 0, 0, c.width, c.height);
    const data = c.toDataURL('image/jpeg', .72); if (data.length <= 150000) return data;
  }
  throw new Error(tr('Фото слишком большое, выберите другое'));
}
function field(label, name, {type = 'text', value = '', optional = false, ...rest} = {}) {
  const input = el('input', {name, type, ...(optional ? {} : {required: ''}), ...rest}); input.value = value; return el('label', {}, label, input);
}
const select = (label, name, options, value) => { const s = el('select', {name, required: ''}, options.map(([v, t]) => el('option', {value: v}, t))); if (value) s.value = value; return el('label', {}, label, s) };
const form = (fields, submit, fn) => el('form', {onsubmit: run(e => fn(Object.fromEntries(new FormData(e.target))))}, fields, el('button', {}, submit));

const day = d => dateText(d);
const todayISO = () => new Date(Date.now() + 5 * 3600e3).toISOString().slice(0, 10);  // UTC+5, как на сервере
const num = v => Number(v).toLocaleString(NUM_LOC());
const budget = x => (+x.budget_min === +x.budget_max ? num(x.budget_min) : `${num(x.budget_min)} – ${num(x.budget_max)}`) + ' ' + x.currency;
const STATUS = {OPEN: 'Ждёт жеребьёвки', DRAWN: 'Жеребьёвка прошла', GIFT_EXCHANGE: 'Обмен подарками', COMPLETED: 'Завершена', CANCELLED: 'Отменена'};  // переводится при выводе
const badge = (text, cls = '') => el('span', {class: 'badge ' + cls}, text);
const status = x => badge(tr(STATUS[x]), x);

function setBack(fn) {
  back = fn;
  const b = tg?.initData ? tg.BackButton : null;
  if (b) fn ? b.show() : b.hide();
}
tg?.BackButton?.onClick(run(async () => back?.()));
function screen(onBack, ...nodes) {
  clearInterval(timer); setBack(onBack); shows++;
  view.replaceChildren(...[onBack && !tg?.initData && btn(onBack === home ? tr('← Мои группы') : tr('← Назад'), onBack, 'ghost small back'), ...nodes].flat().filter(Boolean));
  const next = view.querySelector('h1')?.textContent || '';
  if (next !== title) { title = next; window.scrollTo(0, 0) }  // новый экран всегда сверху
}
const info = (heading, text, ...actions) => card(el('h2', {}, heading), el('p', {class: 'sub'}, text), actions);
const daysLeft = d => Math.round((new Date(d) - new Date(todayISO())) / 86400e3);
const countdown = d => { const n = daysLeft(d); return n > 0 ? tr('До вручения {n} {days}', {n, days: pl(n, 'день')}) : n === 0 ? tr('Вручение сегодня!') : tr('День вручения прошёл') };
async function go(next, side) {
  if (next === 'chat' && !side && g) side = ['santa', 'recipient', 'group'].find(k => g.unread[k]);  // открываем там, где есть новое
  tab = next; if (side) chatSide = side;
  if (!g || g.id !== gid) { await load(); return window.scrollTo(0, 0) }
  await guard(() => render(true), load); window.scrollTo(0, 0); revalidate();
}
async function revalidate() {
  const id = gid, at = shows, path = '/groups/' + id;
  const wish = path + (tab === 'gift' ? '/wishlist/recipient' : '/wishlist/me');  // письмо, которое видно на этой вкладке
  const withWish = (tab === 'wish' || tab === 'gift' || tab === 'tree' && g.status === 'OPEN') && cache.has(wish), before = cache.get(wish);
  try {
    const [fresh, w] = await Promise.all([api(path), withWish && api(wish)]);
    if (id !== gid || at !== shows) return;
    const changed = !same(fresh, g) || withWish && !same(w, before);
    g = fresh; cache.set(path, fresh); if (withWish) cache.set(wish, w);
    if (changed && !typing() && !drafts.has(id) && !view.querySelector('.wish-form')) await render(true);  // открытую форму не пересоздаём
  } catch { if (id === gid && at === shows) await load() }
}
function prefetch() {  // заранее загружаем то, что понадобится на соседних вкладках
  const path = '/groups/' + gid;
  [path + '/wishlist/me', path + '/chat/group', ...(g.recipient ? [path + '/wishlist/recipient', path + '/chat/santa', path + '/chat/recipient'] : [])].forEach(p => read(p, true).catch(() => {}));
}
const loading = (text = tr('Загружаем…')) => view.replaceChildren(el('div', {class: 'loader', role: 'status'}, el('div', {class: 'spin'}), text));
function problem(title, text, retry) { nav.hidden = true; screen(null, el('h1', {}, title), card(text), retry && btn(tr('Попробовать ещё раз'), retry, 'primary')) }
window.onAuthLost = () => problem('Qūpia Santa', auth.error);
async function guard(fn, retry) { try { await fn() } catch (x) { if (auth.state === 'authenticated') problem(tr('Упс'), x.message, retry) } }

// ---------- мои группы ----------
let showArchive = false;
function langSwitch(again) {  // ҚАЗ · РУС · ENG: язык сохраняется в профиле и действует и на сообщения бота
  return el('div', {class: 'lang', role: 'group', 'aria-label': 'Тіл · Язык · Language'}, LANGS.map(([code, short, full]) =>
    el('button', {type: 'button', lang: code, 'aria-label': full, 'aria-pressed': String(code === lang), onclick: () => {
      if (code === lang) return;
      setLang(code); if (auth.user) auth.user.lang = code; again();
      api('/me/lang', 'PUT', {lang: code}).catch(() => {});
    }}, short)));
}
async function home() {
  gid = null; nav.hidden = true; const known = cache.get('/groups'); if (!known) loading();
  let news = cache.get('/notifications') || [];
  const paint = groups => {
    const u = auth.user, fresh = id => news.filter(x => x.group_id === id).reduce((n, x) => n + x.count, 0);
    const active = groups.filter(x => !x.archived), stored = groups.filter(x => x.archived);
    const total = active.reduce((n, x) => n + fresh(x.id), 0), quiet = stored.reduce((n, x) => n + fresh(x.id), 0);
    const row = x => el('button', {type: 'button', class: 'card group' + (x.archived ? ' archived' : ''), onclick: run(() => openGroup(x.id))},
      el('div', {class: 'row'}, el('b', {class: 'grow'}, x.name), count(fresh(x.id), x.archived), status(x.status)), el('span', {class: 'sub'}, budget(x) + ' · ' + tr('участников: {n}', {n: x.participants})));
    screen(null, langSwitch(home),
      el('div', {class: 'row'}, el('h1', {class: 'grow'}, tr('Мои группы')),
        el('button', {type: 'button', class: 'ghost small bell', 'aria-label': total ? tr('Уведомления: непрочитанных {n}', {n: total}) : tr('Уведомления'), onclick: run(notices)}, count(total)), el('button', {type: 'button', class: 'plain me', onclick: run(profile)}, avatar(u), el('span', {}, tr('Профиль')))),
      el('img', {class: 'scene', src: 'img/scene.webp', alt: tr('Санта расставляет подарки под ёлкой'), width: 780, height: 714}),
      active.length ? active.map(row)
        : [el('h2', {class: 'brand'}, 'Qūpia Santa'), stored.length ? info(tr('Все группы в архиве'), tr('Откройте архив ниже, чтобы вернуться к ним, или создайте новую группу.'))
          : info(tr('Пока нет групп'), tr('Создайте свою группу или откройте ссылку-приглашение от друга.'))],
      stored.length && el('button', {type: 'button', class: 'archive-toggle', 'aria-expanded': String(showArchive), onclick: () => { showArchive = !showArchive; home() }},
        ico('scroll'), el('span', {class: 'grow'}, tr('Архив') + ' · ' + stored.length), count(quiet, true), el('span', {class: 'chev', 'aria-hidden': 'true'}, showArchive ? '▴' : '▾')),
      showArchive && stored.map(row),
      btn(tr('Создать группу'), createScreen, 'primary', 'plus'), btn(tr('Как это работает'), () => guide(home), 'ghost', 'scroll'));
  };
  await guard(async () => {
    let groups = known || await read('/groups');
    paint(groups);
    let at = shows;
    const update = async () => {
      const [list, unseen] = await Promise.all([api('/groups'), api('/notifications')]);
      if (at !== shows) return;
      cache.set('/groups', list); cache.set('/notifications', unseen);
      if (!same(list, groups) || !same(unseen, news)) { groups = list; news = unseen; paint(groups); at = shows; poll() }
    };
    const poll = () => { clearInterval(timer); timer = setInterval(() => update().catch(() => {}), 10000) };
    poll(); update().catch(() => { if (at === shows) { cache.delete('/groups'); if (known) home() } });
  }, home);
}
const count = (n, muted) => n > 0 && el('span', {class: 'count-pill' + (muted ? ' muted' : '')}, n > 99 ? '99+' : n);
const WHERE = {group: 'общий чат', santa: 'чат с вашим Сантой', recipient: 'чат с получателем'};
async function notices() {
  loading();
  await guard(async () => {
    const news = (await read('/notifications')).filter(x => !x.archived);  // архив без звука
    screen(home, el('h1', {}, tr('Уведомления')), news.length ? news.map(x => el('button', {type: 'button', class: 'card group', onclick: run(() => openGroup(x.group_id, 'chat', x.channel))},
      el('div', {class: 'row'}, el('b', {class: 'grow'}, x.group_name), count(x.count)),
      el('span', {class: 'sub'}, `${tr(WHERE[x.channel])} · ${clock(x.at)}`), el('span', {class: 'preview'}, `${tr(x.from)}: ${x.text}`)))
      : info(tr('Всё прочитано'), tr('Здесь появятся новые сообщения из ваших групп.')));
  }, notices);
}
const GUIDE = [
  ['plus', 'Соберите группу', 'Организатор создаёт группу, задаёт бюджет и даты и отправляет друзьям ссылку. Нужно минимум 3 человека.'],
  ['scroll', 'Заполните «Хочу»', 'Это ваш список желаний («письмо Санте»): что порадует, чего не дарить, размеры и, по желанию, адрес. Его увидит только тот, кто дарит вам.'],
  ['spark', 'Жеребьёвка', 'Приложение случайно распределяет, кто кому дарит. Это происходит в назначенный день в 20:00 или по кнопке организатора. Пары не видит даже организатор.'],
  ['gift', 'Вкладка «Дарю»', 'Здесь имя вашего получателя, что он хочет и чего не хочет. Не знаете, что выбрать? Спросите ИИ-помощника.'],
  ['chat', 'Чаты', '«Общий» видят все. «Мой Санта» и «Кому дарю» анонимные: можно уточнить размер или цвет, не раскрывая, кто дарит.'],
  ['check', 'Отметки', 'На «Главной»: купили подарок, нажмите «Подарок куплен». Получили свой: «Мне вручили подарок». Остальные видят только счётчик, без имён.'],
  ['santa', 'Раскрытие', 'В день вручения или когда все получили подарки каждый Санта решает, раскрыться ли. Без согласия имя не узнает никто.']];
function guide(back) {
  const was = nav.hidden;
  screen(back, el('h1', {}, tr('Как это работает')), GUIDE.map(([icon, title, text], i) => card(title2(icon, `${i + 1}. ${tr(title)}`), el('p', {}, tr(text)))),
    btn(tr('Понятно'), back, 'primary'));
  nav.hidden = was;
}
let toastTimer;
function toast(text, plain) {
  const box = document.getElementById('toast');
  box.textContent = (plain ? '' : '✓ ') + text; box.classList.add('on'); clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove('on'), 2200);
}
async function profile() {
  const f = form([field(tr('Ваше имя'), 'name', {value: auth.user.display_name, maxlength: 40}), el('label', {}, tr('Аватар'), el('input', {name: 'photo', type: 'file', accept: 'image/*'}))], tr('Сохранить профиль'), async d => {
    await api('/me', 'PUT', {name: d.name.trim(), avatar: d.photo?.size ? await shrink(d.photo) : null}); auth.user = (await api('/auth/me')).user; await home() });
  screen(home, el('h1', {}, tr('Профиль')), card(el('b', {}, tr('Язык приложения')), el('p', {class: 'sub'}, tr('На этом языке будут экраны и сообщения бота')), langSwitch(profile)), f, btn(tr('Удалить аккаунт'), async () => {
    if (await ask(tr('Удалить аккаунт и все данные?'))) { await api('/me', 'DELETE'); auth.token = ''; cache.clear(); forgetWish(); problem(tr('Аккаунт удалён'), tr('Спасибо, что были с нами!')) } }, 'ghost'));
}

// ---------- создание и настройки ----------
function groupFields(x = {}, locked = false) {
  const lock = locked ? {disabled: ''} : {};
  const money = (label, name) => field(label, name, {type: 'number', value: x[name] || '', min: '0.01', step: '0.01', inputmode: 'decimal', ...lock});
  const cur = select(tr('Валюта'), 'currency', [['KZT', 'KZT ₸'], ['USD', 'USD $'], ['EUR', 'EUR €']], x.currency || 'KZT'); if (locked) cur.querySelector('select').disabled = true;
  const from = money(tr('Бюджет от'), 'budget_min'), to = money(tr('Бюджет до'), 'budget_max');
  const quick = !locked && el('div', {class: 'date-chips'}, [[1000, 3000], [3000, 5000], [5000, 10000], [10000, 20000]].map(([a, b]) =>
    el('button', {type: 'button', class: 'date-chip', onclick: () => { from.querySelector('input').value = a; to.querySelector('input').value = b; cur.querySelector('select').value = 'KZT' }}, `${num(a)}–${num(b)} ₸`)));
  return [field(tr('Название группы'), 'name', {value: x.name || '', maxlength: 100, placeholder: tr('Например: Наша группа, Офис, Семья')}), quick || '', el('div', {class: 'pair'}, from, to), cur,
    ...groupDates(x, locked)];
}
function checkGroup(d, draw) {
  if (d.draw_date === '') throw new Error(tr('Выберите дату жеребьёвки'));
  if (!d.exchange_date) throw new Error(tr('Выберите дату, когда дарим подарки'));
  if (d.name !== undefined && !d.name.trim()) throw new Error(tr('Введите название группы'));
  if (d.budget_min && +d.budget_max < +d.budget_min) throw new Error(tr('Максимальный бюджет меньше минимального'));
  if (d.draw_date && !draw && d.draw_date < todayISO()) throw new Error(tr('Дата жеребьёвки уже прошла'));
  if (d.exchange_date < (d.draw_date || draw)) throw new Error(tr('Вручение не может быть раньше жеребьёвки'));
}
async function createScreen() {
  screen(home, el('h1', {}, tr('Новая группа')), form(groupFields(), tr('Создать группу'), async d => { checkGroup(d); await openGroup((await api('/groups', 'POST', d)).id) }), btn(tr('Отмена'), home, 'ghost'));
}
function manageBlock() {  // архив личный, удаление только у организатора
  return card(title2('scroll', tr('Управление группой')),
    el('p', {class: 'sub'}, g.archived ? tr('Группа в вашем архиве: её не видно в общем списке, и бот не присылает уведомления о сообщениях. Другие участники ничего не замечают.')
      : tr('«В архив» убирает группу из вашего списка и выключает уведомления о сообщениях. Только у вас: другие участники ничего не заметят.')),
    btn(g.archived ? tr('Вернуть из архива') : tr('Убрать в архив'), toggleArchive, 'ghost'),
    g.is_owner && g.status !== 'OPEN' && deleteButton());
}
async function toggleArchive() {
  const on = !g.archived, id = gid;
  await api(`/groups/${id}/archive`, 'POST', {archived: on});
  cache.delete('/groups/' + id); cache.delete('/notifications');
  toast(on ? tr('Группа в архиве') : tr('Группа вернулась в список'));
  if (on) { showArchive = false; await home() } else await load();
}
function deleteButton() {
  return g.can_delete && btn(tr('Удалить группу'), async () => {
    if (await ask(tr(g.status === 'OPEN' || g.status === 'CANCELLED' ? 'Удалить группу «{name}» навсегда? Желания и переписка удалятся у всех участников.' : 'Удалить группу «{name}» навсегда? Жеребьёвка уже прошла: пары, желания и все чаты пропадут у всех участников, им придёт уведомление. Если вы просто хотите убрать группу из списка, выберите «В архив».', {name: g.name}))) { await api('/groups/' + gid, 'DELETE'); cache.delete('/groups/' + gid); toast(tr('Группа удалена')); await home() } }, 'ghost danger');
}
function settings() {
  const open = g.status === 'OPEN';
  const f = form(groupFields(g, !open), tr('Сохранить'), async d => { checkGroup(d, g.draw_date); await api('/groups/' + gid, 'PATCH', d); await load() });
  screen(load, el('h1', {}, tr('Настройки группы')), btn(tr('← Назад без сохранения'), load, 'ghost small back'), !open && card(tr('После жеребьёвки можно менять только название и дату вручения.')), f,
    btn(tr('Отмена'), load, 'ghost'),
    open && btn(tr('Отменить группу'), async () => { if (await ask(tr('Отменить группу? Участники больше не смогут вступать.'))) { await api(`/groups/${gid}/cancel`, 'POST'); await load() } }, 'ghost'), deleteButton());
  if (!tg?.initData) view.querySelector('.back')?.remove();  // в браузере кнопка «Назад» уже есть
}

// ---------- приглашения ----------
async function inviteScreen() {
  let {url, single_use: once} = await api(`/groups/${gid}/invitations/current`);
  if (!url) url = (await api(`/groups/${gid}/invitations`, 'POST')).url;
  const others = g.is_owner ? (await api(`/groups/${gid}/invitations`)).filter(x => !x.mine) : [];
  const issue = async single_use => { await api(`/groups/${gid}/invitations`, 'POST', {single_use}); await inviteScreen() };
  const share = async () => {
    const text = tr('Вступай в Qūpia Santa: ') + g.name;
    if (tg?.initData) tg.openTelegramLink(`https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(text)}`);
    else if (navigator.share) await navigator.share({url, text}).catch(() => {});
    else await copy();
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(url) } catch { input.select(); if (!document.execCommand('copy')) return say(tr('Выделите ссылку и скопируйте вручную')) }
    say(tr('Ссылка скопирована'));
  };
  const input = el('input', {readonly: '', 'aria-label': tr('Ссылка-приглашение')}); input.value = url;
  screen(load, el('h1', {}, tr('Пригласить друзей')), card(el('p', {class: 'sub'}, once ? tr('Одноразовая ссылка: сработает для одного человека') : tr('Ссылка для всех друзей')), input, btn(tr('Поделиться'), share), btn(tr('Скопировать ссылку'), copy, 'ghost')),
    btn(once ? tr('Сделать ссылку для всех') : tr('Сделать одноразовую ссылку'), async () => { if (await ask(tr('Ваша прежняя ссылка перестанет работать. Продолжить?'))) await issue(!once) }, 'ghost'),
    btn(tr('Отозвать и выпустить новую'), async () => { if (await ask(tr('Старая ссылка перестанет работать. Продолжить?'))) await issue(once) }, 'ghost'),
    btn(tr('Отозвать ссылку'), async () => { if (await ask(tr('Отозвать ссылку? По ней никто не сможет вступить.'))) { await api(`/groups/${gid}/invitations/current`, 'DELETE'); await load() } }, 'ghost'),
    others.length && el('h2', {}, tr('Ссылки участников')),
    others.map(x => card(el('div', {class: 'row'}, (x.creator || tr('Участник')) + (x.single_use ? ' · ' + tr('одноразовая') : ''),
      btn(tr('Отозвать'), async () => { if (await ask(tr('Отозвать эту ссылку?'))) { await api(`/groups/${gid}/invitations/${x.id}`, 'DELETE'); await inviteScreen() } }, 'ghost small')))));
  view.append(btn(tr('Вернуться в группу'), load, 'ghost'));
}
async function preview(token) {
  nav.hidden = true; loading(tr('Проверяем приглашение…'));
  await guard(async () => {
    const p = await api('/invitations/' + encodeURIComponent(token));
    if (p.already_member) return openGroup(p.group_id);
    const x = p.group;
    screen(home, santa(), el('h2', {class: 'brand'}, 'Qūpia Santa'), el('h1', {}, tr('Вас пригласили!')), card(el('h2', {}, x.name), el('p', {}, tr('Бюджет: ') + budget(x)), el('p', {}, tr('Жеребьёвка: ') + day(x.draw_date)),
      el('p', {}, tr('Вручение: ') + day(x.exchange_date)), el('p', {}, tr('Участников: ') + x.participants)),
      el('p', {class: 'on-red'}, tr('После вступления напишите, что хотите получить. Кто кому дарит, решит жеребьёвка.')),
      btn(tr('Вступить в группу'), async () => openGroup((await api(`/invitations/${encodeURIComponent(token)}/join`, 'POST')).group_id), 'primary'),
      btn(tr('Не сейчас'), home, 'ghost'));
  }, () => preview(token));
}

// ---------- группа ----------
function tree(lit, total) {  // картинку можно заменить в img/tree.webp; звёздочки прогресса рисуются поверх
  const spots = [[215,590],[428,598],[185,428],[258,372],[408,292],[252,205]];
  const n = Math.min(total || 6, 6), on = total ? Math.round(lit / total * n) : 0;
  const s = document.createElement('div');
  s.innerHTML = `<svg class="tree" viewBox="0 0 600 882" role="img" aria-label="Куплено подарков: ${+lit} из ${+total}">
  <defs><radialGradient id="w"><stop stop-color="#fff6d0"/><stop offset=".45" stop-color="#ffd877" stop-opacity=".75"/><stop offset="1" stop-color="#ffd877" stop-opacity="0"/></radialGradient></defs>
  <image href="img/tree.webp" width="600" height="882"/>
  ${spots.slice(0,n).map(([x,y],i) => i < on ? `<g class="spark"><circle cx="${x}" cy="${y}" r="52" fill="url(#w)"/><path transform="translate(${x} ${y})" d="M0-30Q4-4 30 0Q4 4 0 30Q-4 4-30 0Q-4-4 0-30Z" fill="#fff" stroke="#ffd877" stroke-width="2"/></g>` : '').join('')}</svg>`;
  return s;
}
const santa = () => el('img', {class: 'logo', src: 'img/santa.png', alt: 'Qūpia Santa', width: 480, height: 420});
let thinking = 0;  // пока ИИ отвечает, экран не перерисовываем
const advice = new Map();  // идеи переживают переключение вкладок
const market = title => 'https://kaspi.kz/shop/search/?text=' + encodeURIComponent(title);
function assistant(mode) {
  const gift = mode === 'gift', id = gid, key = id + mode + (gift ? g.recipient.name : '');
  const state = advice.get(key) || advice.set(key, {text: '', ideas: [], answer: '', seen: []}).get(key);
  const out = el('div', {class: 'ideas', 'aria-live': 'polite'});
  const text = el('input', {maxlength: 300, placeholder: gift ? tr('Что ещё знаете о человеке?') : tr('Например: люблю кофе, книги и футбол'), 'aria-label': tr('Подсказка для помощника')});
  text.value = state.text; text.oninput = () => state.text = text.value;
  const chips = el('div', {class: 'date-chips'}, (gift ? [tr('Что-то практичное'), tr('Что-то необычное'), tr('Подешевле'), tr('Своими руками')] : [tr('Люблю кофе и книги'), tr('Увлекаюсь спортом'), tr('Для учёбы и работы'), tr('Для дома')])
    .map(t => el('button', {type: 'button', class: 'date-chip', onclick: () => { text.value = state.text = [text.value.trim(), t.toLowerCase()].filter(Boolean).join(', ').slice(0, 300) }}, t)));
  const add = idea => async () => {
    await api(`/groups/${id}/wishlist/me/items`, 'POST', {title: idea.title, comment: idea.why});
    await myWishlist(tr('✓ Желание добавлено'));
  };
  const paint = () => {
    out.replaceChildren(...state.ideas.map(i => el('div', {class: 'idea'}, el('b', {}, i.title), i.price && el('span', {class: 'price'}, i.price), i.why && el('p', {}, i.why),
      el('div', {class: 'chips'}, el('a', {class: 'chip kaspi', href: market(i.title), target: '_blank', rel: 'noopener noreferrer'}, tr('Можете найти в Kaspi')),
        !gift && btn(tr('В мой список'), add(i), 'ghost small', 'plus')))),
      ...[state.answer && el('p', {class: 'answer'}, state.answer), (state.ideas.length || state.answer) && el('p', {class: 'sub'}, tr('Идеи придумал ИИ: цены и наличие проверьте в магазине.'))].filter(Boolean));
    go_.lastChild.textContent = state.ideas.length ? tr('Ещё идеи') : gift ? tr('Подсказать подарок') : tr('Подсказать желания');
  };
  const go_ = btn('', async () => {
    const wait = el('p', {class: 'sub'}, tr('Думаю… это займёт несколько секунд')); out.prepend(wait); thinking++;
    try {
      const r = await api(`/groups/${id}/ai`, 'POST', {mode, text: text.value, avoid: state.seen.slice(-20)});
      state.ideas = r.ideas; state.answer = r.answer; state.seen.push(...r.ideas.map(i => i.title)); paint();
    } finally { wait.remove(); thinking-- }
  }, 'primary', 'spark');
  go_.append('');
  paint();
  return card(title2('spark', tr('ИИ-помощник')), el('p', {class: 'sub'}, gift ? tr('Идеи по желаниям получателя и в рамках бюджета') : tr('Поможет придумать, что попросить у Санты')),
    chips, text, go_, out, el('p', {class: 'note'}, tr('В ИИ уходят желания, «не дарить», дополнительная информация, бюджет и ваша подсказка. Имена и адрес не отправляются.')));
}
async function openGroup(id, to = 'tree', side = 'group') { gid = id; tab = to; chatSide = side; loading(); await load(); window.scrollTo(0, 0); if (g?.id === id) prefetch() }
async function load() {
  try { g = await read('/groups/' + gid); await render() }
  catch (x) {
    if (x.status === 404) { cache.delete('/groups'); toast(tr('Группы больше нет или вы в ней не состоите'), true); return home() }  // организатор удалил группу
    if (auth.state === 'authenticated') problem(tr('Упс'), x.message, load);
  }
}
const TABS = [['tree', 'home', 'Главная'], ['gift', 'gift', 'Дарю'], ['wish', 'wish', 'Хочу'], ['people', 'people', 'Группа'], ['chat', 'chat', 'Чаты']];
async function render(soft) {
  const cancelled = g.status === 'CANCELLED';
  nav.hidden = cancelled; if (cancelled && tab !== 'wish') tab = 'tree';
  paintNav();
  if (tab === 'wish') { await myWishlist('', soft); return tab === 'wish' && restoreWish() }
  if (tab === 'chat') return chat(chatSide);
  if (tab === 'people') return screen(home, peopleTab());
  const at = tab, out = await (at === 'gift' ? giftTab(soft) : mainTab(soft));
  if (tab !== at) return;
  screen(home, out);
  timer = setInterval(() => document.hidden || thinking || typing() || revalidate(), 7000);  // чужие отметки видны без перезахода
}
function paintNav() {
  nav.replaceChildren(...TABS.map(([k, icon, label]) => {
    const b = el('button', {type: 'button', onclick: () => goNow(k)}, el('span', {class: 'icon ic-' + icon, 'aria-hidden': 'true'}), el('span', {}, tr(label)),
      k === 'chat' && count(Object.values(g.unread).reduce((a, n) => a + n, 0)));
    if (k === tab) b.setAttribute('aria-current', 'page'); return b }));
}
const head = text => el('div', {class: 'row'}, el('h1', {}, text),
  g.is_owner && g.status !== 'CANCELLED' && g.status !== 'COMPLETED' && el('button', {type: 'button', class: 'ghost small gear', 'aria-label': tr('Настройки группы'), onclick: run(settings)}));
const step = (done, text, label, fn) => el('div', {class: 'step' + (done ? ' done' : '')}, el('span', {class: 'mark'}, done ? '✓' : ''),
  el('div', {class: 'grow'}, el('p', {}, text), label && btn(label, fn, 'ghost small')));
// отметки о подарке меняются на экране сразу, сервер подтверждает следом
async function mark(kind) {
  const group = g, flip = on => {
    const d = on ? 1 : -1;
    if (kind === 'bought') group.recipient.bought = on; else group.received = on;
    group.progress[kind] += d;
  };
  const question = kind === 'bought' ? tr('Подарок точно куплен? Отменить отметку нельзя.') : tr('Отметить, что подарок уже у вас? Отменить это нельзя.');
  if (!await ask(question)) return;
  flip(true); await render(true); toast(kind === 'bought' ? tr('Отмечено: подарок куплен') : tr('Отмечено: подарок у вас'));
  try { await api(`/groups/${group.id}/${kind}`, 'POST') } catch (e) { flip(false); if (g === group) await render(true); throw e }
  if (g === group) revalidate();
}
function myGifts() {
  const row = (done, doneText, text, hint, label, kind) => el('div', {class: 'todo' + (done ? ' done' : '')},
    el('span', {class: 'mark', 'aria-hidden': 'true'}, done ? '✓' : ''),
    el('div', {class: 'grow'}, el('b', {}, done ? doneText : text), !done && el('p', {class: 'sub'}, hint), !done && btn(label, () => mark(kind), 'confirm')));
  return card(el('h2', {}, tr('Мои отметки')),
    g.recipient && row(g.recipient.bought, tr('Подарок для получателя куплен'), tr('Подарок, который дарю я'), tr('Нажмите, когда купите'), tr('Подарок куплен'), 'bought'),
    row(g.received, tr('Свой подарок я получил(а)'), tr('Подарок, который жду я'), tr('Нажмите, когда вам его вручат'), tr('Мне вручили подарок'), 'received'));
}

async function mainTab(soft) {
  const open = g.status === 'OPEN', cancelled = g.status === 'CANCELLED', p = g.progress;
  const out = [head(g.name), g.archived && el('div', {class: 'card archived-note'}, el('span', {class: 'grow'}, tr('Группа в вашем архиве')), btn(tr('Вернуть'), toggleArchive, 'ghost small')),
    card(el('div', {class: 'row'}, status(g.status)), !cancelled && el('p', {class: 'big'}, countdown(g.exchange_date)),
    line('money', tr('Бюджет: ') + budget(g)), line('gift', tr('Вручение: ') + day(g.exchange_date)), open && line('calendar', tr('Жеребьёвка: {date} в 20:00', {date: day(g.draw_date)})))];
  if (open) {
    const w = await read(wishApi() + '/me', soft), wished = w.items.length > 0, enough = g.members.length >= 3;
    out.push(card(el('h2', {}, tr('Что сделать сейчас')),
      step(wished, wished ? tr('Мои желания: {n}', {n: w.items.length}) : w.editable ? tr('Напишите, что хотите получить, чтобы Санта не гадал') : tr('День вручения наступил: желания уже нельзя менять'), w.editable && (wished ? tr('Дополнить желания') : tr('Заполнить мои желания')), () => go('wish')),
      step(enough, enough ? tr('В группе {n} {people}', {n: g.members.length, people: pl(g.members.length, 'участник')}) : tr('Для жеребьёвки нужно ещё {n}: пригласите друзей', {n: 3 - g.members.length}), tr('Пригласить друзей'), inviteScreen),
      step(false, g.is_owner ? tr('Когда все вступят, запустите жеребьёвку. Или она пройдёт сама в назначенный день') : tr('Ждём жеребьёвку. Бот пришлёт сообщение'))),
      g.draw_error && card(tr(g.draw_error)));
    if (g.is_owner) out.push(enough ? btn(tr('Запустить жеребьёвку'), async () => { if (await ask(tr('Участников: {n}. Провести жеребьёвку? После неё состав и бюджет закрепятся.', {n: g.members.length}))) { await api(`/groups/${gid}/draw`, 'POST'); await load(); await go('gift') } }, 'primary', 'spark') : '');
  } else if (!cancelled) {
    if (g.reveal.open) out.push(...revealBlock());
    out.push(myGifts());
    if (g.recipient) out.push(btn(tr('Посмотреть, кому я дарю'), () => go('gift'), 'primary', 'gift'));
    out.push(tree(p.bought, p.total), el('div', {class: 'stats'}, [[tr('Куплено'), tr('{a} из {b}', {a: p.bought, b: p.total})], [tr('Получено'), tr('{a} из {b}', {a: p.received, b: p.total})]].map(([a, b]) => card(a, el('b', {}, b)))));
    if (!g.reveal.open) out.push(...revealBlock());
  }
  out.push(manageBlock());
  out.push(btn(tr('Как это работает'), () => guide(load), 'ghost', 'scroll'));
  return out;
}
function revealBlock() {
  const rv = g.reveal;
  if (!rv.open) return [card(el('b', {}, tr('Кто был моим Сантой?')), el('p', {class: 'sub'}, tr('Узнать можно будет {date} или раньше, когда все отметят, что получили подарки (сейчас {a} из {b}). Каждый Санта сам решает, раскрываться ли.', {date: day(g.exchange_date), a: g.progress.received, b: g.progress.total})))];
  const choose = (reveal, question) => async () => { if (await ask(question)) { await api(`/groups/${gid}/reveal/choice`, 'POST', {reveal}); await load() } };
  const yes = choose(true, tr('Раскрыться? Тот, кому вы дарили, сможет узнать ваше имя.'));
  const no = choose(false, tr('Остаться анонимным? Получатель не узнает, что это были вы.'));
  const mine = g.recipient && el('div', {class: 'card fancy'}, el('h2', {}, tr('Вы были Сантой')),
    rv.mine === null ? [el('p', {class: 'sub'}, tr('Раскрыться человеку по имени {name}? Без вашего согласия имя не узнает никто.', {name: g.recipient.name})), btn(tr('Да, раскрыться'), yes, 'primary', 'santa'), btn(tr('Остаться анонимным'), no, 'ghost')]
      : rv.mine ? [line('check', tr('Получатель может узнать, что это вы')), !rv.locked && btn(tr('Передумать и остаться анонимным'), no, 'ghost')]
      : [el('p', {}, tr('Вы остаётесь Тайным Сантой.')), btn(tr('Передумать и раскрыться'), yes, 'ghost')]);
  const theirs = rv.santa && el('div', {class: 'card fancy'}, el('h2', {}, tr('Ваш Санта')),
    rv.santa === 'seen' ? [el('p', {class: 'sub'}, tr('Вам дарил подарок')), el('p', {class: 'name reveal'}, rv.name)]
      : rv.santa === 'ready' ? [el('p', {class: 'sub'}, tr('Санта готов раскрыться. Хотите узнать? Если нет, просто не нажимайте.')), btn(tr('Узнать, кто был моим Сантой'), async () => { await api(`/groups/${gid}/reveal/santa`, 'POST'); await load() }, 'primary', 'gift')]
      : el('p', {}, rv.santa === 'anonymous' ? tr('Тайный Санта решил остаться анонимным.') : tr('Санта ещё не решил, раскрываться ли.')));
  return [el('h2', {}, tr('Раскрытие Сант')), theirs, mine, rv.list && btn(tr('Кто кому дарил'), pairsScreen, '', 'scroll')].filter(Boolean);
}
async function pairsScreen() {
  const pairs = await api(`/groups/${gid}/reveal/pairs`);
  screen(load, el('h1', {}, tr('Кто кому дарил')), el('p', {class: 'on-red'}, tr('Все Санты согласились раскрыться')),
    pairs.map((x, i) => el('div', {class: 'card reveal', style: `animation-delay:${i * .45}s`}, ico('santa'), ` ${x.giver}  →  `, ico('gift'), ` ${x.receiver}`)));
}
function peopleTab() {
  const open = g.status === 'OPEN', nm = id => g.members.find(m => m.id === id)?.name;
  const out = [head(tr('Группа')), el('p', {class: 'on-red'}, tr('Группа: ') + g.name), open && btn(tr('Пригласить друзей'), inviteScreen, 'primary', 'plus'),
    el('h2', {}, tr('Участники') + ' · ' + g.members.length), card(g.members.map(m => el('div', {class: 'row member'},
      el('div', {class: 'left'}, avatar(m), m.name, m.id === auth.user.id && el('span', {class: 'sub'}, tr('(вы)')), m.role === 'OWNER' && badge(tr('Организатор'))),
      g.is_owner && open && m.role !== 'OWNER' && btn(tr('Убрать'), async () => { if (await ask(tr('Убрать участника {name}?', {name: m.name}))) { await api(`/groups/${gid}/members/${m.id}`, 'DELETE'); await load() } }, 'ghost small'))))];
  if (g.is_owner && open && g.members.length > 2) {
    const people = g.members.map(m => [m.id, m.name]);
    out.push(el('h2', {}, tr('Кто не дарит друг другу')), card(el('p', {class: 'sub'}, tr('Например, пары или соседи по комнате. Необязательно.'))),
      ...g.exclusions.map(x => card(el('div', {class: 'row'}, tr('{a} и {b}', {a: nm(x.a), b: nm(x.b)}), btn(tr('Убрать'), async () => { await api(`/groups/${gid}/exclusions/${x.a}/${x.b}`, 'DELETE'); await load() }, 'ghost small')))),
      form([select(tr('Первый участник'), 'a', people), select(tr('Второй участник'), 'b', people, people[1][0])], tr('Не ставить их в пару'), async d => { await api(`/groups/${gid}/exclusions`, 'POST', d); await load() }));
  }
  if (!g.is_owner && open && g.exclusion_limit > 0) {
    const free = g.members.filter(m => m.id !== auth.user.id && !g.my_exclusions.includes(m.id)).map(m => [m.id, m.name]);
    out.push(el('h2', {}, tr('Не ставить в пару')), card(el('p', {class: 'sub'}, tr(g.exclusion_limit === 1 ? 'В вашей группе можно выбрать одного человека: жеребьёвка не соединит вас в пару. Он остаётся в группе. Видите только вы.' : 'В вашей группе можно выбрать до {n} человек: жеребьёвка не соединит вас в пару. Они остаются в группе. Видите только вы.', {n: g.exclusion_limit}))),
      ...g.my_exclusions.map(id => card(el('div', {class: 'row'}, nm(id), btn(tr('Убрать'), async () => { await api(`/groups/${gid}/my-exclusions/${id}`, 'DELETE'); await load() }, 'ghost small')))),
      g.my_exclusions.length < g.exclusion_limit && free.length ? form([select(tr('Участник'), 'user_id', free)], tr('Не ставить со мной в пару'), async d => { await api(`/groups/${gid}/my-exclusions`, 'POST', d); await load() }) : '');
  }
  if (!g.is_owner && open && g.exclusion_limit === 0) out.push(card(el('p', {class: 'sub'}, tr('Настройка «не ставить в пару» появится, когда в группе будет хотя бы 4 человека.'))));
  if (!g.is_owner && open) out.push(btn(tr('Выйти из группы'), async () => { if (await ask(tr('Выйти из группы?'))) { await api(`/groups/${gid}/membership/me`, 'DELETE'); await home() } }, 'ghost'));
  return out;
}
async function giftTab(soft) {
  const r = g.recipient, out = [head(tr('Кому я дарю')), el('p', {class: 'on-red'}, tr('Группа: ') + g.name)];
  if (!r) return [...out, info(tr('Пока секрет'), tr('Здесь появится имя человека, которому вы дарите, и список того, что он хочет. Это произойдёт после жеребьёвки ({date} в 20:00). А пока заполните свой список желаний, чтобы ваш Санта знал, что подарить вам.', {date: day(g.draw_date)}),
    btn(tr('Заполнить мои желания'), () => go('wish'), 'primary', 'scroll'), btn(tr('Как это работает'), () => guide(load), 'ghost'))];
  const letter = await read(wishApi() + '/recipient', soft);
  const talk = btn(tr('Спросить анонимно'), () => go('chat', 'recipient'), 'talk', 'chat'); talk.append(count(g.unread.recipient) || '');
  out.push(el('div', {class: 'card fancy who-card'}, el('p', {class: 'sub'}, tr('Вы дарите')), el('p', {class: 'name'}, r.name)),
    ...recipientLetter(letter), talk, assistant('gift'));
  return out;
}
// время из базы приходит в UTC: «2026-12-05 10:00:00» или с «+00»
const clock = at => { const d = new Date(String(at).replace(' ', 'T').replace(/(\+00(:00)?|Z)?$/, 'Z')); return isNaN(d) ? '' : d.toLocaleTimeString(NUM_LOC(), {hour: '2-digit', minute: '2-digit'}) };
// одна галочка: отправлено, две: прочитано
const ticks = read => el('span', {class: 'ticks' + (read ? ' read' : ''), role: 'img', 'aria-label': read ? tr('Прочитано') : tr('Отправлено')}, read ? '✓✓' : '✓');
let chatSeq = 0;
async function chat(side) {  // экран рисуется сразу из памяти, свежие сообщения подтягиваются следом
  const common = side === 'group', mySanta = side === 'santa', id = gid, at = ++chatSeq;
  const alive = () => at === chatSeq && gid === id && tab === 'chat' && chatSide === side;
  const sw = (key, text) => { const b = el('button', {type: 'button', class: 'ghost small', onclick: () => goNow('chat', key)}, text, count(g.unread[key])); if (key === side) b.setAttribute('aria-pressed', 'true'); return b };
  const tabs = () => el('div', {class: 'switch'}, sw('group', tr('Общий')), sw('santa', tr('Мой Санта')), sw('recipient', tr('Кому дарю')));
  if (!common && !g.recipient) return screen(home, el('h1', {}, tr('Чаты')), tabs(), info(tr('Анонимная переписка'), tr('После жеребьёвки здесь можно писать своему Санте и тому, кому дарите вы. Имя Санты останется в секрете.')));
  const list = el('div', {class: 'chat', role: 'log', 'aria-label': tr('Сообщения')}), quick = el('div', {class: 'quick'});
  const input = el('input', {name: 'text', required: '', maxlength: 1000, placeholder: tr('Сообщение…'), 'aria-label': tr('Сообщение'), autocomplete: 'off', enterkeyhint: 'send'});
  const phrases = common ? [tr('Всем привет!'), tr('Все заполнили желания?')] : mySanta ? [tr('Привет, Санта!'), tr('Спасибо!')] : [tr('Какой у тебя размер?'), tr('Какой цвет любишь?'), tr('Что тебя порадует?')];
  const used = new Set();
  const paintQuick = () => quick.replaceChildren(...phrases.filter(t => !used.has(t)).map(t => el('button', {type: 'button', class: 'ghost small', onclick: () => { input.value = t; used.add(t); paintQuick(); input.focus() }}, t)));
  const path = `/groups/${id}/chat/${side}`, switcher = el('div', {}, tabs());
  const empty = common ? tr('Здесь общаются все участники группы. Не раскрывайте, кому дарите!') : mySanta ? tr('Сообщений пока нет. Можно намекнуть Санте о желаниях.') : tr('Сообщений пока нет. Спросите про размер, цвет или вкусы.');
  let seen = '';
  const draw = m => {
    const now = JSON.stringify(m); if (now === seen) return; seen = now;
    const bottom = list.scrollHeight - list.scrollTop - list.clientHeight < 80;  // читающего историю не дёргаем вниз
    m.filter(x => x.mine).forEach(x => used.add(x.text)); paintQuick();  // отправленные подсказки больше не предлагаем
    list.replaceChildren(...(m.length ? m.map(x => el('div', {class: x.mine ? 'msg mine' : 'msg'}, common && !x.mine && el('b', {class: 'who'}, x.name), el('span', {}, x.text), el('time', {}, clock(x.at), x.mine && ticks(x.read))))
      : [el('p', {class: 'empty'}, empty)]));
    if (bottom || !list.dataset.ready) { list.dataset.ready = 1; list.scrollTop = list.scrollHeight }
  };
  const refresh = async () => {
    const m = await api(path + '?seen=1'); cache.set(path, m);  // сервер отмечает показанное прочитанным
    if (!alive()) return;
    if (g?.id === id && g.unread[side]) { g.unread[side] = 0; cache.delete('/notifications'); paintNav(); switcher.replaceChildren(tabs()) }
    draw(m);
  };
  let queue = Promise.resolve();
  const send = async text => {  // сообщение видно сразу, сервер подтверждает следом
    const pending = el('div', {class: 'msg mine pending'}, el('span', {}, text), el('time', {}, clock(new Date().toISOString()), el('span', {class: 'ticks', 'aria-label': tr('Отправляется')}, '🕓')));
    list.querySelector('.empty')?.remove(); list.append(pending); list.scrollTop = list.scrollHeight; seen = '';
    try { await api(path, 'POST', {text}) } catch (e) { pending.remove(); if (!input.value) input.value = text; say(e.message); return }
    if (alive()) await refresh().catch(() => {});
  };
  const composer = el('form', {class: 'composer', onsubmit: e => {
    e.preventDefault(); const text = input.value.trim(); if (!text) return;
    input.value = ''; queue = queue.then(() => send(text)) }},
    input, el('button', {'aria-label': tr('Отправить')}, ico('send')));
  const cached = cache.get(path);
  if (cached) draw(cached); else list.replaceChildren(el('div', {class: 'loader small', role: 'status'}, el('div', {class: 'spin'})));
  screen(home, el('h1', {}, tr('Чаты')), switcher,
    el('section', {class: 'messenger'},
      el('header', {}, el('span', {class: 'avatar face', 'aria-hidden': 'true'}, ico(common ? 'chat' : mySanta ? 'santa' : 'gift')),
        el('div', {class: 'grow'}, el('b', {}, common ? tr('Общий чат') : mySanta ? tr('Ваш Qūpia Santa') : g.recipient.name),
          el('small', {}, common ? tr('Видят все участники: {n}', {n: g.members.length}) : mySanta ? tr('Кто это, пока секрет') : tr('Не видит вашего имени')))),
      list, quick, composer));
  list.scrollTop = list.scrollHeight;
  refresh().catch(() => { if (!cached && alive()) list.replaceChildren(el('p', {class: 'empty'}, tr('Не удалось загрузить сообщения. Проверьте интернет'))) });
  timer = setInterval(() => document.hidden || refresh().catch(() => {}), 4000);  // свёрнутое приложение не «читает»
}

function snow() {  // редкий снег вразнобой, без «сетки»
  const r = (a, b) => (a + Math.random() * (b - a)).toFixed(2);
  document.getElementById('snow').replaceChildren(...Array.from({length: 18}, () => {
    const s = r(2, 5), t = r(11, 22);
    return el('i', {style: `left:${r(0, 100)}%;width:${s}px;height:${s}px;opacity:${r(.25, .7)};animation-duration:${t}s;animation-delay:-${r(0, t)}s`});
  }));
}
async function start() {
  snow(); try { tg?.setHeaderColor?.('#6e0a14'); tg?.setBackgroundColor?.('#6e0a14') } catch {}
  ['money', 'gift', 'calendar', 'scroll', 'chat', 'check', 'send', 'santa', 'spark', 'plus'].forEach(n => new Image().src = `img/i/${n}.webp`);
  nav.hidden = true; loading(tr('Входим через Telegram…'));
  await signIn();
  if (auth.state !== 'authenticated') return problem('Qūpia Santa', auth.error, auth.state === 'error' && start);
  const mine = auth.user.lang, chosen = savedLang();  // выбор в профиле важнее: он один на все устройства
  if (auth.user.lang_chosen || !chosen) setLang(mine, auth.user.lang_chosen);
  else api('/me/lang', 'PUT', {lang: chosen}).then(() => auth.user.lang = chosen).catch(() => {});  // выбор, сделанный до входа
  api('/ping').catch(() => {});
  const invite = inviteParam();
  if (invite) await preview(invite); else if (!await resumeWish()) await home();
}
start();
