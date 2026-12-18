const panel = document.querySelector('#options');
function openOption(name) {
  panel.querySelectorAll('section').forEach(section => section.hidden = section.id !== name);
  panel.showModal();
}
document.querySelectorAll('[data-open]').forEach(button =>
  button.onclick = () => openOption(button.dataset.open));
if (location.hash === '#accounts') openOption('accounts');

const toggle = document.querySelector('#theme');
const root = document.documentElement;
toggle.setAttribute('aria-checked', root.classList.contains('dark'));
toggle.onclick = () => {
  const dark = root.classList.toggle('dark');
  toggle.setAttribute('aria-checked', dark);
  try { localStorage.theme = dark ? 'dark' : 'light'; } catch {}
};
const shortcut = document.querySelector('#shortcut');
const key = 'expense-month-' + document.querySelector('#bookmark').dataset.owner;
function showMonth(month) {
  if (!/^\d{4}-\d{2}$/.test(month)) return;
  shortcut.href = '/?month=' + month;
  shortcut.textContent = 'Open ' + month;
}
try { showMonth(localStorage.getItem(key)); } catch {}
document.querySelector('#save-month').onclick = () => {
  const month = document.querySelector('#saved-month').value;
  if (!month) return;
  try { localStorage.setItem(key, month); } catch {}
  showMonth(month);
};
document.querySelector('#share').onclick = async () => {
  const input = document.querySelector('#invite input');
  try {
    if (navigator.share) await navigator.share({url: input.value});
    else {
      await navigator.clipboard.writeText(input.value);
      document.querySelector('#share').textContent = 'Copied';
    }
  } catch { input.select(); }
};
