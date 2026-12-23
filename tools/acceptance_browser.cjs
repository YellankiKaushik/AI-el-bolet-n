/* Local acceptance audit. Only tools/demo.py workspaces; no SMTP or real-news publication. */
'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
const base = process.env.SIGNAL_ACCEPTANCE_BASE || 'http://127.0.0.1:8790';
const output = path.resolve(root, process.env.SIGNAL_ACCEPTANCE_OUTPUT || 'docs/qa-evidence');
const privateDir = path.resolve(root, process.env.SIGNAL_ACCEPTANCE_RUN_DIR || '.tmp/qa-20261019');
const target = new URL(base);
assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(target.hostname), 'Local fictional acceptance requires a loopback URL');
assert.notEqual(target.port, '8787', 'Never run fictional publication against the normal app');
const results = [];
const pageErrors = [];
const consoleErrors = [];
let fatalError = null;
let browser, context, page;
let title, issueId, slug;
async function check(id, feature, action, expected, fn, type = 'browser') {
  try {
    const detail = await fn();
    results.push({id, feature, action, expected, actual: detail || expected, status:'PASS', type});
    console.log(id + ' PASS ' + feature);
  } catch (error) {
    results.push({id, feature, action, expected, actual:error.message, status:'FAIL', type});
    throw error;
  } finally { await save(); }
}
async function save() {
  await fs.writeFile(path.join(output,'browser-results.json'), JSON.stringify({browser:browser?.version(), base, results, pageErrors, consoleErrors, fatalError, title, issueId, slug},null,2));
}
async function shot(name) {
  await page.screenshot({path:path.join(output,name),animations:'disabled',fullPage:false});
  return name;
}
async function status(value) {
  await page.locator('.editor-header .status-tag').filter({hasText:value}).waitFor();
}
async function click(name) { await page.getByRole('button',{name,exact:true}).click(); }
async function toast(text) { await page.locator('#toast').filter({hasText:text}).waitFor(); }
async function api(url, data) {
  return context.request[data === undefined ? 'get' : 'post'](base+url, data === undefined ? {} : {data,headers:{'X-Signal-Request':'1','Origin':base}});
}
async function data() { const response=await api('/api/admin/data');assert.equal(response.status(),200);return response.json(); }
async function transition(id, action) { const current=(await data()).issues.find(i=>i.id===id);assert.ok(current);return api(`/api/admin/issue/${id}/${action}`,{version:current.version}); }
async function openEdition(name=title) { await page.getByRole('button',{name:new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'))}).click();await page.locator('#issue-form').waitFor(); }
async function saveDraft() { const wait=page.waitForResponse(r=>/\/save$/.test(r.url()));await click('Save as draft');assert.equal((await wait).status(),200);await status('DRAFT'); }
async function review() { await click('Submit for review →');await status('REVIEW'); }
async function approve() { await click('✓ Approve reviewed edition');await status('APPROVED'); }
async function publish(accept=true) { page.once('dialog',dialog=>accept?dialog.accept():dialog.dismiss());await click('Publish on Signal Daily');if(accept)await status('PUBLISHED'); }
async function login() {
  const name=(await fs.readFile(path.join(privateDir,'demo-name.txt'),'utf8')).trim();
  assert.match(name,/^[a-zA-Z0-9_-]+$/);
  const credentials=JSON.parse(await fs.readFile(path.join(root,'.tmp',name,'credentials.json'),'utf8'));
  await page.getByLabel('Editor password',{exact:true}).fill(credentials.ADMIN_PASSWORD);
  await click('Unlock workbench ↗');await page.getByRole('tab',{name:'Editions',exact:true}).waitFor();
}
function observe(target) {
  target.on('pageerror',e=>pageErrors.push(e.message));
  target.on('console',m=>{if(m.type()==='error')consoleErrors.push({text:m.text(),url:target.url().replace(base,'')});});
}
async function main() {
  await fs.mkdir(output,{recursive:true});
  browser=await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_EXECUTABLE || undefined});
  context=await browser.newContext({viewport:{width:1440,height:900},reducedMotion:'reduce'});
  page=await context.newPage();observe(page);
  const fixture=JSON.parse(await fs.readFile(path.join(root,'docs/examples/synthetic-newsletter.json'),'utf8'));
  if(process.argv.includes('--restart-check')) {
    const previous=JSON.parse(await fs.readFile(path.join(privateDir,'journey.json'),'utf8'));
    ({title,issueId,slug}=previous);
    await check('B51','Restart publication','Open saved permalink after process restart','Saved fictional publication remains readable',async()=>{assert.equal((await page.goto(base+'/issue/'+slug)).status(),200);await page.getByRole('heading',{name:title,exact:true}).waitFor();});
    await check('B52','Restart sessions','Replay the old private browser state','Old authentication is rejected after restart',async()=>{const storage=JSON.parse(await fs.readFile(path.join(privateDir,'state.json'),'utf8'));await context.addCookies(storage.cookies);assert.equal((await api('/api/admin/data')).status(),401);await page.goto(base+'/admin');await page.getByLabel('Editor password').waitFor();});
    await check('B53','Restart login','Log in again and open persisted edition','Published editor and history survive restart',async()=>{await login();await openEdition();await status('PUBLISHED');});
    await check('B54','Post-restart private data','Open archive and search private blank title','Private editions remain hidden after restart',async()=>{await page.goto(base+'/archive?q=Untitled%20AI%20briefing');await page.getByText('No editions match.',{exact:false}).waitFor();});
    await check('B55','Browser exceptions','Inspect captured page exceptions','Zero uncaught JavaScript exceptions',async()=>assert.deepEqual(pageErrors,[]));
    await fs.writeFile(path.join(output,'browser-restart-results.json'),await fs.readFile(path.join(output,'browser-results.json')));
    return;
  }
  title='Demo: Acceptance 9999999999999';
  await check('B01','Homepage','Navigate to empty demo homepage','HTTP 200, demo banner, branding and empty edition state',async()=>{const response=await page.goto(base);assert.equal(response.status(),200);await page.getByText('DEMO WORKSPACE',{exact:false}).waitFor();await page.getByText('The first edition is on its way.',{exact:true}).waitFor();assert.ok(await page.locator('.brand').isVisible());await shot('empty-home-desktop.png');});
  await check('B02','Navigation and assets','Follow Archive, Home and Subscribe navigation','Links navigate; active reader CSS/JS/fonts succeed; no broken images',async()=>{
    await page.locator('.reader-links').getByRole('link',{name:'Archive',exact:true}).click();
    assert.match(page.url(),/\/archive$/);await page.getByText('No editions match.',{exact:false}).waitFor();
    await page.locator('.reader-links').getByRole('link',{name:'Home',exact:true}).click();
    await page.locator('.reader-links').getByRole('link',{name:'Subscribe',exact:true}).click();
    assert.match(page.url(),/#subscribe$/);
    const assets=await page.locator('link[rel="stylesheet"],link[rel="preload"][as="font"],script[src]').evaluateAll(nodes=>nodes.map(n=>n.src||n.href));
    for(const asset of ['design.css','reader.css','theme.js','subscribe.js','comet.js'])assert.ok(assets.includes(base+'/static/'+asset),'Missing active asset: '+asset);
    for(const asset of new Set([...assets,...['geist-latin-variable.woff2','manrope-latin-variable.woff2','playfair-display-latin-700-normal.woff2'].map(name=>base+'/static/fonts/'+name)])){
      assert.equal(new URL(asset).origin,base);
      assert.equal((await context.request.get(asset)).status(),200,asset);
    }
    assert.equal(await page.locator('img').evaluateAll(images=>images.filter(i=>!i.complete||!i.naturalWidth).length),0);
  });
  await check('B02a','Cross-tab preferences','Toggle theme and comets in two tabs with delayed storage events','Both toggles persist, even with stale in-memory preferences',async()=>{
    const tabs=await browser.newContext({reducedMotion:'no-preference'});
    try {
      await tabs.addInitScript(()=>window.addEventListener('storage',event=>event.stopImmediatePropagation(),true));
      const first=await tabs.newPage(),second=await tabs.newPage();
      await Promise.all([first.goto(base),second.goto(base)]);
      for(const tab of [first,second])await tab.locator('#comet-control').waitFor({state:'visible'});
      for(const [selector,key,initial] of [['.theme-trigger','kaushik:appearance','light'],['#comet-control','kaushik:comet-paused:v1','false']]){
        await Promise.all([first,second].map(tab=>tab.evaluate(async({selector,key})=>{
          document.querySelector(selector).click();
          await navigator.locks.request(key,()=>{});
        },{selector,key})));
        assert.equal(await first.evaluate(key=>localStorage.getItem(key),key),initial);
      }
      await second.reload();
      assert.equal(await second.locator('html').getAttribute('data-theme'),'light');
      await second.getByRole('button',{name:'Pause comet animation'}).waitFor();
    } finally {await tabs.close();}
  });
  await check('B03','Subscription validation','Submit invalid email then a reserved example.org email','Native invalid email blocked; mail-off error displayed',async()=>{const form=page.locator('[data-subscribe-form]').first();await form.locator('input').fill('invalid');await form.locator('button').click();assert.equal(await form.locator('input').evaluate(e=>e.validity.valid),false);await form.locator('input').fill('qa-fictional@example.org');await form.locator('button').click();await form.locator('.form-message').filter({hasText:'Subscriptions are not available yet'}).waitFor();});
  await check('B04','Login failure','Open Editor login and submit incorrect password','Clear rejection and password input remains masked',async()=>{await page.getByRole('link',{name:'Editor login',exact:true}).click();await page.getByLabel('Editor password').fill('fictional-wrong-password');assert.equal(await page.getByLabel('Editor password').getAttribute('type'),'password');await click('Unlock workbench ↗');await toast('Incorrect editor password');});
  await check('B05','Login success','Enter isolated workspace password and unlock','Authenticated dashboard is visible',login);
  await check('B06','Dashboard tabs','Open Source feed, Publishing setup and Editions tabs','Empty source state, mail-off setup and edition controls render',async()=>{await page.getByRole('tab',{name:'Source feed',exact:true}).click();await page.getByText('Your source feed is empty.',{exact:true}).waitFor();await page.getByRole('tab',{name:'Publishing setup',exact:true}).click();await page.getByRole('heading',{name:'SMTP missing',exact:true}).waitFor();await page.getByRole('tab',{name:'Editions',exact:true}).click();await page.getByText('No editions yet.',{exact:true}).waitFor();await shot('empty-dashboard.png');});
  await check('B07','Disabled generation','Click Generate with Gemma in isolated mail-off demo','Generation refusal is visible and no edition is created',async()=>{await click('✳ Generate with Gemma');await toast('Generate JSON on your laptop');assert.equal((await data()).issues.length,0);});
  await check('B08','Blank edition','Create a blank edition and submit incomplete review','DRAFT created; review validation rejects incomplete intro',async()=>{await click('+ New blank edition');await status('DRAFT');await click('Submit for review →');await toast('intro is required');await status('DRAFT');});
  await check('B09','Story controls','Add and remove a fictional story','Story count changes and returns to zero',async()=>{await click('+ Add another story');assert.equal(await page.locator('.story-form').count(),1);await click('Remove ×');assert.equal(await page.locator('.story-form').count(),0);await click('← Back to all editions');});
  await check('B10','Invalid JSON import','Enter malformed JSON and import','Enter valid JSON error appears; no extra edition',async()=>{await page.getByRole('tab',{name:'Import local draft',exact:true}).click();await page.locator('#json-import').fill('{broken');await click('Import as unapproved draft ↗');await toast('Enter valid JSON');assert.equal((await data()).issues.length,1);});
  await check('B11','Missing required import fields','Import an empty JSON object','title is required error appears',async()=>{await page.locator('#json-import').fill('{}');await click('Import as unapproved draft ↗');await toast('title is required');});
  await check('B12','Invalid source URL','Import a fixture containing javascript source URL','Import rejected with valid HTTP(S) URL error',async()=>{const invalid=structuredClone(fixture);invalid.items[0].url='javascript:alert(1)';await page.locator('#json-import').fill(JSON.stringify(invalid));await click('Import as unapproved draft ↗');await toast('valid HTTP(S) source URLs');});
  await check('B13','File import','Upload the supplied fictional JSON and import','New edition opens in DRAFT state',async()=>{await page.getByLabel('Upload newsletter JSON',{exact:true}).setInputFiles(path.join(root,'docs/examples/synthetic-newsletter.json'));await page.waitForFunction(()=>document.querySelector('#json-import').value.includes('A quieter kind'));await click('Import as unapproved draft ↗');await status('DRAFT');issueId=(await data()).issues.find(i=>i.title===fixture.title).id;});
  await check('B14','Full edition editor','Edit title, subject, intro, closing, topic, headline, summary, why, source and URL; save','All submitted values persist; changed source clears old evidence',async()=>{const fields={title,subject:'Fictional acceptance subject',intro:'Fictional acceptance introduction. No actual news.',closing:'Fictional acceptance closing.',headline:'Fictional revised headline',summary:'Fictional summary <img src=x onerror=alert(1)>',why:'Fictional importance.',source:'Fictional revised source',url:'https://example.org/acceptance/revised'};for(const [name,value]of Object.entries(fields))await page.locator(`[name="${name}"]`).first().fill(value);await page.getByLabel('Topic',{exact:true}).selectOption('Research');await saveDraft();const saved=(await data()).issues.find(i=>i.id===issueId);for(const key of ['title','subject','intro','closing'])assert.equal(saved[key],fields[key]);for(const key of ['headline','summary','why','source','url'])assert.equal(saved.items[0][key],fields[key]);assert.equal(saved.items[0].source_description,'');assert.equal(saved.topic,'Research');});
  await check('B15','Reopening saved draft','Return to editions and reopen edited title','Edited draft content persists',async()=>{await click('← Back to all editions');await openEdition();assert.equal(await page.getByLabel('Email subject',{exact:true}).inputValue(),'Fictional acceptance subject');});
  await check('B16','Saved preview','Expand saved preview and evidence disclosure','Correct order, text escaping, retained evidence and saved content',async()=>{await page.locator('.draft-preview > summary').click();const preview=page.locator('.draft-preview');assert.equal(await preview.locator('h3').first().innerText(),'Fictional revised headline');assert.equal(await preview.locator('img,script').count(),0);await preview.getByText('Collected source evidence',{exact:true}).first().click();await preview.getByText('Fictional fixture: drafting suggestions',{exact:false}).waitFor();await page.getByLabel('Issue title',{exact:true}).fill('UNSAVED fictional title');assert.equal(await preview.locator('h2').innerText(),title);await page.getByLabel('Issue title',{exact:true}).fill(title);await page.locator('.draft-preview').scrollIntoViewIfNeeded();await shot('saved-preview.png');});
  await check('B17','Version conflict','Save the same draft in a second tab, then attempt a stale save','Stale browser sees reload error and does not overwrite newer content',async()=>{const other=await context.newPage();observe(other);await other.goto(base+'/admin');await other.getByRole('button',{name:new RegExp(title)}).click();await other.locator('[name="subject"]').fill('Newer saved fictional subject');const saved=other.waitForResponse(r=>/\/save$/.test(r.url()));await other.getByRole('button',{name:'Save as draft',exact:true}).click();assert.equal((await saved).status(),200);await click('Save as draft');await toast('Edition changed. Reload before saving.');await other.close();await page.reload();await openEdition();assert.equal(await page.locator('[name="subject"]').inputValue(),'Newer saved fictional subject');});
  await check('B18','Review transition','Submit complete saved fictional edition','REVIEW status and approval button appear',async()=>{await review();});
  await check('B18a','Stale approval regression','Change and re-review fictional content from another client, then click the old approval button','Old tab cannot approve unseen revision; reload shows latest review',async()=>{const current=(await data()).issues.find(i=>i.id===issueId);assert.equal((await api(`/api/admin/issue/${issueId}/save`,{...current,subject:'Unseen fictional revision'})).status(),200);assert.equal((await transition(issueId,'review')).status(),200);await click('✓ Approve reviewed edition');await toast('Edition changed. Reload before continuing.');assert.equal((await data()).issues.find(i=>i.id===issueId).status,'review');await page.reload();await openEdition();await status('REVIEW');});
  await check('B19','Dirty approval guard','Edit reviewed content, then save','Approval is disabled while dirty; saving returns to DRAFT',async()=>{await page.locator('[name="intro"]').fill('Fictional acceptance introduction revised.');assert.equal(await page.getByRole('button',{name:'✓ Approve reviewed edition',exact:true}).isDisabled(),true);await saveDraft();});
  await check('B20','Request revision','Submit again then request revision','REVIEW returns to DRAFT',async()=>{await review();await click('Return to draft');await status('DRAFT');});
  await check('B21','Approval transition','Submit and explicitly approve reviewed fictional edition','APPROVED state and mail-off publish button',async()=>{await review();await approve();});
  await check('B21a','Stale publication regression','Replace and approve a newer fictional revision, then use the old publish button','Old tab cannot publish unseen revision; current edition remains approved',async()=>{const current=(await data()).issues.find(i=>i.id===issueId);assert.equal((await api(`/api/admin/issue/${issueId}/save`,{...current,subject:'Newer approved fictional revision'})).status(),200);for(const action of ['review','approve'])assert.equal((await transition(issueId,action)).status(),200);page.once('dialog',d=>d.accept());await click('Publish on Signal Daily');await toast('Edition changed. Reload before continuing.');assert.equal((await data()).issues.find(i=>i.id===issueId).status,'approved');await page.reload();await openEdition();await status('APPROVED');});
  await check('B22','Dirty publication guard','Edit an approved edition and save','Publish disables while dirty; save invalidates approval',async()=>{await page.locator('[name="closing"]').fill('Fictional acceptance closing, revised after approval.');assert.equal(await page.getByRole('button',{name:'Publish on Signal Daily',exact:true}).isDisabled(),true);await saveDraft();});
  await check('B23','Publication cancellation','Review, approve, click publish and dismiss confirmation','Edition remains APPROVED after cancellation',async()=>{await review();await approve();await publish(false);await status('APPROVED');});
  await check('B24','Fictional publication','Accept local-only publication confirmation','PUBLISHED; immutable fields; zero email deliveries',async()=>{await publish();assert.equal(await page.locator('#issue-form input:not(:disabled), #issue-form textarea:not(:disabled), #issue-form select:not(:disabled)').count(),0);const saved=(await data()).issues.find(i=>i.id===issueId);slug=saved.slug;assert.equal((await data()).mailer,false);await shot('published-editor.png');});
  await check('B25','Edition history','Expand Edition history','created, saved, review, approval, revision and publication events',async()=>{const history=page.locator('details').filter({has:page.locator('summary').filter({hasText:'Edition history'})}).last();await history.locator('summary').click();for(const event of ['created','saved','review','approved','published','revision_requested'])assert.ok((await history.innerText()).includes(event));});
  await check('B26','Published permalink','Open View published edition link','Correct fictional article opens in new reader page',async()=>{const popupPromise=context.waitForEvent('page');await page.getByRole('link',{name:'View published edition ↗',exact:true}).click();const popup=await popupPromise;observe(popup);await popup.waitForLoadState();await popup.getByRole('heading',{name:title,exact:true}).waitFor();assert.equal(await popup.locator('.signal-story').count(),3);assert.equal(await popup.locator('img,script:not([src])').count(),0);await popup.close();await page.goto(base+'/issue/'+slug);await shot('published-reader-desktop.png');});
  await check('B27','Homepage publication listing','Open homepage and click published edition card','Published title appears; link opens correct permalink',async()=>{await page.goto(base);await page.locator('.edition-latest').filter({hasText:title}).click();assert.match(page.url(),new RegExp('/issue/'+slug+'$'));});
  await check('B28','Archive text search','Search exact acceptance title through form','Correct published title returned',async()=>{await page.goto(base+'/archive');await page.getByRole('searchbox',{name:'Search editions'}).fill(title);await click('Search');assert.equal(await page.locator('#archive-grid .issue-card').count(),1);});
  await check('B29','Archive topic filter','Change topic to Tools then Research','Mismatch hides edition; matching topic restores it',async()=>{await page.getByLabel('Topic',{exact:true}).selectOption('Tools');await click('Search');await page.getByText('No editions match.',{exact:false}).waitFor();await page.getByLabel('Topic',{exact:true}).selectOption('Research');await click('Search');assert.equal(await page.locator('#archive-grid .issue-card').count(),1);});
  await check('B30','Empty search','Search nonexistent fictional text','Understandable empty state',async()=>{await page.getByRole('searchbox',{name:'Search editions'}).fill('no-such-fictional-edition');await click('Search');await page.getByText('No editions match.',{exact:false}).waitFor();});
  await check('B31','Private draft visibility','Search unpublished blank edition title','Private blank edition absent from archive',async()=>{await page.goto(base+'/archive?q=Untitled%20AI%20briefing');await page.getByText('No editions match.',{exact:false}).waitFor();});
  await check('P01','API state validation','Attempt direct approval/publication of blank draft; mutate publication; cross-origin and oversized request','Unsafe transitions, edits and requests rejected without tracebacks',async()=>{const privateIssue=(await data()).issues.find(i=>i.title==='Untitled AI briefing');for(const action of ['approve','publish','review'])assert.equal((await transition(privateIssue.id,action)).status(),400);assert.equal((await api(`/api/admin/issue/${issueId}/save`,fixture)).status(),400);const csrf=await context.request.post(base+'/api/admin/manual',{data:fixture});assert.equal(csrf.status(),403);const big=await api('/api/admin/manual',{title:'x'.repeat(141000)});assert.equal(big.status(),400);assert.ok(!(await big.text()).includes('Traceback'));},'protocol');
  await check('B32','Missing route and query handling','Visit unknown route and archive with malformed page parameter','404 useful page; invalid page query safely falls back',async()=>{assert.equal((await page.goto(base+'/missing-acceptance-route')).status(),404);await page.getByRole('link',{name:'Back to home →',exact:true}).click();assert.equal((await page.goto(base+'/archive?page=not-a-number')).status(),200);});
  await check('P02','Pagination fixture preparation','Create and explicitly review/approve/publish 25 fictional editions via authenticated APIs','Sufficient separate synthetic records for actual UI pagination',async()=>{for(let i=0;i<25;i++){const payload={...fixture,title:`Demo: Pagination ${String(i).padStart(2,'0')}`,topic:i%2?'Tools':'AI'};const response=await api('/api/admin/import',payload);assert.equal(response.status(),200);const {issue_id:id}=await response.json();for(const action of ['review','approve','publish'])assert.equal((await transition(id,action)).status(),200);}},'protocol');
  await check('B33','Archive pagination','Click Next and Previous on populated archive','24 cards first page, 2 second page, no overlap or private drafts',async()=>{await page.goto(base+'/archive');const first=await page.locator('#archive-grid .issue-card').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));assert.equal(first.length,24);await page.getByRole('link',{name:'Next →',exact:true}).click();const second=await page.locator('#archive-grid .issue-card').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));assert.equal(second.length,2);assert.ok(!second.some(s=>first.includes(s)));await page.getByRole('link',{name:'← Previous',exact:true}).click();assert.equal(await page.locator('#archive-grid .issue-card').count(),24);});
  for(const [width,height]of [[1440,900],[768,1024],[390,844],[320,844]]) {
    await check('R'+width,'Responsive layout '+width, 'Render homepage, archive, reader and draft editor; inspect geometry','No page overflow or clipped editor controls at requested viewport',async()=>{await page.setViewportSize({width,height});for(const route of ['/', '/archive','/issue/'+slug,'/admin']){await page.goto(base+route);if(route==='/admin'){await page.getByRole('button',{name:/DRAFT Untitled AI briefing/}).click();await page.locator('#issue-form').waitFor();}const geometry=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));assert.ok(geometry.scroll<=geometry.width,route+' overflow: '+JSON.stringify(geometry));}await shot('editor-'+width+'.png');await page.goto(base+'/issue/'+slug);if(width===390)await shot('published-reader-mobile.png');await page.goto(base);if(width===390)await shot('homepage-mobile.png');if(width===1440)await shot('homepage-desktop.png');});
  }
  await page.setViewportSize({width:1440,height:900});
  await check('B38','Keyboard navigation','Press Tab from fresh homepage, use skip link, keyboard search submit','Visible focus, skip link and keyboard-operated search work',async()=>{await page.goto(base);await page.keyboard.press('Tab');assert.equal(await page.locator(':focus').innerText(),'Skip to content');await page.keyboard.press('Enter');assert.match(page.url(),/#main-content$/);await page.goto(base+'/archive');await page.getByRole('searchbox',{name:'Search editions'}).fill(title);await page.getByRole('searchbox',{name:'Search editions'}).press('Enter');assert.equal(await page.locator('#archive-grid .issue-card').count(),1);});
  const AxeBuilder=require(process.env.AXE_PLAYWRIGHT || '@axe-core/playwright').default;
  for(const route of ['/', '/archive','/issue/'+slug,'/admin','import']) {
    await check('A'+route,'Accessibility '+route,'Run Axe WCAG 2.1 A/AA including labels and contrast','No serious or critical accessibility violations',async()=>{await page.goto(base+(route==='import'?'/admin':route));if(route==='/admin')await openEdition();if(route==='import')await page.getByRole('tab',{name:'Import local draft',exact:true}).click();const audit=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();const violations=audit.violations.map(v=>({id:v.id,impact:v.impact,description:v.description,nodes:v.nodes.map(n=>({html:n.html,failureSummary:n.failureSummary}))}));await fs.writeFile(path.join(output,'axe-'+(route==='/'?'home':route.replace(/[^a-z]+/gi,'-'))+'.json'),JSON.stringify(violations,null,2));assert.deepEqual(violations.filter(v=>['serious','critical'].includes(v.impact)),[]);return `${audit.passes.length} checks passed; ${violations.length} violations`;});
  }
  await check('B44','Logout','Log out using dashboard control then request protected data','Login form returns and protected request returns 401',async()=>{await page.goto(base+'/admin');await click('Log out ↗');await page.getByLabel('Editor password').waitFor();assert.equal((await api('/api/admin/data')).status(),401);});
  await check('B45','Session tampering','Install a modified signed session cookie','Protected API returns 401',async()=>{await login();const cookies=await context.cookies();const session=cookies.find(c=>c.name==='sd_session');await context.addCookies([{...session,value:session.value+'tampered'}]);assert.equal((await api('/api/admin/data')).status(),401);await context.clearCookies();await page.reload();await login();});
  await context.storageState({path:path.join(privateDir,'state.json')});
  await fs.writeFile(path.join(privateDir,'journey.json'),JSON.stringify({title,issueId,slug},null,2));
  await check('B46','Browser exceptions','Inspect all observed uncaught page exceptions','Zero uncaught JavaScript exceptions',async()=>assert.deepEqual(pageErrors,[]));
  await fs.copyFile(path.join(output,'browser-results.json'),path.join(output,'browser-main-results.json'));
}
main().catch(async error=>{fatalError=error.message;console.error(error.message);if(page){await page.screenshot({path:path.join(privateDir,'failure.png')}).catch(()=>{});}}).finally(async()=>{await save();await browser?.close();process.exitCode=fatalError||results.some(r=>r.status==='FAIL')?1:0;});
