// Окно «Скачайте наше приложение». Без JS ссылка ведёт к блоку внизу страницы.
const appDialog = document.getElementById('app-dialog');
document.querySelectorAll('[data-open-app]').forEach((link) => {
  link.addEventListener('click', (event) => {
    if (!appDialog || !appDialog.showModal) return;
    event.preventDefault();
    appDialog.showModal();
  });
});
if (appDialog) {
  // Клик по затемнению закрывает окно
  appDialog.addEventListener('click', (event) => {
    if (event.target === appDialog) appDialog.close();
  });
}

// Поиск: показываем районы только выбранного города
const city = document.getElementById('city');
const district = document.getElementById('district');
if (city && district) {
  const groups = [...district.querySelectorAll('optgroup')];
  const update = () => {
    groups.forEach((group) => group.remove());
    district.value = '';
    const group = groups.find((item) => item.dataset.city === city.value);
    if (group) district.append(group);
    district.disabled = !group;
  };
  city.addEventListener('change', update);
  // pageshow: при возврате кнопкой «Назад» браузер сам восстанавливает город
  window.addEventListener('pageshow', () => {
    const saved = district.value;
    update();
    if ([...district.options].some((option) => option.value === saved)) district.value = saved;
  });
}

// Фото объявления: миниатюры листают ленту
const track = document.querySelector('.track');
const thumbs = [...document.querySelectorAll('.thumbs button')];
if (track && thumbs.length) {
  thumbs.forEach((thumb, i) => {
    thumb.addEventListener('click', () => { track.scrollLeft = i * track.clientWidth; });
  });
  track.addEventListener('scroll', () => {
    const current = Math.round(track.scrollLeft / track.clientWidth);
    thumbs.forEach((thumb, i) => thumb.classList.toggle('on', i === current));
  }, { passive: true });
}
