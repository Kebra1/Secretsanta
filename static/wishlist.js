// Экраны вишлиста: мои желания, форма желания, желания получателя. Помощники (el, btn, screen…) из app.js.
const photos = new Map();
const wishApi = () => `/groups/${gid}/wishlist`;
function wishPhoto(item) {
  const img = el('img', {class: 'wish-photo', alt: 'Фото: ' + item.title}), key = item.id;
  if (!photos.has(key)) photos.set(key, api(`${wishApi()}/items/${item.id}/photo`).then(r => r.photo));
  photos.get(key).then(src => img.src = src).catch(() => { photos.delete(key); img.remove() });
  return img;
}
const host = link => { try { return new URL(link).hostname.replace(/^www\./, '') } catch { return 'Ссылка' } };
function normalizeLink(text) {
  const v = (text || '').trim(); if (!v) return '';
  const url = /^[a-z][a-z0-9+.-]*:/i.test(v) ? v : 'https://' + v;
  if (!/^https?:\/\/[^\s/]+\S*$/i.test(url)) throw new Error('Ссылка должна начинаться с http:// или https://');
  return url.replace(/^https?/i, s => s.toLowerCase());
}
function wishCard(item, ...actions) {
  const all = [item.url, ...item.extra_links].filter(l => /^https?:\/\//.test(l));
  return card(item.has_photo && wishPhoto(item), el('div', {class: 'grow'}, el('b', {}, item.title), item.comment && el('p', {class: 'sub multiline'}, item.comment),
    el('div', {class: 'chips'}, all.map(l => el('a', {class: 'chip', href: l, target: '_blank', rel: 'noopener noreferrer'}, host(l))))),
    actions.some(Boolean) && el('div', {class: 'actions'}, actions));
}
function area(label, name, value, max, placeholder) {
  const t = el('textarea', {name, maxlength: max, rows: 3, placeholder}); t.value = value; return el('label', {}, label, t);
}

// Блок «для Санты» сохраняется сам; черновик не теряется при переходах и сбоях связи
const drafts = new Map();
let saving = Promise.resolve();
function saveAbout(group, status) {
  saving = saving.then(async () => {
    const draft = drafts.get(group); if (!draft) return;
    status.textContent = 'Сохраняем…';
    try {
      const path = `/groups/${group}/wishlist/me`, {address, ...about} = draft, kept = cache.get(path);
      if (Object.keys(about).length) await api(path, 'PATCH', about);
      if (address !== undefined && address.trim() !== kept?.address) await api(path + '/address', 'PUT', {address: address.trim()});
      if (drafts.get(group) === draft) drafts.delete(group);
      if (kept) Object.assign(kept, about, address === undefined ? {} : {address: address.trim()});
      if (!drafts.has(group)) { status.textContent = '✓ Все изменения сохранены'; toast('Изменения сохранены') }
    } catch (e) { status.textContent = 'Не сохранено: ' + e.message }
  });
  return saving;
}
const splitDont = text => (text || '').split(/[\n,;]+/).map(t => t.trim()).filter(Boolean);
const dontList = (items, remove) => el('ul', {class: 'dont-list'}, items.map((t, n) => el('li', {}, ico('nogift'), el('span', {class: 'grow'}, t),
  remove && el('button', {type: 'button', class: 'ghost small', 'aria-label': 'Убрать: ' + t, onclick: () => remove(n)}, '✕'))));

// три отдельных блока (не дарить, размеры, доставка) с одной общей кнопкой сохранения
const block = (icon, title, ...kids) => el('section', {class: 'card block'}, title2(icon, title), kids.flat());
function aboutForm(w, onCount, ro) {
  const group = w.group_id, value = {dont_gift: w.dont_gift, sizes: w.sizes, address: w.address, ...drafts.get(group)};
  let items = splitDont(value.dont_gift), wait;
  const status = el('p', {class: 'save-status', role: 'status'}, 'Сохраняется автоматически');
  const list = el('div', {});
  const input = el('input', {name: 'dont_new', maxlength: 150, placeholder: 'Например: парфюм', enterkeyhint: 'done', autocomplete: 'off', 'aria-label': 'Что не дарить'});
  const extra = area('Напишите размеры или другие подсказки', 'sizes', value.sizes, 100, 'Например: футболка размера M, обувь 42 размера');
  const address = area('Адрес доставки (по желанию)', 'address', value.address, 300, 'Город, улица, дом, квартира, телефон для курьера');
  const all = () => [...items, ...splitDont(input.value)];  // набранное, но ещё не добавленное, тоже сохраняется
  const read = () => ({...(ro ? {} : {dont_gift: all().join('\n'), sizes: extra.querySelector('textarea').value}), address: address.querySelector('textarea').value});
  const now = () => { clearTimeout(wait); return saveAbout(group, status) };
  const touch = delay => {
    const next = read();
    if (next.dont_gift?.length > 1000) { status.textContent = 'Список «не дарить» слишком длинный: уберите лишнее'; return }
    drafts.set(group, next); status.textContent = 'Печатаете…'; clearTimeout(wait); wait = setTimeout(now, delay);
  };
  const paint = () => {
    list.replaceChildren(items.length ? dontList(items, ro ? null : n => { items.splice(n, 1); paint(); touch(0) }) : '');
    onCount?.(items.length);
  };
  const push = () => {
    if (!splitDont(input.value).length) return input.focus();
    if (all().join('\n').length > 1000) return say('Список слишком длинный: уберите лишнее');
    items = all(); input.value = ''; paint(); touch(0); input.focus();
  };
  input.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); push() } };
  const done = el('button', {class: 'primary'}, ico('check'), 'Сохранить');
  const node = el('form', {class: 'about', oninput: () => touch(1500), onchange: () => { if (drafts.has(group)) now() },
    onsubmit: run(async () => { if (!ro && splitDont(input.value).length) push(); drafts.set(group, read()); await now() })},
    block('nogift', ro ? 'Пожалуйста, не дарите' : 'Что не дарить', ro ? (items.length ? list : el('p', {}, '—'))
      : [el('p', {class: 'sub'}, 'То, что вам точно не нужно. Добавляйте по одному.'), el('div', {class: 'add-row'}, input, el('button', {type: 'button', class: 'add', 'aria-label': 'Добавить в «не дарить»', onclick: push}, '+')), list]),
    block('scroll', 'Размеры и подсказки', ro ? el('p', {class: 'multiline'}, w.sizes || '—') : extra),
    block('gift', 'Доставка', address, el('p', {class: 'date-hint'}, 'Адрес увидит только ваш Тайный Санта после жеребьёвки. Организатор и другие участники в приложении его не видят.')),
    status, done);
  paint();
  if (drafts.has(group)) saveAbout(group, status);
  return node;
}

// незаконченное желание переживает перезагрузку приложения (пока искали ссылку в магазине)
const wishKey = () => 'wishDraft:' + auth.user.id;  // внутри: по одному черновику на группу
const wishDrafts = () => { try { const d = JSON.parse(localStorage.getItem(wishKey())) || {}; return d.gid ? {[d.gid]: d} : d } catch { return {} } };  // d.gid: прежний формат
const wishDraft = group => wishDrafts()[group];
function storeWishes(all) { localStorage.setItem(wishKey(), JSON.stringify(all)) }
function keepWish(draft) {
  const all = wishDrafts();
  try { storeWishes({...all, [draft.gid]: draft}) }
  catch { try { storeWishes({...all, [draft.gid]: {...draft, photo: undefined}}) } catch {} }
}
function forgetWish(group) {  // без группы: все черновики (удаление аккаунта)
  try { if (!group) return localStorage.removeItem(wishKey()); const all = wishDrafts(); delete all[group]; storeWishes(all) } catch {}
}
function leaveWish(group) { const d = wishDraft(group); if (d) keepWish({...d, open: false}) }
async function restoreWish() {  // вернулись во вкладку «Хочу»: открываем незаконченную форму
  const group = gid, d = wishDraft(group); if (!d?.open) return;
  const w = cache.get(wishApi() + '/me'); if (!w?.editable) return;
  const item = d.id ? w.items.find(i => i.id === d.id) : undefined;
  if (d.id && !item) return forgetWish(group);
  wishForm(item, d);
}
async function resumeWish() {  // при запуске: вернуть на форму, если её закрыли час назад или меньше
  const d = Object.values(wishDrafts()).filter(x => x?.open).sort((a, b) => b.at - a.at)[0];
  if (!d || Date.now() - d.at > 3600e3) return false;
  try {
    g = await api('/groups/' + d.gid); cache.set('/groups/' + d.gid, g); gid = d.gid; tab = 'wish';
    const w = await api(wishApi() + '/me'), item = d.id ? w.items.find(i => i.id === d.id) : undefined;
    if (!w.editable || d.id && !item) throw 0;
    nav.hidden = false; paintNav(); wishForm(item, d); return true;
  } catch { forgetWish(d.gid); return false }
}

async function myWishlist(saved = '', soft) {
  await guard(async () => {
    await saving;
    const w = await read(wishApi() + '/me', soft), ro = !w.editable, n = w.items.length;
    const move = async (index, step) => { const ids = w.items.map(i => i.id); [ids[index], ids[index + step]] = [ids[index + step], ids[index]]; await api(wishApi() + '/me/order', 'PUT', {ids}); await myWishlist() };
    const list = w.items.map((item, k) => wishCard({...item, title: `${k + 1}. ${item.title}`},
      !ro && btn('Изменить', () => wishForm(item), 'ghost small'),
      !ro && btn('Удалить', async () => { if (await ask(`Удалить «${item.title}»?`)) { await api(`${wishApi()}/me/items/${item.id}`, 'DELETE'); await myWishlist('Желание удалено') } }, 'ghost small'),
      !ro && k > 0 && btn('↑', () => move(k, -1), 'ghost small'), !ro && k < n - 1 && btn('↓', () => move(k, 1), 'ghost small')));
    const dontCount = el('b', {}), jump = el('button', {type: 'button', class: 'count', onclick: () => about.scrollIntoView({behavior: 'smooth'})}, dontCount, el('span', {}, 'в «не дарить»'));
    const about = aboutForm(w, k => dontCount.textContent = k, ro);
    const summary = card(el('div', {class: 'counts'}, el('div', {class: 'count'}, el('b', {}, n), el('span', {}, plural(n, 'желание', 'желания', 'желаний'))), jump),
      !ro && el('div', {class: 'meter', 'aria-hidden': 'true'}, el('i', {style: `width:${n * 5}%`})),
      !ro && el('p', {class: 'sub'}, n < 20 ? `Можно добавить ещё ${20 - n}` : 'Список полон: 20 из 20'));
    const d = wishDraft(w.group_id), unfinished = !ro && d && (d.title || d.comment || d.link0) &&
      card(el('b', {}, 'Есть незаконченное желание'), el('p', {class: 'sub'}, d.title || d.comment || d.link0),
        btn('Продолжить', () => wishForm(w.items.find(i => i.id === d.id), d), 'primary'), btn('Удалить черновик', async () => { forgetWish(w.group_id); await myWishlist() }, 'ghost'));
    screen(g.status === 'CANCELLED' ? async () => { tab = 'tree'; await load() } : home,
      el('h1', {}, 'Мои желания'), el('p', {class: 'on-red'}, w.group_name),
      saved && el('div', {class: 'card ok', role: 'status'}, saved), ro && card('Наступил день вручения или группа закрыта: желания можно только читать.'),
      unfinished, summary,
      title2('gift', 'Хочу получить'),
      n ? list : card(el('b', {}, 'Список пока пуст.'), el('p', {class: 'sub'}, 'Добавьте то, что порадует вас: ваш Санта увидит это после жеребьёвки.')),
      !ro && n < 20 && btn('Добавить желание', () => wishForm(undefined, unfinished && !d.id ? d : undefined), 'primary', 'plus'),
      about, !ro && assistant('wish'));
  }, () => myWishlist());
}

function wishForm(item, restored) {
  let photo = restored?.photo;  // undefined: фото не меняли
  const saved = (key, fallback) => restored ? restored[key] ?? '' : fallback;
  const preview = el('img', {class: 'wish-photo', alt: 'Выбранное фото', hidden: ''});
  if (photo) { preview.src = photo; preview.hidden = false }
  else if (item?.has_photo && photo !== null) { preview.hidden = false; wishPhoto(item); photos.get(item.id)?.then(src => preview.src = src) }
  const file = el('input', {type: 'file', accept: 'image/*'});
  const drop = el('button', {type: 'button', class: 'ghost small', onclick: () => { photo = null; file.value = ''; preview.hidden = true; drop.hidden = true; remember() }}, 'Убрать фото');
  drop.hidden = preview.hidden;
  file.onchange = run(async () => { if (!file.files[0]) return; photo = await compress(file.files[0]); preview.src = photo; preview.hidden = false; drop.hidden = false; remember() });
  const link = (n, value = '') => field(n ? 'Ещё ссылка' : 'Ссылка на товар', 'link' + n, {optional: true, inputmode: 'url', placeholder: 'https://…', maxlength: 2000, value});
  const extra = restored ? [restored.link1, restored.link2].filter(Boolean) : item?.extra_links || [], more = el('div', {}, extra.map((v, n) => link(n + 1, v)));
  let count = extra.length + 1;
  const add = el('button', {type: 'button', class: 'ghost small', onclick: () => { more.append(link(count++)); add.hidden = count > 2 }}, '+ ещё ссылка');
  add.hidden = count > 2;
  const group = gid, close = async () => { forgetWish(group); await myWishlist() };
  const f = form([field('Название', 'title', {maxlength: 150, value: saved('title', item?.title || '')}), area('Комментарий', 'comment', saved('comment', item?.comment || ''), 500, 'Цвет, модель, пожелания'),
    el('div', {class: 'links'}, link(0, saved('link0', item?.url || '')), more, add), el('label', {class: 'photo'}, 'Фото (необязательно)', file), preview, drop], item ? 'Сохранить' : 'Добавить', async d => {
      if (!d.title.trim()) throw new Error('Введите название');
      const body = {title: d.title, comment: d.comment, url: normalizeLink(d.link0), extra_links: [d.link1, d.link2].map(normalizeLink).filter(Boolean)};
      if (photo !== undefined) body.photo = photo;
      await api(wishApi() + '/me/items' + (item ? '/' + item.id : ''), item ? 'PATCH' : 'POST', body);
      if (item) photos.delete(item.id);
      forgetWish(group); toast(item ? 'Изменения сохранены' : 'Желание добавлено'); await myWishlist();
    });
  function remember() {
    const d = Object.fromEntries(new FormData(f));
    keepWish({gid: group, id: item?.id, title: d.title, comment: d.comment, link0: d.link0, link1: d.link1, link2: d.link2, photo, open: true, at: Date.now()});
  }
  f.classList.add('wish-form');
  f.oninput = remember;
  if (restored) remember();
  screen(async () => { leaveWish(group); await myWishlist() }, el('h1', {}, item ? 'Изменить желание' : 'Новое желание'),
    el('p', {class: 'on-red hint'}, 'Набранное сохранится, даже если свернуть приложение'), f, btn('Отмена', close, 'ghost'));
}

// письмо получателя: показывается прямо на вкладке «Дарю»
function letterItem(item) {
  const links = [item.url, ...item.extra_links].filter(l => /^https?:\/\//.test(l));
  const photo = item.has_photo && wishPhoto(item);
  if (photo) { photo.className = 'thumb'; photo.onclick = () => photo.classList.toggle('open') }
  return el('li', {}, photo, el('div', {class: 'grow'}, el('b', {}, item.title), item.comment && el('p', {class: 'sub multiline'}, item.comment),
    el('div', {class: 'chips'}, links.map(l => el('a', {class: 'chip', href: l, target: '_blank', rel: 'noopener noreferrer'}, host(l))),
      !links.length && el('a', {class: 'chip', href: market(item.title), target: '_blank', rel: 'noopener noreferrer'}, 'Найти на Kaspi'))));
}
function recipientLetter(w) {
  const dont = splitDont(w.dont_gift);
  const copy = async () => { try { await navigator.clipboard.writeText(w.address); say('Адрес скопирован') } catch { say('Выделите адрес и скопируйте вручную') } };
  return el('div', {class: 'card letter'}, title2('scroll', 'Хочет получить'),
    w.items.length ? el('ol', {class: 'wants'}, w.items.map(letterItem)) : el('p', {class: 'sub'}, 'Пока ничего не написано. Можно спросить анонимно или взять идею у помощника.'),
    dont.length > 0 && el('section', {}, el('h3', {}, 'Не дарить'), el('div', {class: 'nos'}, dont.map(t => el('span', {}, t)))),
    w.sizes && el('section', {}, el('h3', {}, 'Размеры и подсказки'), el('p', {class: 'multiline'}, w.sizes)),
    w.address && el('section', {}, el('h3', {}, 'Адрес доставки'), el('p', {class: 'multiline'}, w.address), el('p', {class: 'sub'}, 'Не передавайте адрес другим людям.'),
      btn('Скопировать адрес', copy, 'ghost small')));
}
