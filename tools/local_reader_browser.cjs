/* Visual/functional smoke test for tools/demo.py, never the normal private editor. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
const name = process.argv[2] || 'portfolio-redesign-demo';
const port = Number(process.argv[3] || 8794);
assert.match(name, /^[a-z0-9_-]+$/i);
assert.ok(Number.isInteger(port) && port >= 1024 && port <= 65535 && port !== 8787);
const directory = path.join(root, '.tmp', name);
const base = 'http://127.0.0.1:' + port;
const credentials = JSON.parse(fs.readFileSync(path.join(directory, 'credentials.json'), 'utf8'));

(async () => {
  const browser = await chromium.launch({headless:true, ...(process.env.SIGNAL_CHROMIUM_EXECUTABLE ? {executablePath:process.env.SIGNAL_CHROMIUM_EXECUTABLE} : {})});
  try {
    for (const width of [1440, 390, 320]) {
      const context = await browser.newContext({viewport:{width, height:900}, reducedMotion:'reduce'});
      await context.route('**/*', route => new URL(route.request().url()).origin === base ? route.continue() : route.abort());
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      async function capture(label) {
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.locator('main#main-content').count(), 1);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), label + ' overflow at ' + width);
        await page.screenshot({path:path.join(directory, width + '-' + label + '.png')});
      }
      assert.equal((await page.goto(base)).status(), 200);
      await page.getByText('DEMO WORKSPACE', {exact:false}).waitFor();
      await capture('home');
      assert.equal(await page.locator('script[src="/static/app.js"]').count(), 0);
      const input = page.getByLabel('Email address', {exact:true});
      await input.fill('invalid');
      assert.equal(await input.evaluate(el => el.checkValidity()), false);
      await page.locator('.reader-links').getByRole('link',{name:'Archive',exact:true}).click();
      await capture('archive');
      await page.getByRole('searchbox',{name:'Search editions'}).fill('quieter');
      await page.getByRole('button',{name:'Search',exact:true}).click();
      assert.equal(await page.locator('#archive-grid .issue-card').count(), 1);
      await page.locator('#archive-grid .issue-card').click();
      await capture('issue');
      await page.getByRole('switch',{name:'Dark mode'}).click();
      await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
      await capture('issue-dark');
      await page.goto(base + '/admin');
      await page.getByText('DEMO WORKSPACE', {exact:false}).waitFor();
      assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
      await page.getByLabel('Editor password',{exact:true}).fill(credentials.ADMIN_PASSWORD);
      await page.getByRole('button',{name:/Unlock workbench/}).click();
      await page.getByRole('tab',{name:'Editions',exact:true}).waitFor();
      await capture('editor-dark');
      await page.getByRole('switch',{name:'Dark mode'}).click();
      await page.waitForFunction(() => document.documentElement.dataset.theme === 'light');
      await capture('editor');
      await page.getByRole('button',{name:/Demo: Your next briefing starts here/}).click();
      await page.locator('#issue-form').waitFor();
      assert.equal(await page.locator('#back-to-issues').evaluate(el => document.activeElement === el), true);
      assert.ok(await page.locator('.editor-header').evaluate(el => el.getBoundingClientRect().top >= document.querySelector('.site-header').getBoundingClientRect().bottom));
      await capture('draft');
      assert.equal(await page.getByRole('button',{name:/Submit for review/}).count(), 1);
      assert.equal(await page.getByRole('button',{name:/Publish online only/}).count(), 0);
      await page.locator('#back-to-issues').click();
      assert.equal(await page.getByRole('button',{name:/Demo: Your next briefing starts here/}).evaluate(el => document.activeElement === el), true);
      assert.deepEqual(errors, []);
      await context.close();
      console.log(width + 'px local reader, theme, editor login and unapproved draft gate PASS');
    }
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error.message);process.exitCode = 1;});
