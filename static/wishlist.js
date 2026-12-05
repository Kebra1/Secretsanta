// Экраны вишлиста: моё письмо, форма желания, письмо получателя. Помощники (el, btn, screen…) из app.js.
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

// «Не дарить» и размеры сохраняются сами; черновик не теряется при переходах и сбоях связи
const drafts = new Map();
let saving = Promise.resolve();
function saveAbout(group, status) {
  saving = saving.then(async () => {
    const draft = drafts.get(group); if (!draft) return;
    status.textContent = 'Сохраняем…';
    try {
      await api(`/groups/${group}/wishlist/me`, 'PATCH', draft);
      if (drafts.get(group) === draft) drafts.delete(group);
      const kept = cache.get(`/groups/${group}/wishlist/me`); if (kept) Object.assign(kept, draft);
      status.textContent = '✓ Сохранено';
    } catch (e) { status.textContent = 'Не сохранено: ' + e.message }
  });
  return saving;
}
const splitDont = text => (text || '').split(/[\n,;]+/).map(t => t.trim()).filter(Boolean);
const dontList = (items, remove) => el('ul', {class: 'dont-list'}, items.map((t, n) => el('li', {}, ico('nogift'), el('span', {class: 'grow'}, t),
  remove && el('button', {type: 'button', class: 'ghost small', 'aria-label': 'Убрать: ' + t, onclick: () => remove(n)}, '✕'))));

function aboutForm(w, onCount) {
  const group = w.group_id, value = {dont_gift: w.dont_gift, sizes: w.sizes, ...drafts.get(group)};
  let items = splitDont(value.dont_gift), wait;
  const status = el('p', {class: 'save-status', role: 'status'}, items.length || value.sizes ? '✓ Сохранено' : 'Сохраняется автоматически');
  const heading = el('b', {}), list = el('div', {});
  const add = field('Что не дарить', 'dont_new', {optional: true, maxlength: 150, placeholder: 'Например: парфюм', enterkeyhint: 'done', autocomplete: 'off'});
  const input = add.querySelector('input');
  const sizes = field('Размеры', 'sizes', {value: value.sizes, optional: true, maxlength: 100, placeholder: 'Например: футболка M, обувь 42'});
  const all = () => [...items, ...splitDont(input.value)];  // набранное, но ещё не добавленное, тоже сохраняется
  const read = () => ({dont_gift: all().join('\n'), sizes: sizes.querySelector('input').value});
  const now = () => { clearTimeout(wait); return saveAbout(group, status) };
  const touch = delay => {
    const next = read();
    if (next.dont_gift.length > 1000) { status.textContent = 'Список «не дарить» слишком длинный: уберите лишнее'; return }
    drafts.set(group, next); status.textContent = 'Печатаете…'; clearTimeout(wait); wait = setTimeout(now, delay);
  };
  const paint = () => {
    heading.textContent = items.length ? `Уже в списке: ${items.length}` : 'Список пока пуст';
    list.replaceChildren(dontList(items, n => { items.splice(n, 1); paint(); touch(0) }));
    onCount?.(items.length);
  };
  const push = () => {
    if (!splitDont(input.value).length) return input.focus();
    if (all().join('\n').length > 1000) return say('Список слишком длинный: уберите лишнее');
    items = all(); input.value = ''; paint(); touch(0); input.focus();
  };
  const node = el('form', {onsubmit: e => { e.preventDefault(); push() }, oninput: () => touch(800), onchange: () => { if (drafts.has(group)) now() }},
    heading, list, status, add, el('button', {}, ico('plus'), 'Добавить в «не дарить»'), sizes);
  paint();
  if (drafts.has(group)) saveAbout(group, status);
  return node;
}

// адрес необязателен и виден только тому, кто дарит этому человеку
function addressForm(w) {
  const box = area('Адрес доставки (по желанию)', 'address', w.address, 300, 'Город, улица, дом, квартира, телефон для курьера');
  const status = el('p', {class: 'save-status', role: 'status', ...(w.address ? {} : {hidden: ''})}, '✓ Адрес сохранён');
  const remove = btn('Удалить адрес', async () => { if (await ask('Удалить адрес?')) await keep('') }, 'ghost');
  remove.hidden = !w.address;
  const keep = async value => {
    const r = await api(`/groups/${w.group_id}/wishlist/me/address`, 'PUT', {address: value});
    w.address = r.address; box.querySelector('textarea').value = r.address; remove.hidden = status.hidden = !r.address;
    const kept = cache.get(`/groups/${w.group_id}/wishlist/me`); if (kept) kept.address = r.address;
  };
  return form([el('p', {class: 'sub'}, 'Увидит только ваш Тайный Санта после жеребьёвки. Организатор и другие участники в приложении его не видят.'), box, status, remove], 'Сохранить адрес', d => keep(d.address.trim()));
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
    const count = k => dontCount.textContent = k;
    const about = ro ? card(el('b', {}, 'Пожалуйста, не дарите'), splitDont(w.dont_gift).length ? dontList(splitDont(w.dont_gift)) : el('p', {}, '—'), w.sizes && el('p', {}, 'Размеры: ' + w.sizes))
      : aboutForm(w, count);
    count(splitDont(drafts.get(w.group_id)?.dont_gift ?? w.dont_gift).length);
    const summary = card(el('div', {class: 'counts'}, el('div', {class: 'count'}, el('b', {}, n), el('span', {}, plural(n, 'желание', 'желания', 'желаний'))), jump),
      !ro && el('div', {class: 'meter', 'aria-hidden': 'true'}, el('i', {style: `width:${n * 5}%`})),
      !ro && el('p', {class: 'sub'}, n < 20 ? `Можно добавить ещё ${20 - n}` : 'Список полон: 20 из 20'));
    screen(g.status === 'CANCELLED' ? async () => { tab = 'tree'; await load() } : home,
      el('h1', {}, 'Моё письмо'), el('p', {class: 'on-red'}, w.group_name),
      saved && el('div', {class: 'card ok', role: 'status'}, saved), ro && card('Наступил день вручения или группа закрыта: письмо можно только читать.'),
      summary,
      title2('gift', 'Хочу получить'),
      n ? list : card(el('b', {}, 'В письме пока пусто.'), el('p', {class: 'sub'}, 'Добавьте то, что порадует вас!')),
      !ro && n < 20 && btn('Добавить желание', () => wishForm(), 'primary', 'plus'),
      title2('nogift', 'Не дарить и размеры'), about, title2('gift', 'Доставка'), addressForm(w), !ro && assistant('wish'));
  }, () => myWishlist());
}

function wishForm(item) {
  let photo;  // undefined: фото не меняли
  const preview = el('img', {class: 'wish-photo', alt: 'Выбранное фото', hidden: ''});
  if (item?.has_photo) { preview.hidden = false; photos.get(item.id)?.then(src => preview.src = src) }
  const file = el('input', {type: 'file', accept: 'image/*'});
  const drop = el('button', {type: 'button', class: 'ghost small', onclick: () => { photo = null; file.value = ''; preview.hidden = true; drop.hidden = true }}, 'Убрать фото');
  drop.hidden = !item?.has_photo;
  file.onchange = run(async () => { if (!file.files[0]) return; photo = await compress(file.files[0]); preview.src = photo; preview.hidden = false; drop.hidden = false });
  const link = (n, value = '') => field(n ? 'Ещё ссылка' : 'Ссылка на товар', 'link' + n, {optional: true, inputmode: 'url', placeholder: 'https://…', maxlength: 2000, value});
  const extra = item?.extra_links || [], more = el('div', {}, extra.map((v, n) => link(n + 1, v)));
  let count = extra.length + 1;
  const add = el('button', {type: 'button', class: 'ghost small', onclick: () => { more.append(link(count++)); add.hidden = count > 2 }}, '+ ещё ссылка');
  add.hidden = count > 2;
  screen(() => myWishlist(), el('h1', {}, item ? 'Изменить желание' : 'Новое желание'),
    form([field('Название', 'title', {maxlength: 150, value: item?.title || ''}), area('Комментарий', 'comment', item?.comment || '', 500, 'Цвет, модель, пожелания'),
      link(0, item?.url || ''), more, add, el('label', {}, 'Фото (необязательно)', file), preview, drop], item ? 'Сохранить' : 'Добавить', async d => {
      if (!d.title.trim()) throw new Error('Введите название');
      const body = {title: d.title, comment: d.comment, url: normalizeLink(d.link0), extra_links: [d.link1, d.link2].map(normalizeLink).filter(Boolean)};
      if (photo !== undefined) body.photo = photo;
      await api(wishApi() + '/me/items' + (item ? '/' + item.id : ''), item ? 'PATCH' : 'POST', body);
      if (item) photos.delete(item.id);
      await myWishlist(item ? '✓ Изменения сохранены' : '✓ Желание добавлено');
    }), btn('Отмена', () => myWishlist(), 'ghost'));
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
    w.sizes && el('section', {}, el('h3', {}, 'Размеры'), el('p', {class: 'multiline'}, w.sizes)),
    w.address && el('section', {}, el('h3', {}, 'Адрес доставки'), el('p', {class: 'multiline'}, w.address), el('p', {class: 'sub'}, 'Не передавайте адрес другим людям.'),
      btn('Скопировать адрес', copy, 'ghost small')));
}
