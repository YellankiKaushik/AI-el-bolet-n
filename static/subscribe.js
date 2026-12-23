// Only the Python-backed reader uses this endpoint. The Pages reader does not ship this file.
(() => {
  'use strict';
  document.querySelectorAll('[data-subscribe-form]').forEach(form => {
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const button = form.querySelector('button');
      const feedback = form.querySelector('.form-message');
      const email = form.querySelector('input[name="email"]').value.trim();
      button.disabled = true;
      feedback.textContent = 'Requesting confirmation.';
      try {
        const response = await fetch('/api/subscribe', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Signal-Request': '1' },
          credentials: 'same-origin',
          body: JSON.stringify({ email })
        });
        const result = await response.json().catch(() => ({error: 'Invalid server response'}));
        if (!response.ok) throw Error(result.error || `Request failed (${response.status})`);
        feedback.textContent = result.message;
        form.reset();
      } catch (error) {
        feedback.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
  });
})();
