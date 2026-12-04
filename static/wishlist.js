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
    el('div', {class: 'chips'}, all.map(l => el('a', {class: 'chip', href: l, target: '_blank', rel: 'noopener noreferrer'}, '🔗 ' + host(l))))),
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
      status.textContent = '✓ Сохранено';
    } catch (e) { status.textContent = 'Не сохранено: ' + e.message }
  });
  return saving;
}
function aboutForm(w) {
  const group = w.group_id, value = {dont_gift: w.dont_gift, sizes: w.sizes, ...drafts.get(group)};
  const status = el('p', {class: 'save-status', role: 'status'}, 'Сохраняется автоматически');
  const text = area('Пожалуйста, не дарите', 'dont_gift', value.dont_gift, 1000, 'Например: парфюм, косметика, сувениры');
  const sizes = field('Размеры', 'sizes', {value: value.sizes, optional: true, maxlength: 100, placeholder: 'Например: футболка M, обувь 42'});
  let wait;
  const read = () => ({dont_gift: text.querySelector('textarea').value, sizes: sizes.querySelector('input').value});
  const now = () => { clearTimeout(wait); return saveAbout(group, status) };
  const node = el('form', {onsubmit: e => { e.preventDefault(); drafts.set(group, read()); now() },
    oninput: () => { drafts.set(group, read()); status.textContent = 'Печатаете…'; clearTimeout(wait); wait = setTimeout(now, 800) },
    onchange: now}, text, sizes, status, el('button', {}, 'Сохранить'));
  if (drafts.has(group)) saveAbout(group, status);
  return node;
}

async function myWishlist(saved = '') {
  await guard(async () => {
    await saving;
    const w = await api(wishApi() + '/me'), ro = !w.editable;
    const move = async (index, step) => { const ids = w.items.map(i => i.id); [ids[index], ids[index + step]] = [ids[index + step], ids[index]]; await api(wishApi() + '/me/order', 'PUT', {ids}); await myWishlist() };
    const list = w.items.map((item, n) => wishCard(item,
      !ro && btn('Изменить', () => wishForm(item), 'ghost small'),
      !ro && btn('Удалить', async () => { if (await ask(`Удалить «${item.title}»?`)) { await api(`${wishApi()}/me/items/${item.id}`, 'DELETE'); await myWishlist('Желание удалено') } }, 'ghost small'),
      !ro && n > 0 && btn('↑', () => move(n, -1), 'ghost small'), !ro && n < w.items.length - 1 && btn('↓', () => move(n, 1), 'ghost small')));
    const about = ro ? card(el('b', {}, 'Пожалуйста, не дарите'), el('p', {class: 'multiline'}, w.dont_gift || '—'), w.sizes && el('p', {}, 'Размеры: ' + w.sizes))
      : aboutForm(w);
    screen(g.status === 'CANCELLED' ? async () => { tab = 'tree'; await load() } : home,
      el('h1', {}, 'Моё письмо'), el('p', {class: 'on-red'}, w.group_name),
      saved && el('div', {class: 'card ok', role: 'status'}, saved), ro && card('Наступил день вручения или группа закрыта: письмо можно только читать.'),
      el('h2', {}, `Хочу получить · ${w.items.length} из 20`),
      list.length ? list : card(el('b', {}, 'В письме пока пусто.'), el('p', {class: 'sub'}, 'Добавьте то, что порадует вас!')),
      !ro && w.items.length < 20 && btn('Добавить желание', () => wishForm(), 'primary'),
      el('h2', {}, 'Не дарить и размеры'), about, !ro && assistant('wish'));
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

async function recipientWishlist() {
  clearInterval(timer);
  await guard(async () => {
    const w = await api(wishApi() + '/recipient');
    screen(load, el('h1', {}, w.recipient_name), el('p', {class: 'on-red'}, 'Письмо вашего получателя · ' + w.group_name),
      el('h2', {}, 'Хочет получить'), w.items.length ? w.items.map(i => wishCard(i)) : card('Получатель пока ничего не добавил.'),
      el('h2', {}, 'Не дарить'), card(el('p', {class: 'multiline'}, w.dont_gift || 'Ничего не указано'), w.sizes && el('p', {}, 'Размеры: ' + w.sizes)),
      btn('Обновить', recipientWishlist, 'ghost'));
  }, recipientWishlist);
}
