if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/service-worker.js').catch(console.warn);
}
if (document.getElementById("install")) {
const install = document.getElementById('install');
const tips = document.getElementById('install-tips');
let pending;
if (window.matchMedia('(display-mode: standalone)').matches || navigator.standalone) {
  install.hidden = true;
}
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault();
  pending = event;
  tips.close();
});
window.addEventListener('appinstalled', () => {
  install.hidden = true;
  tips.close();
});
install.addEventListener('click', async () => {
  if (!pending) return tips.showModal();
  const prompt = pending;
  pending = null;
  try {
    await prompt.prompt();
  } catch {
    tips.showModal();
  }
});
}
