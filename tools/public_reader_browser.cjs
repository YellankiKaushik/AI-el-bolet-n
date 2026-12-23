/* Offline Chromium acceptance of an isolated synthetic static build. Never makes live requests. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
const fixture = path.resolve(root, process.argv[2] || '.tmp/public-browser-fixture/site');
assert.ok(fixture.startsWith(path.join(root, '.tmp') + path.sep), 'Only an ignored synthetic fixture is allowed');
const AxeBuilder = process.env.SIGNAL_AXE_PLAYWRIGHT ? require(process.env.SIGNAL_AXE_PLAYWRIGHT).default : null;
const origin = 'https://yellankikaushik.github.io';
const base = '/AI-el-bolet-n/';
const types = { '.html':'text/html; charset=utf-8', '.css':'text/css', '.js':'text/javascript', '.xml':'application/xml', '.woff2':'font/woff2' };

(async () => {
  const browser = await chromium.launch({ headless:true, ...(process.env.SIGNAL_CHROMIUM_EXECUTABLE ? { executablePath:process.env.SIGNAL_CHROMIUM_EXECUTABLE } : {}) });
  try {
    for (const width of [1440, 1024, 768, 390, 320]) {
      const context = await browser.newContext({ viewport:{width,height:900}, reducedMotion:'reduce' });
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
      async function navigate(name) {
        await page.locator('.reader-links').getByRole('link',{name,exact:true}).click();
      }
      async function layout(name) {
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.locator('h1').count(),1);
        assert.equal(await page.locator('main#main-content').count(),1);
        assert.equal(await page.locator('html').getAttribute('lang'),'en');
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${name}: horizontal overflow`);
        assert.ok(await page.evaluate(() => document.fonts.check('16px Geist') && document.fonts.check('700 18px "Playfair Display"')), 'Portfolio fonts loaded');
        await page.screenshot({ path:path.join(path.dirname(fixture),`${width}-${name}.png`) });
        if (AxeBuilder && [1440,390].includes(width)) {
          const audit = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
          const serious = audit.violations.filter(v=>['serious','critical'].includes(v.impact));
          assert.deepEqual(serious.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.html)})),[], `${name}: accessibility at ${width}`);
        }
        console.log(`${width}px ${name}: layout and semantic landmarks PASS`);
      }
      await page.goto(origin+base); await layout('home');
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.textContent.trim()),'Skip to content');
      await page.keyboard.press('Tab'); // Move past the intentionally visible skip link.
      assert.equal(await page.locator('.brand').getAttribute('href'),'https://kaaush.vercel.app/#home');
      const menu = page.locator('.nav-menu');
      if (await menu.isVisible()) {
        await menu.locator('summary').click();
        assert.equal(await menu.getByRole('link',{name:'Projects',exact:true}).getAttribute('href'),'https://kaaush.vercel.app/#projects');
        await page.keyboard.press('Escape');
        assert.equal(await menu.getAttribute('open'),null);
      }
      const theme = page.getByRole('switch',{name:'Dark mode'});
      await theme.click();
      await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
      await layout('home-dark');
      await navigate('Archive');
      assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
      await layout('archive-dark');
      await theme.click(); await page.waitForFunction(() => document.documentElement.dataset.theme === 'light'); await layout('archive');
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
      await theme.click(); await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark'); await layout('issue-dark');
      await theme.click(); await page.waitForFunction(() => document.documentElement.dataset.theme === 'light');
      await navigate('Subscribe'); await layout('subscribe');
      const email = page.getByLabel('Email address');
      await email.fill('not-an-email'); assert.equal(await email.evaluate(el => el.checkValidity()),false);
      await email.fill('synthetic@example.org'); assert.equal(await email.evaluate(el => el.checkValidity()),true);
      assert.ok((await page.locator('form').getAttribute('action')).startsWith('https://buttondown.com/api/emails/embed-subscribe/'));
      await page.locator('footer').getByRole('link',{name:'Privacy',exact:true}).click(); await layout('privacy');
      // Never submit the email form, even in the synthetic fixture.
      assert.equal((await page.goto(origin+base+'issue/missing/')).status(),404); await layout('missing');
      await page.getByRole('link',{name:'Browse the archive'}).click();
      assert.equal(await page.locator('[data-edition]:visible').count(),3);
      assert.deepEqual(errors,[]);
      assert.equal(await page.locator('.golden-comet-background').getAttribute('data-running'), null);
      if (width === 1440) {
        await page.emulateMedia({ reducedMotion:'no-preference' });
        await page.getByRole('button',{name:'Pause comet animation'}).waitFor();
        await page.locator('.golden-comet-background[data-running]').waitFor({state:'visible'});
        await page.getByRole('button',{name:'Pause comet animation'}).click();
        await page.locator('.golden-comet-background[data-running]').waitFor({state:'detached'});
        await page.getByRole('button',{name:'Play comet animation'}).click();
        await page.locator('.golden-comet-background[data-running]').waitFor({state:'visible'});
      }
      console.log(`${width}px search, topic, clear, keyboard focus, provider validation, missing route PASS`);
      await context.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error.message); process.exitCode=1; });
