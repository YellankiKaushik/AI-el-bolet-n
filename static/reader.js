// Public reader only: no API calls, credentials, analytics, or editorial code.
(() => {
  const query = document.getElementById('archive-query');
  const topic = document.getElementById('archive-topic');
  if (!query || !topic) return;
  const cards = Array.from(document.querySelectorAll('[data-edition]'));
  const status = document.getElementById('archive-status');
  const empty = document.getElementById('archive-empty');
  function filter() {
    const words = query.value.trim().toLocaleLowerCase();
    let count = 0;
    for (const card of cards) {
      const matches = (!topic.value || card.dataset.topic === topic.value) && (!words || card.textContent.toLocaleLowerCase().includes(words));
      card.hidden = !matches;
      if (matches) count++;
    }
    status.textContent = `${count} published edition${count === 1 ? '' : 's'}`;
    empty.hidden = count !== 0;
  }
  query.addEventListener('input', filter);
  topic.addEventListener('change', filter);
  document.getElementById('archive-clear').addEventListener('click', () => {
    query.value = '';
    topic.value = '';
    filter();
    query.focus();
  });
})();
