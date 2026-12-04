const tg = window.Telegram?.WebApp; tg?.ready(); tg?.expand();
const dev = new URLSearchParams(location.search).get('dev');
const view = document.getElementById('view'), nav = document.getElementById('nav');
let gid = null, g = null, tab = 'tree', timer = null;

async function api(path, method = 'GET', body) {
  const headers = {'Content-Type': 'application/json', 'X-Init-Data': tg?.initData || ''};
  if (dev) headers['X-Dev-User'] = dev;
  const r = await fetch('/api' + path, {method, headers, body: body && JSON.stringify(body)});
  const data = await r.json();
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Проверьте заполненные поля');
  return data;
}
// весь пользовательский текст идёт через textContent, без innerHTML
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k.startsWith('on') ? n[k] = v : n.setAttribute(k, v);
  n.append(...kids.flat().filter(x => x != null && x !== false && x !== '')); return n;
}
const run = fn => async e => { e?.preventDefault(); try { await fn(e) } catch (x) { alert(x.message) } };
const btn = (text, fn, cls = '') => el('button', {type: 'button', class: cls, onclick: run(fn)}, text);
const card = (...k) => el('div', {class: 'card'}, k);
const field = (label, name, type = 'text', req = true) => el('label', {}, label, el('input', {name, type, ...(req ? {required: ''} : {})}));
const form = (fields, submit, fn) => el('form', {onsubmit: run(e => fn(Object.fromEntries(new FormData(e.target))))}, fields, el('button', {}, submit));

function tree(lit, total) {
  const tiers = [[262,360,128],[196,292,102],[132,222,76],[74,152,50]];
  const spots = [[100,330],[205,300],[128,255],[188,205],[132,160],[165,112]];
  const n = Math.min(total || 6, 6), on = total ? Math.round(lit / total * n) : 0;
  const s = document.createElement('div');
  s.innerHTML = `<svg class="tree" viewBox="0 0 320 400" role="img" aria-label="Куплено подарков: ${+lit} из ${+total}">
  <defs><linearGradient id="gl" x2="1" y2="1"><stop stop-color="#e6fff4" stop-opacity=".8"/><stop offset=".35" stop-color="#7fd8b4" stop-opacity=".4"/><stop offset="1" stop-color="#bdf5dd" stop-opacity=".55"/></linearGradient>
  <radialGradient id="w"><stop stop-color="#ffd877"/><stop offset="1" stop-color="#ffd877" stop-opacity="0"/></radialGradient></defs>
  ${tiers.map(([t,b,w]) => `<path d="M160 ${t-24}Q${160+w*.3} ${b-50} ${160+w} ${b}Q${160+w*.5} ${b+22} 160 ${b}Q${160-w*.5} ${b+30} ${160-w} ${b+6}Q${160-w*.35} ${b-45} 160 ${t-24}Z" fill="url(#gl)" stroke="#d9fff0" stroke-opacity=".7"/>`).join('')}
  <path d="M160 18l8 17 19 3-14 13 4 19-17-10-17 10 4-19-14-13 19-3z" fill="#ffd877"/><rect x="146" y="372" width="28" height="22" rx="6" fill="url(#gl)"/>
  ${spots.slice(0,n).map(([x,y],i) => i < on ? `<circle cx="${x}" cy="${y}" r="24" fill="url(#w)"/><circle cx="${x}" cy="${y}" r="8" fill="#fff3cc"/>` : `<circle cx="${x}" cy="${y}" r="8" fill="#fff3" stroke="#fffa"/>`).join('')}</svg>`;
  return s;
}
function wishes(w, mine) {
  const items = w.items.map(i => card(el('div', {class: 'row'}, el('div', {}, el('b', {}, i.title), i.note && el('p', {class: 'sub'}, i.note),
    /^https?:\/\//.test(i.link) && el('a', {href: i.link, target: '_blank', rel: 'noopener noreferrer'}, 'Ссылка')),
    mine && btn('Удалить', async () => { await api('/wishes/' + i.id, 'DELETE'); await load() }, 'ghost small'))));
  return items.length ? items : [card('Пока пусто')];
}
async function home() {
  gid = null; nav.hidden = true; const me = await api('/me');
  view.replaceChildren(el('h1', {}, 'Тайный Санта'), el('p', {class: 'sub'}, `Привет, ${me.name}!`), tree(0, 0),
    ...me.groups.map(x => btn(x.name, () => open(x.id), 'ghost')),
    el('h2', {}, 'Вступить по коду'), form([field('Код приглашения', 'code')], 'Вступить', async d => open((await api('/join/' + encodeURIComponent(d.code.trim()), 'POST')).id)),
    el('h2', {}, 'Новая группа'), form([field('Название', 'name'), field('Бюджет, ₸', 'budget', 'number'), field('Дата жеребьёвки', 'draw_date', 'date'), field('Дата вручения', 'gift_date', 'date')],
      'Создать группу', async d => open((await api('/groups', 'POST', {...d, budget: +d.budget})).id)),
    btn('Удалить аккаунт', async () => { if (confirm('Удалить аккаунт и все данные?')) { await api('/me', 'DELETE'); location.reload() } }, 'ghost'));
}
async function open(id) { gid = id; tab = 'tree'; await load() }
async function load() { g = await api('/groups/' + gid); await render() }
async function render() {
  clearInterval(timer); nav.hidden = false;
  nav.replaceChildren(...[['tree','Ёлка'],['wish','Письмо'],['gift','Подарок'],['chat','Санта']].map(([k, t]) => {
    const b = btn(t, async () => { tab = k; await load() }); if (k === tab) b.setAttribute('aria-current', 'page'); return b }));
  const out = [btn('← Мои группы', home, 'ghost small'), el('h1', {}, g.name), el('p', {class: 'sub'}, `Бюджет ${g.budget} ₸ · вручение ${g.gift_date}`)];
  const p = g.progress;
  if (tab === 'tree') {
    out.push(tree(p.bought, p.total), el('div', {class: 'stats'}, [['Куплено', `${p.bought} из ${p.total}`], ['Получено', `${p.received} из ${p.total}`], ['Людей', g.members.length]].map(([a, b]) => card(a, el('b', {}, String(b))))),
      card('Код приглашения: ', el('b', {}, g.code)), el('h2', {}, 'Участники'), card(g.members.map(m => m.name).join(', ')));
    if (g.is_owner && !g.drawn) {
      const pick = name => el('label', {}, 'Участник', el('select', {name}, g.members.map(m => el('option', {value: m.id}, m.name))));
      const nm = id => g.members.find(m => m.id === id)?.name;
      out.push(el('h2', {}, 'Исключения'), ...g.exclusions.map(x => card(`${nm(x.a)} и ${nm(x.b)} не дарят друг другу`)),
        form([pick('a'), pick('b')], 'Добавить исключение', async d => { await api(`/groups/${gid}/exclusions`, 'POST', {a: +d.a, b: +d.b}); await load() }),
        btn('Запустить жеребьёвку', async () => { await api(`/groups/${gid}/draw`, 'POST'); tab = 'gift'; await load() }));
    }
  } else if (tab === 'wish') {
    const w = g.my_wishlist;
    out.push(el('h2', {}, 'Моё письмо Санте'), ...wishes(w, true),
      form([field('Что хочу', 'title'), field('Комментарий', 'note', 'text', false), field('Ссылка', 'link', 'url', false)], 'Добавить желание', async d => { await api(`/groups/${gid}/wishes`, 'POST', d); await load() }));
    const f = form([field('Что не дарить', 'stoplist', 'text', false), field('Размеры', 'sizes', 'text', false)], 'Сохранить', async d => { await api(`/groups/${gid}/about`, 'PUT', d); await load() });
    f.elements.stoplist.value = w.stoplist; f.elements.sizes.value = w.sizes; out.push(f);
  } else if (tab === 'gift') {
    const r = g.recipient;
    if (!r) out.push(card('Получатель появится после жеребьёвки'));
    else out.push(el('h2', {}, 'Вы дарите: ' + r.name), ...wishes(r.wishlist), card('Не дарить: ' + (r.wishlist.stoplist || '—')), card('Размеры: ' + (r.wishlist.sizes || '—')),
      r.bought ? card('✓ Подарок куплен') : btn('Подарок куплен', async () => { await api(`/groups/${gid}/bought`, 'POST'); await load() }),
      btn('Написать анонимно', () => chat('recipient'), 'ghost'));
    if (r) out.push(g.received ? card('✓ Вы получили свой подарок') : btn('Я получил подарок', async () => { if (confirm('Подарок уже у вас?')) { await api(`/groups/${gid}/received`, 'POST'); await load() } }, 'ghost'));
  } else return chat('santa');
  view.replaceChildren(...out);
}
async function chat(side) {
  clearInterval(timer);
  if (!g.recipient) return view.replaceChildren(el('h1', {}, 'Санта-почта'), card('Чат откроется после жеребьёвки'));
  const list = el('div', {style: 'display:flex;flex-direction:column;gap:8px'});
  const refresh = async () => { const m = await api(`/groups/${gid}/chat/${side}`); list.replaceChildren(...m.map(x => el('div', {class: x.mine ? 'msg mine' : 'msg'}, x.text))) };
  await refresh();
  view.replaceChildren(el('h1', {}, side === 'santa' ? 'Ваш Тайный Санта' : g.recipient.name),
    el('p', {class: 'sub'}, side === 'santa' ? 'Кто это, пока секрет' : 'Получатель не видит вашего имени'), list,
    form([field('Сообщение', 'text')], 'Отправить', async d => { await api(`/groups/${gid}/chat/${side}`, 'POST', d); document.querySelector('[name=text]').value = ''; await refresh() }));
  timer = setInterval(() => refresh().catch(() => {}), 4000);
}
(async () => {
  try { const code = tg?.initDataUnsafe?.start_param; code ? await open((await api('/join/' + encodeURIComponent(code), 'POST')).id) : await home() }
  catch (x) { view.replaceChildren(el('h1', {}, 'Тайный Санта'), card(x.message)) }
})();
