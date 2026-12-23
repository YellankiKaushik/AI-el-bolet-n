/* Browser consent journey. Requires tools/consent_browser.py's disposable mocked-mail server. */
'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const [base, capture] = process.argv.slice(2);
const url = new URL(base);
assert.equal(url.hostname, '127.0.0.1');
assert.notEqual(url.port, '8787');
(async () => {
  const browser = await chromium.launch({headless:true, ...(process.env.SIGNAL_CHROMIUM_EXECUTABLE ? {executablePath:process.env.SIGNAL_CHROMIUM_EXECUTABLE} : {})});
  try {
    const context = await browser.newContext({viewport:{width:390,height:844}, reducedMotion:'reduce'});
    await context.route('**/*', route => new URL(route.request().url()).origin === base ? route.continue() : route.abort());
    const page = await context.newPage();
    await page.goto(base);
    const form = page.locator('[data-subscribe-form]');
    await form.getByLabel('Email address').fill('invalid');
    assert.equal(await form.locator('input').evaluate(el => el.checkValidity()), false);
    await form.getByLabel('Email address').fill('browser-consent@example.org');
    await form.getByRole('button').click();
    await form.getByRole('status').getByText('a confirmation email has been sent.', {exact:false}).waitFor();
    const links = JSON.parse(fs.readFileSync(capture, 'utf8'));
    for (const [kind, address] of Object.entries(links)) {
      assert.equal(new URL(address).origin, base);
      assert.ok(new URL(address).pathname.startsWith('/' + kind + '/'));
    }
    await page.goto(links.confirm);
    await page.getByRole('heading',{name:/on the list/}).waitFor();
    await page.goto(links.confirm);
    await page.getByRole('heading',{name:/expired or already used/}).waitFor();
    await page.goto(links.unsubscribe);
    await page.getByRole('heading',{name:'Leave the list?'}).waitFor();
    // GET alone must not remove consent; the form deliberately requires POST.
    assert.equal(await page.locator('form').getAttribute('method'),'post');
    await page.getByRole('button',{name:'Confirm unsubscribe'}).click();
    await page.getByRole('heading',{name:/unsubscribed/}).waitFor();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    console.log('Browser signup, confirmation, one-time token and unsubscribe POST PASS');
  } finally { await browser.close(); }
})().catch(error => { console.error(error.message);process.exitCode=1; });
