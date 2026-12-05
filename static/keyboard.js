// закрытие клавиатуры на телефоне: кнопка «Готово», свайп вниз, касание мимо поля, Enter
(() => {
  if (!matchMedia('(pointer: coarse)').matches) return;
  const isField = n => !!n?.matches?.('textarea, input:not([type=file], [type=checkbox], [type=radio], [readonly])');
  const close = () => { if (isField(document.activeElement)) document.activeElement.blur() };
  const done = document.createElement('button');
  done.type = 'button'; done.id = 'kb-done'; done.hidden = true;
  done.onpointerdown = e => e.preventDefault(); done.onclick = () => { close(); paint() };
  document.body.append(done);
  function paint() { const on = isField(document.activeElement); done.hidden = !on; done.textContent = tr('Готово ✓'); document.body.classList.toggle('typing', on) }
  document.addEventListener('focusin', paint);
  document.addEventListener('focusout', () => setTimeout(paint, 50));
  new MutationObserver(paint).observe(document.getElementById('view'), {childList: true});  // поле исчезло вместе с экраном
  let start = null;
  const control = n => n.closest?.('input, textarea, select, button, a, label');
  addEventListener('touchstart', e => start = {x: e.touches[0].clientX, y: e.touches[0].clientY, moved: false}, {passive: true});
  addEventListener('touchmove', e => {
    if (!start) return;
    const dx = e.touches[0].clientX - start.x, dy = e.touches[0].clientY - start.y;
    if (Math.hypot(dx, dy) > 10) start.moved = true;
    if (dy > 50 && dy > Math.abs(dx) && e.target !== document.activeElement) close();
  }, {passive: true});
  addEventListener('touchend', e => { if (start && !start.moved && !control(e.target)) close(); start = null }, {passive: true});
  addEventListener('keydown', e => {  // «Готово» на клавиатуре в однострочных полях желания не отправляет форму раньше времени
    if (e.key === 'Enter' && e.target.matches?.('.wish-form input')) { e.preventDefault(); close() }
  });
})();
