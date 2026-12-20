// Refresh odds.csv with Pinnacle's "UEFA Champions League ... Winner" prices.
// Loads Pinnacle's public Champions League page in a headless browser and reads
// the odds data that page itself loads. Run: node update_odds.js
// Exits non-zero (and leaves odds.csv untouched) if the market can't be read.
const { chromium } = require('playwright');
const fs = require('fs');

const PAGE = 'https://www.pinnacle.com/en/soccer/uefa-champions-league/matchups/';
const americanToDecimal = a => (a > 0 ? 1 + a / 100 : 1 + 100 / -a);

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ locale: 'en-CA' });
  const data = {};
  page.on('response', async r => {
    const m = r.url().match(/arcadia\.pinnacle\.com\/0\.1\/leagues\/\d+\/(matchups|markets\/straight)$/);
    if (m && r.ok()) { try { data[m[1]] = await r.json(); } catch (e) {} }
  });
  await page.goto(PAGE, { timeout: 90000, waitUntil: 'networkidle' }).catch(() => {});
  for (let i = 0; i < 30 && !(data.matchups && data['markets/straight']); i++) await page.waitForTimeout(1000);
  await browser.close();
  if (!data.matchups || !data['markets/straight']) throw new Error('Pinnacle odds data did not load');

  const winner = data.matchups.find(m => m.type === 'special'
    && /Champions League.*Winner/i.test(m.special?.description || ''));
  if (!winner) throw new Error('No Champions League Winner market on Pinnacle');
  const names = Object.fromEntries(winner.participants.map(p => [p.id, p.name]));
  const market = data['markets/straight'].find(m => m.matchupId === winner.id && m.type === 'moneyline');
  if (!market) throw new Error('Winner market has no prices');

  const rows = market.prices
    .filter(p => names[p.participantId])
    .map(p => [names[p.participantId], americanToDecimal(p.price)])
    .sort((a, b) => a[1] - b[1]);
  if (rows.length < 16) throw new Error(`Only ${rows.length} teams priced; not updating`);

  fs.writeFileSync('odds.csv', 'Team,Odds\n' + rows.map(([n, o]) => `${n},${o.toFixed(3)}`).join('\n') + '\n');
  console.log(`odds.csv: ${rows.length} teams from "${winner.special.description}"`);
})().catch(e => { console.error('ERROR:', e.message); process.exit(1); });
