// Same appearance preference and light default as the KAUSHIK portfolio.
// LocalStorage is origin-scoped: the independently hosted reader keeps its own preference.
(() => {
  'use strict';
  const key = 'kaushik:appearance';
  let appearance = 'light';
  function read() {
    try { return localStorage.getItem(key) === 'dark' ? 'dark' : 'light'; }
    catch { return 'light'; }
  }
  function apply(next) {
    appearance = next;
    document.documentElement.dataset.theme = next;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', next === 'dark' ? '#000000' : '#FFFFFF');
    const button = document.querySelector('.theme-trigger');
    if (button) {
      button.hidden = false;
      button.setAttribute('aria-checked', String(next === 'dark'));
      button.title = next === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
    }
  }
  apply(read());
  document.addEventListener('DOMContentLoaded', () => {
    apply(appearance);
    document.querySelector('.theme-trigger')?.addEventListener('click', async () => {
      const toggle = () => {
        let current = appearance;
        try { current = localStorage.getItem(key) === 'dark' ? 'dark' : 'light'; }
        catch { /* tab-local fallback */ }
        apply(current === 'dark' ? 'light' : 'dark');
        try { localStorage.setItem(key, appearance); } catch { /* tab-local fallback */ }
      };
      // Serialize same-origin tabs when Web Locks are supported (HTTPS/loopback).
      // On older browsers, re-read storage instead of relying on stale storage events.
      try {
        if (navigator.locks) {
          await navigator.locks.request(key, toggle);
          return;
        }
      } catch { /* locking unavailable */ }
      toggle();
    });
    const menu = document.querySelector('.nav-menu');
    if (!menu) return;
    function dismiss(event) {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('focusin', dismiss);
    menu.addEventListener('keydown', event => {
      if (event.key === 'Escape' && menu.open) {
        event.preventDefault();
        menu.open = false;
        menu.querySelector('summary').focus();
      }
    });
    menu.querySelectorAll('a').forEach(link => link.addEventListener('click', () => { menu.open = false; }));
    window.matchMedia('(min-width: 79rem)').addEventListener('change', () => { menu.open = false; });
  });
  window.addEventListener('storage', event => {
    if (event.key === key || event.key === null) apply(read());
  });
})();
