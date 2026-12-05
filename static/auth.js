// Вход через Telegram. Токен сессии живёт только в памяти страницы.
const tg = window.Telegram?.WebApp;
const params = new URLSearchParams(location.search);
const dev = params.get('dev');  // сервер принимает это только при DEV_AUTH=1
const auth = {state: 'loading', user: null, token: '', error: ''};

class ApiError extends Error { constructor(message, status) { super(message); this.status = status } }

async function api(path, method = 'GET', body) {
  const headers = {'Content-Type': 'application/json'};
  if (auth.token) headers.Authorization = 'Bearer ' + auth.token;
  let r, data;
  try { r = await fetch('/api' + path, {method, headers, body: body && JSON.stringify(body)}); data = await r.json() }
  catch { throw new ApiError(tr('Нет связи с сервером. Проверьте интернет и попробуйте ещё раз'), 0) }
  if (r.status === 401 && path !== '/auth/telegram') {
    Object.assign(auth, {state: 'unauthenticated', token: '', user: null, error: tr('Сессия закончилась: закройте приложение и откройте снова')});
    window.onAuthLost?.();
  }
  if (!r.ok) throw new ApiError(typeof data.detail === 'string' ? tr(data.detail) : tr('Проверьте заполненные поля'), r.status);  // сервер пишет по-русски, переводим здесь
  if (method !== 'GET' && typeof cache !== 'undefined') cache.delete('/groups');  // список групп мог измениться
  return data;
}

async function signIn() {
  tg?.ready(); tg?.expand();
  const initData = dev ? 'dev:' + dev : tg?.initData;
  if (!initData) return Object.assign(auth, {state: 'unauthenticated', error: tg ? tr('Откройте приложение через нашего бота в Telegram') : tr('Не удалось загрузить Telegram. Откройте приложение через бота')});
  try {
    const res = await api('/auth/telegram', 'POST', {init_data: initData});
    Object.assign(auth, {state: 'authenticated', token: res.token, user: res.user});
    try { tg?.requestWriteAccess?.() } catch {}  // чтобы бот мог присылать уведомления
  } catch (e) { Object.assign(auth, {state: e.status === 401 ? 'unauthenticated' : 'error', error: e.message}) }
}

function inviteParam() {  // только подсказка для экрана, ссылку проверяет сервер
  const raw = tg?.initDataUnsafe?.start_param || params.get('tgWebAppStartParam') || params.get('join') || '';
  return raw.startsWith('invite_') ? raw.slice(7) : '';
}
