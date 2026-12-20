// Refresh Pinnacle odds:
//   odds.csv        UEFA Champions League winner (outright) prices
//   match_odds.csv  1X2 prices for upcoming senior matches involving any UCL club
//                   (Champions League, domestic leagues and cups)
// Loads Pinnacle's public Champions League page in a headless browser and reads
// the odds data the site itself uses. Run: node update_odds.js
// Exits non-zero (leaving both files untouched) if the data can't be read.
const { chromium } = require('playwright');
const fs = require('fs');

const PAGE = 'https://www.pinnacle.com/en/soccer/uefa-champions-league/matchups/';
const API = 'https://guest.api.arcadia.pinnacle.com/0.1';
const SKIP_LEAGUE = /U\d{2}|Women|Feminine|Femenina|Frauen|Youth|Primavera|Reserve|Corners|Bookings|Friendl/i;
const americanToDecimal = a => (a > 0 ? 1 + a / 100 : 1 + 100 / -a);
const csvCell = s => (/[",]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ locale: 'en-CA' });
  const data = {};
  let headers = null;
  page.on('request', r => {
    if (!headers && r.url().startsWith(API)) headers = r.headers();
  });
  page.on('response', async r => {
    const m = r.url().match(/arcadia\.pinnacle\.com\/0\.1\/leagues\/\d+\/(matchups|markets\/straight)$/);
    if (m && r.ok()) { try { data[m[1]] = await r.json(); } catch (e) {} }
  });
  await page.goto(PAGE, { timeout: 90000, waitUntil: 'networkidle' }).catch(() => {});
  for (let i = 0; i < 30 && !(data.matchups && data['markets/straight']); i++) await page.waitForTimeout(1000);
  if (!data.matchups || !data['markets/straight'] || !headers) throw new Error('Pinnacle odds data did not load');

  // ---- Winner market ----
  const winner = data.matchups.find(m => m.type === 'special'
    && /Champions League.*Winner/i.test(m.special?.description || ''));
  if (!winner) throw new Error('No Champions League Winner market on Pinnacle');
  const names = Object.fromEntries(winner.participants.map(p => [p.id, p.name]));
  const market = data['markets/straight'].find(m => m.matchupId === winner.id && m.type === 'moneyline');
  if (!market) throw new Error('Winner market has no prices');
  const winnerRows = market.prices
    .filter(p => names[p.participantId])
    .map(p => [names[p.participantId], americanToDecimal(p.price)])
    .sort((a, b) => a[1] - b[1]);
  if (winnerRows.length < 16) throw new Error(`Only ${winnerRows.length} teams priced; not updating`);

  // ---- Match odds for every upcoming match involving a UCL club ----
  const H = {};
  for (const k of ['x-api-key', 'x-device-uuid', 'accept', 'content-type', 'referer']) if (headers[k]) H[k] = headers[k];
  const get = async path => {
    const r = await page.request.get(API + path, { headers: H, timeout: 60000 });
    if (!r.ok()) throw new Error(`Pinnacle ${path} HTTP ${r.status()}`);
    return r.json();
  };
  const allMatchups = await get('/sports/29/matchups?withSpecials=false');
  const allMarkets = await get('/sports/29/markets/straight?primaryOnly=true&withSpecials=false');
  await browser.close();

  const uclClubs = new Set(winnerRows.map(([n]) => n));  // priced teams only (the market lists some eliminated clubs)
  for (const m of data.matchups) if (m.type === 'matchup') for (const p of m.participants) uclClubs.add(p.name);

  const moneyline = new Map();
  for (const m of allMarkets) {
    if (m.type === 'moneyline' && m.period === 0 && !m.isAlternate && m.status === 'open') moneyline.set(m.matchupId, m);
  }
  const now = Date.now();
  const matchRows = [];
  for (const m of allMatchups) {
    if (m.type !== 'matchup' || m.units !== 'Regular' || m.parentId || m.isLive) continue;
    if (SKIP_LEAGUE.test(m.league?.name || '') || new Date(m.startTime).getTime() <= now) continue;
    const home = m.participants.find(p => p.alignment === 'home')?.name;
    const away = m.participants.find(p => p.alignment === 'away')?.name;
    if (!home || !away || !(uclClubs.has(home) || uclClubs.has(away))) continue;
    const ml = moneyline.get(m.id);
    if (!ml) continue;
    const price = Object.fromEntries(ml.prices.map(p => [p.designation, americanToDecimal(p.price)]));
    if (!(price.home && price.draw && price.away)) continue;
    matchRows.push([m.league.name, m.startTime, home, away, price.home, price.draw, price.away]);
  }
  matchRows.sort((a, b) => a[1].localeCompare(b[1]) || a[2].localeCompare(b[2]));

  fs.writeFileSync('odds.csv', 'Team,Odds\n' + winnerRows.map(([n, o]) => `${n},${o.toFixed(3)}`).join('\n') + '\n');
  fs.writeFileSync('match_odds.csv', 'Competition,Start,Home,Away,OddsHome,OddsDraw,OddsAway\n'
    + matchRows.map(r => [...r.slice(0, 4).map(csvCell), ...r.slice(4).map(o => o.toFixed(3))].join(',')).join('\n') + '\n');
  console.log(`odds.csv: ${winnerRows.length} teams from "${winner.special.description}"`);
  console.log(`match_odds.csv: ${matchRows.length} upcoming matches`);
})().catch(e => { console.error('ERROR:', e.message); process.exit(1); });
