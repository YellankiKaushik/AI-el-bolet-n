/* Offline Chromium acceptance of an isolated synthetic static build. Never makes live requests. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
const fixture = path.resolve(root, process.argv[2] || '.tmp/public-browser-fixture/site');
assert.ok(fixture.startsWith(path.join(root, '.tmp') + path.sep), 'Only an ignored synthetic fixture is allowed');
const origin = 'https://yellankikaushik.github.io';
const base = '/AI-el-bolet-n/';
const types = { '.html':'text/html; charset=utf-8', '.css':'text/css', '.js':'text/javascript', '.xml':'application/xml' };

(async () => {
  const browser = await chromium.launch({ headless:true, ...(process.env.SIGNAL_CHROMIUM_EXECUTABLE ? { executablePath:process.env.SIGNAL_CHROMIUM_EXECUTABLE } : {}) });
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ viewport:{width,height:900} });
      await context.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.origin !== origin || !url.pathname.startsWith(base) || route.request().method() !== 'GET') return route.abort();
        let relative = url.pathname.slice(base.length);
        if (!relative || relative.endsWith('/')) relative += 'index.html';
        const filename = path.resolve(fixture, relative);
        if (!filename.startsWith(fixture + path.sep)) return route.abort();
        if (!fs.existsSync(filename)) return route.fulfill({ status:404, contentType:types['.html'], body:fs.readFileSync(path.join(fixture,'404.html')) });
        return route.fulfill({ contentType:types[path.extname(filename)] || 'text/plain', body:fs.readFileSync(filename) });
      });
      const page = await context.newPage();
      const errors=[]; page.on('pageerror', e => errors.push(e.message));
      async function layout(name) {
        assert.equal(await page.locator('h1').count(),1);
        assert.equal(await page.locator('main#main-content').count(),1);
        assert.equal(await page.locator('html').getAttribute('lang'),'en');
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${name}: horizontal overflow`);
        await page.screenshot({ path:path.join(path.dirname(fixture),`${width}-${name}.png`) });
        console.log(`${width}px ${name}: layout and semantic landmarks PASS`);
      }
      await page.goto(origin+base); await layout('home');
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.textContent.trim()),'Skip to content');
      await page.getByRole('link',{name:'Archive',exact:true}).click(); await layout('archive');
      assert.equal(await page.locator('[data-edition]:visible').count(),3);
      await page.getByLabel('Search editions').fill('Synthetic research');
      assert.equal(await page.locator('[data-edition]:visible').count(),1);
      await page.getByLabel('Topic').selectOption('Tools');
      assert.equal(await page.locator('[data-edition]:visible').count(),0);
      assert.ok(await page.locator('#archive-empty').isVisible());
      await page.getByRole('button',{name:'Clear filters'}).click();
      assert.equal(await page.locator('[data-edition]:visible').count(),3);
      assert.equal(await page.evaluate(() => document.activeElement.id),'archive-query');
      await page.locator('[data-edition]').first().click(); await layout('issue');
      assert.ok(await page.getByRole('link',{name:'Explore the original source',exact:false}).count());
      await page.getByRole('link',{name:'Subscribe',exact:true}).click(); await layout('subscribe');
      const email = page.getByLabel('Email address');
      await email.fill('not-an-email'); assert.equal(await email.evaluate(el => el.checkValidity()),false);
      await email.fill('synthetic@example.org'); assert.equal(await email.evaluate(el => el.checkValidity()),true);
      assert.ok((await page.locator('form').getAttribute('action')).startsWith('https://buttondown.com/api/emails/embed-subscribe/'));
      // Never submit the email form, even in the synthetic fixture.
      assert.equal((await page.goto(origin+base+'issue/missing/')).status(),404); await layout('missing');
      await page.getByRole('link',{name:'Browse the archive'}).click();
      assert.equal(await page.locator('[data-edition]:visible').count(),3);
      assert.deepEqual(errors,[]);
      console.log(`${width}px search, topic, clear, keyboard focus, provider validation, missing route PASS`);
      await context.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error.message); process.exitCode=1; });
