const view = document.getElementById('view'), nav = document.getElementById('nav');
let gid = null, g = null, tab = 'tree', timer = null, back = null;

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
const btn = (text, fn, cls = '') => el('button', {type: 'button', class: cls, onclick: run(fn)}, text);
const card = (...k) => el('div', {class: 'card'}, k.flat());
const avatar = m => m.avatar ? el('img', {class: 'avatar', src: m.avatar, alt: '', referrerpolicy: 'no-referrer'}) : el('span', {class: 'avatar', 'aria-hidden': 'true'}, (m.name || m.display_name)[0]);
const loadImage = file => new Promise((ok, no) => { const i = new Image(); i.onload = () => { URL.revokeObjectURL(i.src); ok(i) };
  i.onerror = () => no(new Error('Не удалось открыть фото')); i.src = URL.createObjectURL(file) });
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
  throw new Error('Фото слишком большое, выберите другое');
}
const photos = new Map();
function wishPhoto(id) {
  const img = el('img', {class: 'wish-photo', alt: 'Фото желания'});
  if (!photos.has(id)) photos.set(id, api(`/wishes/${id}/photo`).then(r => r.photo));
  photos.get(id).then(src => img.src = src).catch(() => { photos.delete(id); img.remove() });
  return img;
}
const host = link => { try { return new URL(link).hostname.replace(/^www\./, '') } catch { return 'Ссылка' } };
const links = text => (text || '').split(/\s+/).filter(Boolean).map(l => /^https?:\/\//i.test(l) ? l.replace(/^https?/i, s => s.toLowerCase()) : 'https://' + l);
function field(label, name, {type = 'text', value = '', optional = false, ...rest} = {}) {
  const input = el('input', {name, type, ...(optional ? {} : {required: ''}), ...rest}); input.value = value; return el('label', {}, label, input);
}
const select = (label, name, options, value) => { const s = el('select', {name, required: ''}, options.map(([v, t]) => el('option', {value: v}, t))); if (value) s.value = value; return el('label', {}, label, s) };
const form = (fields, submit, fn) => el('form', {onsubmit: run(e => fn(Object.fromEntries(new FormData(e.target))))}, fields, el('button', {}, submit));

const day = d => new Date(d + 'T12:00').toLocaleDateString('ru', {day: 'numeric', month: 'long', year: 'numeric'});
const todayISO = () => new Date(Date.now() + 5 * 3600e3).toISOString().slice(0, 10);  // UTC+5, как на сервере
const num = v => Number(v).toLocaleString('ru');
const budget = x => (+x.budget_min === +x.budget_max ? num(x.budget_min) : `${num(x.budget_min)} – ${num(x.budget_max)}`) + ' ' + x.currency;
const STATUS = {OPEN: 'Ждёт жеребьёвки', DRAWN: 'Жеребьёвка прошла', GIFT_EXCHANGE: 'Обмен подарками', COMPLETED: 'Завершена', CANCELLED: 'Отменена'};
const badge = (text, cls = '') => el('span', {class: 'badge ' + cls}, text);

function setBack(fn) {
  back = fn;
  const b = tg?.initData ? tg.BackButton : null;
  if (b) fn ? b.show() : b.hide();
}
tg?.BackButton?.onClick(run(async () => back?.()));
function screen(onBack, ...nodes) {
  clearInterval(timer); setBack(onBack);
  view.replaceChildren(...[onBack && !tg?.initData && btn('← Назад', onBack, 'ghost small'), ...nodes].flat().filter(Boolean));
}
const loading = (text = 'Загружаем…') => view.replaceChildren(el('div', {class: 'loader', role: 'status'}, el('div', {class: 'spin'}), text));
function problem(title, text, retry) { nav.hidden = true; screen(null, el('h1', {}, title), card(text), retry && btn('Попробовать ещё раз', retry, 'primary')) }
window.onAuthLost = () => problem('Тайный Санта', auth.error);
async function guard(fn, retry) { try { await fn() } catch (x) { if (auth.state === 'authenticated') problem('Упс', x.message, retry) } }

// ---------- мои группы ----------
async function home() {
  gid = null; nav.hidden = true; loading();
  await guard(async () => {
    const groups = await api('/groups'), u = auth.user;
    screen(null,
      el('div', {class: 'row'}, el('h1', {}, 'Ваши Тайные Санты'), el('button', {type: 'button', class: 'plain', 'aria-label': 'Профиль', onclick: run(profile)}, avatar(u))),
      groups.length ? groups.map(x => el('button', {type: 'button', class: 'card group', onclick: run(() => openGroup(x.id))},
        el('div', {class: 'row'}, el('b', {}, x.name), badge(STATUS[x.status], x.status)), el('span', {class: 'sub'}, `${budget(x)} · участников: ${x.participants}`)))
        : [tree(0, 0), card('Вы ещё не состоите ни в одной группе Тайного Санты.')],
      btn('Новая группа', createScreen, 'primary'));
  }, home);
}
async function profile() {
  const f = form([field('Ваше имя', 'name', {value: auth.user.display_name, maxlength: 40}), el('label', {}, 'Аватар', el('input', {name: 'photo', type: 'file', accept: 'image/*'}))], 'Сохранить профиль', async d => {
    await api('/me', 'PUT', {name: d.name.trim(), avatar: d.photo?.size ? await shrink(d.photo) : null}); auth.user = (await api('/auth/me')).user; await home() });
  screen(home, el('h1', {}, 'Профиль'), f, btn('Удалить аккаунт', async () => {
    if (await ask('Удалить аккаунт и все данные?')) { await api('/me', 'DELETE'); auth.token = ''; problem('Аккаунт удалён', 'Спасибо, что были с нами!') } }, 'ghost'));
}

// ---------- создание и настройки ----------
function groupFields(x = {}, locked = false) {
  const lock = locked ? {disabled: ''} : {};
  const money = (label, name) => field(label, name, {type: 'number', value: x[name] || '', min: '0.01', step: '0.01', inputmode: 'decimal', ...lock});
  const cur = select('Валюта', 'currency', [['KZT', 'KZT ₸'], ['USD', 'USD $'], ['EUR', 'EUR €']], x.currency || 'KZT'); if (locked) cur.querySelector('select').disabled = true;
  return [field('Название группы', 'name', {value: x.name || '', maxlength: 100}), money('Бюджет от', 'budget_min'), money('Бюджет до', 'budget_max'), cur,
    field('Дата жеребьёвки', 'draw_date', {type: 'date', value: x.draw_date || '', ...(x.draw_date ? {} : {min: todayISO()}), ...lock}),
    field('Дата вручения', 'exchange_date', {type: 'date', value: x.exchange_date || '', ...(x.exchange_date ? {} : {min: todayISO()})})];
}
function checkGroup(d, draw) {
  if (d.name !== undefined && !d.name.trim()) throw new Error('Введите название группы');
  if (d.budget_min && +d.budget_max < +d.budget_min) throw new Error('Максимальный бюджет меньше минимального');
  if (d.draw_date && !draw && d.draw_date < todayISO()) throw new Error('Дата жеребьёвки уже прошла');
  if (d.exchange_date < (d.draw_date || draw)) throw new Error('Вручение не может быть раньше жеребьёвки');
}
async function createScreen() {
  screen(home, el('h1', {}, 'Новая группа'), form(groupFields(), 'Создать группу', async d => { checkGroup(d); await openGroup((await api('/groups', 'POST', d)).id) }));
}
function settings() {
  const open = g.status === 'OPEN';
  const f = form(groupFields(g, !open), 'Сохранить', async d => { checkGroup(d, g.draw_date); await api('/groups/' + gid, 'PATCH', d); await load() });
  screen(load, el('h1', {}, 'Настройки группы'), !open && card('После жеребьёвки можно менять только название и дату вручения.'), f,
    open && btn('Отменить группу', async () => { if (await ask('Отменить группу? Участники больше не смогут вступать.')) { await api(`/groups/${gid}/cancel`, 'POST'); await load() } }, 'ghost'));
  nav.hidden = true;
}

// ---------- приглашения ----------
async function inviteScreen() {
  let {url} = await api(`/groups/${gid}/invitations/current`);
  if (!url) url = (await api(`/groups/${gid}/invitations`, 'POST')).url;
  const share = async () => {
    const text = 'Вступай в Тайного Санту: ' + g.name;
    if (tg?.initData) tg.openTelegramLink(`https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(text)}`);
    else if (navigator.share) await navigator.share({url, text}).catch(() => {});
    else await copy();
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(url) } catch { input.select(); if (!document.execCommand('copy')) return say('Выделите ссылку и скопируйте вручную') }
    say('Ссылка скопирована');
  };
  const input = el('input', {readonly: '', 'aria-label': 'Ссылка-приглашение'}); input.value = url;
  screen(load, el('h1', {}, 'Пригласить друзей'), card(input, btn('Поделиться', share), btn('Скопировать ссылку', copy, 'ghost')),
    btn('Отозвать и выпустить новую', async () => { if (await ask('Старая ссылка перестанет работать. Продолжить?')) { await api(`/groups/${gid}/invitations`, 'POST'); await inviteScreen() } }, 'ghost'),
    btn('Отозвать ссылку', async () => { if (await ask('Отозвать ссылку? По ней никто не сможет вступить.')) { await api(`/groups/${gid}/invitations/current`, 'DELETE'); await load() } }, 'ghost'));
  nav.hidden = true;
}
async function preview(token) {
  nav.hidden = true; loading('Проверяем приглашение…');
  await guard(async () => {
    const p = await api('/invitations/' + encodeURIComponent(token));
    if (p.already_member) return openGroup(p.group_id);
    const x = p.group;
    screen(home, el('h1', {}, 'Вас пригласили!'), card(el('h2', {}, x.name), el('p', {}, 'Бюджет: ' + budget(x)), el('p', {}, 'Жеребьёвка: ' + day(x.draw_date)),
      el('p', {}, 'Вручение: ' + day(x.exchange_date)), el('p', {}, 'Участников: ' + x.participants)),
      btn('Вступить в группу', async () => openGroup((await api(`/invitations/${encodeURIComponent(token)}/join`, 'POST')).group_id), 'primary'),
      btn('Не сейчас', home, 'ghost'));
  }, () => preview(token));
}

// ---------- группа ----------
function tree(lit, total) {
  const tiers = [[262,360,128],[196,292,102],[132,222,76],[74,152,50]];
  const spots = [[100,330],[205,300],[128,255],[188,205],[132,160],[165,112]];
  const n = Math.min(total || 6, 6), on = total ? Math.round(lit / total * n) : 0;
  const s = document.createElement('div');
  s.innerHTML = `<svg class="tree" viewBox="0 0 320 400" role="img" aria-label="Куплено подарков: ${+lit} из ${+total}">
  <defs><linearGradient id="gl" x2="1" y2="1"><stop stop-color="#7fd3ab"/><stop offset=".45" stop-color="#1f7a55"/><stop offset="1" stop-color="#0e4a34"/></linearGradient>
  <radialGradient id="w"><stop stop-color="#ffd877"/><stop offset="1" stop-color="#ffd877" stop-opacity="0"/></radialGradient></defs>
  ${tiers.map(([t,b,w]) => `<path d="M160 ${t-24}Q${160+w*.3} ${b-50} ${160+w} ${b}Q${160+w*.5} ${b+22} 160 ${b}Q${160-w*.5} ${b+30} ${160-w} ${b+6}Q${160-w*.35} ${b-45} 160 ${t-24}Z" fill="url(#gl)" stroke="#d9fff0" stroke-opacity=".7"/>`).join('')}
  <path d="M160 18l8 17 19 3-14 13 4 19-17-10-17 10 4-19-14-13 19-3z" fill="#ffd877"/><rect x="146" y="372" width="28" height="22" rx="6" fill="url(#gl)"/>
  ${spots.slice(0,n).map(([x,y],i) => i < on ? `<circle cx="${x}" cy="${y}" r="24" fill="url(#w)"/><circle cx="${x}" cy="${y}" r="8" fill="#fff3cc"/>` : `<circle cx="${x}" cy="${y}" r="8" fill="#fff3" stroke="#fffa"/>`).join('')}</svg>`;
  return s;
}
function wishes(w, mine) {
  const items = w.items.map(i => card(i.has_photo && wishPhoto(i.id), el('div', {class: 'row'}, el('div', {class: 'grow'}, el('b', {}, i.title), i.note && el('p', {class: 'sub'}, i.note),
    el('div', {class: 'chips'}, i.links.filter(l => /^https?:\/\//.test(l)).map(l => el('a', {class: 'chip', href: l, target: '_blank', rel: 'noopener noreferrer'}, '🔗 ' + host(l))))),
    mine && btn('Удалить', async () => { if (await ask('Удалить желание?')) { await api('/wishes/' + i.id, 'DELETE'); await load() } }, 'ghost small'))));
  return items.length ? items : [card('Пока пусто')];
}
function wishForm() {
  const preview = el('img', {class: 'wish-photo', alt: 'Выбранное фото', hidden: ''});
  const file = el('input', {type: 'file', accept: 'image/*'});
  let photo = null;
  file.onchange = run(async () => { photo = null; preview.hidden = true; if (!file.files[0]) return; photo = await compress(file.files[0]); preview.src = photo; preview.hidden = false });
  const link = n => field(n ? 'Ещё ссылка' : 'Ссылка на товар', 'link' + n, {optional: true, inputmode: 'url', placeholder: 'https://…', maxlength: 500});
  const more = el('div', {});
  let count = 1;
  const add = el('button', {type: 'button', class: 'ghost small', onclick: () => { more.append(link(count++)); if (count === 3) add.hidden = true }}, '+ ещё ссылка');
  return form([field('Что хочу', 'title', {maxlength: 100}), field('Комментарий', 'note', {optional: true, maxlength: 300}),
    el('label', {}, 'Фото', file), preview, link(0), more, add], 'Добавить желание', async d => {
    await api(`/groups/${gid}/wishes`, 'POST', {title: d.title, note: d.note, links: links([d.link0, d.link1, d.link2].join(' ')), photo}); await load() });
}
function assistant(mode) {
  const out = el('div', {class: 'answer', 'aria-live': 'polite'});
  const text = el('input', {maxlength: 300, placeholder: mode === 'gift' ? 'Что ещё знаете о человеке?' : 'Например: люблю кофе, книги и футбол'});
  const id = gid;
  return card(el('h2', {}, '✨ ИИ-помощник'), el('p', {class: 'sub'}, mode === 'gift' ? 'Подскажет идеи подарка в рамках бюджета' : 'Поможет придумать, что попросить у Санты'),
    text, btn(mode === 'gift' ? 'Подсказать подарок' : 'Подсказать желания', async () => {
      out.textContent = 'Думаю… это займёт несколько секунд';
      try { out.textContent = (await api(`/groups/${id}/ai`, 'POST', {mode, text: text.value})).answer } catch (e) { out.textContent = ''; throw e }
    }), out);
}
async function openGroup(id) { gid = id; tab = 'tree'; loading(); await load() }
async function load() { await guard(async () => { g = await api('/groups/' + gid); await render() }, load) }
async function render() {
  const cancelled = g.status === 'CANCELLED';
  nav.hidden = cancelled; if (cancelled) tab = 'tree';
  nav.replaceChildren(...[['tree','Группа'],['wish','Письмо'],['gift','Подарок'],['chat','Санта']].map(([k, t]) => {
    const b = btn(t, async () => { tab = k; await load() }); if (k === tab) b.setAttribute('aria-current', 'page'); return b }));
  if (tab === 'chat') return chat('santa');
  const head = el('div', {class: 'row'}, el('h1', {}, g.name), g.is_owner && !cancelled && g.status !== 'COMPLETED' && btn('⋯', settings, 'ghost small'));
  const out = [head];
  if (tab === 'tree') {
    const p = g.progress;
    out.push(card(el('div', {class: 'row'}, badge(STATUS[g.status], g.status)), el('p', {class: 'big'}, budget(g)),
      el('p', {class: 'big'}, '🎁 ' + day(g.exchange_date)), el('p', {class: 'sub'}, 'Жеребьёвка: ' + day(g.draw_date))));
    if (g.is_owner && g.status === 'OPEN') out.push(btn('Пригласить друзей', inviteScreen, 'primary'));
    if (g.status !== 'OPEN' && !cancelled) out.push(tree(p.bought, p.total), el('div', {class: 'stats'}, [['Куплено', `${p.bought} из ${p.total}`], ['Получено', `${p.received} из ${p.total}`]].map(([a, b]) => card(a, el('b', {}, b)))));
    out.push(el('h2', {}, `Участники · ${g.members.length}`), card(g.members.map(m => el('div', {class: 'row member'},
      el('div', {class: 'left'}, avatar(m), m.name, m.role === 'OWNER' && badge('Организатор')),
      g.is_owner && g.status === 'OPEN' && m.role !== 'OWNER' && btn('Убрать', async () => { if (await ask(`Убрать участника ${m.name}?`)) { await api(`/groups/${gid}/members/${m.id}`, 'DELETE'); await load() } }, 'ghost small')))));
    if (g.status === 'OPEN') out.push(card(`Жеребьёвка пройдёт автоматически ${day(g.draw_date)} в 20:00`, g.draw_error && el('p', {}, g.draw_error)));
    const rv = g.reveal;
    if (rv.pairs) out.push(el('h2', {}, 'Кто кому дарил'), ...rv.pairs.map((x, i) => el('div', {class: 'card reveal', style: `animation-delay:${i * .45}s`}, `🎅 ${x.giver}  →  🎁 ${x.receiver}`)));
    else if (rv.open) out.push(card(`Раскрыть, кто кому дарил? Голосов: ${rv.votes} из ${rv.need}`),
      rv.voted ? card('✓ Ваш голос учтён') : btn('Голосую за раскрытие', async () => { await api(`/groups/${gid}/reveal`, 'POST'); await load() }, 'primary'));
    if (g.is_owner && g.status === 'OPEN') {
      const people = g.members.map(m => [m.id, m.name]), nm = id => g.members.find(m => m.id === id)?.name;
      out.push(el('h2', {}, 'Исключения'), ...g.exclusions.map(x => card(el('div', {class: 'row'}, `${nm(x.a)} и ${nm(x.b)} не дарят друг другу`, btn('Убрать', async () => { await api(`/groups/${gid}/exclusions/${x.a}/${x.b}`, 'DELETE'); await load() }, 'ghost small')))),
        form([select('Участник', 'a', people), select('Не дарит участнику (и наоборот)', 'b', people)], 'Добавить исключение', async d => { await api(`/groups/${gid}/exclusions`, 'POST', d); await load() }),
        btn('Запустить жеребьёвку', async () => { if (await ask('Провести жеребьёвку? После неё состав и бюджет закрепятся.')) { await api(`/groups/${gid}/draw`, 'POST'); tab = 'gift'; await load() } }, 'primary'));
    }
    if (!g.is_owner && g.status === 'OPEN') out.push(btn('Выйти из группы', async () => { if (await ask('Выйти из группы?')) { await api(`/groups/${gid}/membership/me`, 'DELETE'); await home() } }, 'ghost'));
  } else if (tab === 'wish') {
    const w = g.my_wishlist;
    out.push(el('h2', {}, 'Моё письмо Санте'), ...wishes(w, true), wishForm(), assistant('wish'),
      form([field('Что не дарить', 'stoplist', {value: w.stoplist, optional: true}), field('Размеры', 'sizes', {value: w.sizes, optional: true})], 'Сохранить', async d => { await api(`/groups/${gid}/about`, 'PUT', d); await load() }));
  } else {
    const r = g.recipient;
    if (!r) out.push(card('Получатель появится после жеребьёвки'));
    else out.push(el('h2', {}, 'Вы дарите: ' + r.name), ...wishes(r.wishlist), assistant('gift'), card('Не дарить: ' + (r.wishlist.stoplist || '—')), card('Размеры: ' + (r.wishlist.sizes || '—')),
      r.bought ? card('✓ Подарок куплен') : btn('Подарок куплен', async () => { await api(`/groups/${gid}/bought`, 'POST'); await load() }),
      btn('Написать анонимно', () => chat('recipient'), 'ghost'),
      g.received ? card('✓ Вы получили свой подарок') : btn('Я получил подарок', async () => { if (await ask('Подарок уже у вас?')) { await api(`/groups/${gid}/received`, 'POST'); await load() } }, 'ghost'));
  }
  screen(home, out);
}
async function chat(side) {
  const leave = side === 'recipient' ? load : home;
  if (!g.recipient) return screen(leave, el('h1', {}, 'Санта-почта'), card('Чат откроется после жеребьёвки'));
  const list = el('div', {class: 'chat'});
  const refresh = async () => { const m = await api(`/groups/${gid}/chat/${side}`); list.replaceChildren(...m.map(x => el('div', {class: x.mine ? 'msg mine' : 'msg'}, x.text))) };
  await refresh();
  screen(leave, el('h1', {}, side === 'santa' ? 'Ваш Тайный Санта' : g.recipient.name),
    el('p', {class: 'sub'}, side === 'santa' ? 'Кто это, пока секрет' : 'Получатель не видит вашего имени'), list,
    form([field('Сообщение', 'text', {maxlength: 1000})], 'Отправить', async d => { await api(`/groups/${gid}/chat/${side}`, 'POST', d); view.querySelector('[name=text]').value = ''; await refresh() }));
  timer = setInterval(() => refresh().catch(() => {}), 4000);
}

async function start() {
  nav.hidden = true; loading('Входим через Telegram…');
  await signIn();
  if (auth.state !== 'authenticated') return problem('Тайный Санта', auth.error, auth.state === 'error' && start);
  api('/ping').catch(() => {});
  const invite = inviteParam();
  invite ? await preview(invite) : await home();
}
start();
