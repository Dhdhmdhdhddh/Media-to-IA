// Takes a picture of flightradar24.com as it was saved, spread over the years.
const { chromium } = require('playwright'), fs = require('fs');
const WAYBACK = process.env.WAYBACK || 'https://web.archive.org', MINUTES = +(process.env.MINUTES || 45), PAUSE = +(process.env.PAUSE || 3000);
const started = Date.now(), left = () => MINUTES * 60e3 - (Date.now() - started), sleep = ms => new Promise(r => setTimeout(r, ms));
async function list() {
  for (let i = 0; i < 4; i++) {
    try {
      const r = await fetch(WAYBACK + '/cdx/search/cdx?url=flightradar24.com/&output=json&fl=timestamp,original&filter=statuscode:200&collapse=timestamp:6');
      if (r.ok) return (await r.json()).slice(1).map(row => row[0]);
      console.log('list:', r.status);
    } catch (e) { console.log('list:', e.message); }
    await sleep(PAUSE * 8);
  }
  return [];
}
(async () => {
  const all = await list();
  console.log(all.length, 'months', all[0], all[all.length - 1]);
  const first = [], rest = [], seen = new Set();   // one per quarter first, then the other months
  for (const s of all) { const q = s.slice(0, 4) + Math.floor((+s.slice(4, 6) - 1) / 3); (seen.has(q) ? rest : first).push(s); seen.add(q); }
  fs.mkdirSync('home', { recursive: true });
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  let good = 0, bad = 0;
  for (const stamp of [...first, ...rest]) {
    if (left() < 60e3) { console.log('out of time'); break; }
    const context = await browser.newContext({ viewport: { width: 1366, height: 850 }, serviceWorkers: 'block' });
    await context.route('**/*', r => r.request().url().startsWith(WAYBACK) ? r.continue() : r.abort());
    const page = await context.newPage();
    page.on('dialog', d => d.dismiss().catch(() => {}));
    try {
      const answer = await page.goto(`${WAYBACK}/web/${stamp}if_/http://www.flightradar24.com/`, { waitUntil: 'domcontentloaded', timeout: 45000 });
      await page.waitForLoadState('load', { timeout: 20000 }).catch(() => {});
      await sleep(Math.min(PAUSE, 4000));
      await page.evaluate(() => { for (const b of document.querySelectorAll('button,a')) if (/^(accept|agree|i agree|ok|got it|accept all|agree & close|agree and close)/i.test((b.innerText || '').trim())) { b.click(); break; } }).catch(() => {});
      await sleep(Math.min(PAUSE, 800));
      const real = (page.url().match(/\/web\/(\d{14})/) || [])[1] || stamp;
      if (!answer || answer.status() >= 400) throw new Error('status ' + (answer && answer.status()));
      await page.screenshot({ path: `home/${real}.jpg`, type: 'jpeg', quality: 80, timeout: 20000 });
      console.log(real, (await page.title().catch(() => '')).slice(0, 60)); good++; bad = 0;
    } catch (e) { console.log(stamp, 'failed:', e.message.split('\n')[0].slice(0, 90)); bad++; }
    await context.close().catch(() => {});
    await sleep(bad > 2 ? PAUSE * 10 : PAUSE);
    if (bad > 9) { console.log('too many failures, stopping'); break; }
  }
  await browser.close();
  console.log('Done:', good, 'pictures'); process.exit(good ? 0 : 1);
})();
