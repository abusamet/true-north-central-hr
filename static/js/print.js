document.addEventListener('click', async (e) => {
  if (!e.target.closest('[data-print]')) return;
  // fonts first, but never keep the reader waiting more than 3 seconds
  await Promise.race([Promise.all([...document.fonts].map((f) => f.load().catch(() => {}))), new Promise((ok) => setTimeout(ok, 3000))]);
  window.print();
});
