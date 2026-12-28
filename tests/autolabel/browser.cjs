// Optional Chrome smoke test. Playwright is a development tool, not a runtime dependency.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { once } = require('node:events');
const assert = require('node:assert/strict');
const path = require('node:path');

async function main() {
  const proc = spawn(process.env.PYTHON || '.venv/bin/python', ['-B', path.join(__dirname, 'demo.py')], {
    stdio: ['ignore', 'pipe', 'inherit']
  });
  let browser;
  try {
    const lines = createInterface({input: proc.stdout});
    const [url] = await Promise.race([
      once(lines, 'line'), once(proc, 'exit').then(() => { throw new Error('Demo failed to start'); })
    ]);
    browser = await chromium.launch({channel: 'chrome', headless: true});
    const context = await browser.newContext({viewport: {width: 1440, height: 900}, deviceScaleFactor: 2});
    const page = await context.newPage();
    const errors = [];
    const saves = [];
    page.setDefaultTimeout(7500);
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.url().endsWith('/api')) {
        const data = r.request().postDataJSON();
        if (r.status() !== 200) errors.push(`${data.op}: ${r.status()}`);
        if (data.op === 'save' && r.ok()) saves.push(data);
      }
    });
    const click = id => page.locator('#'+id).click();
    const key = k => page.keyboard.press(k);
    const count = async n => page.waitForFunction(n => document.querySelectorAll('#list .item').length === n &&
      document.getElementById('stageMessage').hidden, n);
    const saved = () => page.waitForFunction(() => document.getElementById('saveText').textContent === 'Guardado');
    const shot = async name => {
      if (process.env.DEMO_CAPTURE) await page.screenshot({
        path: path.join(process.env.DEMO_CAPTURE, name+'.png'), scale:'css'
      });
    };
    const button = i => page.locator('#list .item').nth(i);
    await page.addInitScript(() => {
      // Observe destination rectangles of the generated drawings, never pixels.
      const draw = CanvasRenderingContext2D.prototype.drawImage;
      CanvasRenderingContext2D.prototype.drawImage = function(image, x, y, w, h) {
        window.bounds = [-x/w, -y/h, (this.canvas.clientWidth-x)/w, (this.canvas.clientHeight-y)/h];
        return draw.apply(this, arguments);
      };
    });
    await page.goto(url);
    await count(4);
    assert(!page.url().includes('#'));
    const second = await page.context().newPage();
    const refused = second.waitForResponse(r => r.url().endsWith('/api'));
    await second.goto(url);
    assert.equal((await refused).status(), 409);
    await second.locator('#warning').waitFor();
    assert.equal(await second.locator('#list .item').count(), 0);
    await second.close();
    await page.bringToFront();
    await shot('demo');
    await click('hide');
    for (let i=0; i<15; i++) {
      await key('g');
      assert.equal(await page.textContent('#zone'), `${i+1}/15`);
      const [l,t,r,b] = await page.evaluate(() => new Promise(resolve =>
        requestAnimationFrame(() => resolve(window.bounds))));
      const row = Math.floor(i/3), col = row % 2 ? 2-i%3 : i%3;
      assert(l <= col/3 && t <= row/5 && r >= (col+1)/3 && b >= (row+1)/5);
    }
    await key('Shift+g');
    assert.equal(await page.textContent('#zone'), '14/15');
    await key('f');
    await key('h');
    assert.equal(saves.length, 0);
    await page.selectOption('#stateFilter', 'both');
    await count(1);
    await page.selectOption('#stateFilter', '');
    await page.selectOption('#modelFilter', 'NanoDet');
    await count(2);
    await page.selectOption('#modelFilter', '');
    await count(4);
    let lost = null;
    await page.route('**/api', async route => {
      const request = route.request();
      const data = request.postDataJSON();
      if (data.op !== 'save' || lost) return route.continue();
      const original = await route.fetch();
      assert.equal(original.status(), 200);
      lost = data;
      await route.abort('failed');
    });
    await button(0).click();
    await key('a');
    await key('Control+s');
    await page.locator('#warning').waitFor();
    assert.equal(await page.textContent('#saveText'), 'Sin guardar');
    await click('retrySave');
    await saved();
    assert.deepEqual(saves.at(-1), lost);
    assert.equal(saves.at(-1).row.objects[0].status, 'accepted');
    await key('Tab');
    await key('Alt+ArrowRight');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].status, 'corrected');
    await key('Control+z');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].status, 'pending');
    await key('Control+Shift+z');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].status, 'corrected');
    await shot('selection');
    await key('r');
    await page.locator('#dialog textarea').fill('Otra clase');
    await click('confirm');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].category, 'other');
    await key('u');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].category, 'bottle');
    await key('d');
    await page.locator('#dialog textarea').fill('Duplicado');
    await click('confirm');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].status, 'rejected');
    await click('restore');
    await saved();
    assert.equal(saves.at(-1).row.objects[1].status, 'pending');
    await click('fit');
    await click('clear');
    await key('n');
    const cv = await page.locator('#canvas').boundingBox();
    const x = cv.x + cv.width/2, y = cv.y + cv.height*.65;
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x+50, y+80, {steps: 3});
    await page.mouse.up();
    await count(5);
    await saved();
    const manual = saves.at(-1).row.objects.at(-1);
    assert.equal(manual.status, 'manual');
    await page.mouse.move(x+50, y+80);
    await page.mouse.down();
    await page.mouse.move(x+65, y+90, {steps: 3});
    await page.mouse.up();
    await saved();
    const resized = saves.at(-1).row.objects.at(-1);
    assert.deepEqual(resized.box.slice(0,2), manual.box.slice(0,2));
    assert(resized.box[2] > manual.box[2] && resized.box[3] > manual.box[3]);
    await key('b');
    await count(6);
    await page.keyboard.down('Alt');
    await page.mouse.click(x+32, y+42);
    const overlap = await page.textContent('#selectionTitle');
    await page.mouse.click(x+32, y+42);
    assert.notEqual(await page.textContent('#selectionTitle'), overlap);
    await page.keyboard.up('Alt');
    await key('Control+z');
    await count(5);
    await key('Control+z');
    await saved();
    assert.deepEqual(saves.at(-1).row.objects.at(-1).box, manual.box);
    await page.mouse.wheel(0, -180);
    await click('fullscreen');
    await page.waitForFunction(() => document.fullscreenElement !== null);
    await click('fullscreen');
    await page.waitForFunction(() => !document.fullscreenElement);
    await page.setViewportSize({width: 1024, height: 670});
    await shot('compact');
    await click('collapse');
    await click('collapse');
    await click('fit');
    await click('next');
    await count(1);
    await click('prev');
    await count(5);
    await click('selectAll');
    await click('accept');
    assert.equal(await page.textContent('#dialogTitle'), 'Aceptar 5 cajas');
    await click('cancel');
    await click('accept');
    await click('confirm');
    await saved();
    assert.deepEqual(saves.at(-1).row.objects.at(-1).box, manual.box);
    await page.setViewportSize({width: 1280, height: 800});
    for (let i=0;i<4;i++) {
      if (i) {
        await click('next');
        await count([5,1,0,84][i]);
      }
      if (i === 3) await shot('dense');
      if (i === 1) {
        await button(0).click();
        await key('q');
        await page.locator('#dialog textarea').fill('Reflejo');
        await click('confirm');
      }
      await click('imageTab');
      const decision = ['Exhaustiva', 'Parcial', 'Sin botellas', 'Rechazada'][i];
      await page.selectOption('#decision', {label:decision});
      for (const [field, value] of [['lighting','Sombras'],['occlusion','Sí'],['truncated','No']]) {
        await page.selectOption('#'+field, {label:value});
      }
      if (i % 2) {
        await page.locator('#note').fill('Ejemplo');
        await key('a');
        await key('ArrowRight');
        assert.equal(await page.inputValue('#note'), 'Ejemploa');
      }
      await click('review');
      if (!(i % 2)) {
        assert(await page.isDisabled('#confirm'));
        await page.check('#dialog input[type=checkbox]');
      }
      await click('confirm');
      await saved();
      assert.equal(saves.at(-1).row.done, true);
    }
    await click('export');
    await click('confirm');
    await page.locator('#end').waitFor();
    assert.equal(await page.textContent('#endTitle'), 'Lote exportado');
    assert.deepEqual(errors, []);
    console.log(`Chrome ${browser.version()}: 4 drawings, ${saves.length} saves, export OK.`);
  } finally {
    await browser?.close();
    if (proc.exitCode === null) proc.kill();
  }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
