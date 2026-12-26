/*
 * Browser test for the GoHighLevel paste-in block (web/ghl-home-cost-calculator.html).
 * Loads it inside a host page and compares results with calc.js.
 * Usage: NODE_PATH=/opt/node22/lib/node_modules node web/tests/ghl-calculator.test.js
 */
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const calc = require("../js/calc.js");
const SHOTS = process.env.SCREENSHOT_DIR || "";
const block = fs.readFileSync(path.join(__dirname, "../ghl-home-cost-calculator.html"), "utf8");
const n = (s) => parseFloat(String(s).replace(/[^0-9.]/g, ""));

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => r.abort());
  await page.setContent(
    `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}</style></head><body><h1 id="host">Host page</h1>${block}</body></html>`,
    { waitUntil: "domcontentloaded" }
  );
  const val = (id) => page.inputValue("#" + id);
  assert.deepStrictEqual(
    [await val("prime"), await val("disc"), await val("legal"), await val("insp")],
    ["4.95", "0.25", "1,500", "0"]
  );
  assert.strictEqual(await page.textContent("#rateOut"), "4.70%");
  assert.strictEqual(await page.textContent("#rCash"), "$192,105"); // 179,800 + 14,455 - 4,000 + 1,500 + 350
  assert.ok((await page.textContent("#rows")).includes("−$4,000"));
  assert.ok(!(await page.textContent("#rows")).includes("Home inspection"));
  assert.notStrictEqual(await page.$eval("#host", (e) => getComputedStyle(e).fontSize), "42px", "styles stay in the block");
  if (SHOTS) await page.screenshot({ path: SHOTS + "/ghl-desktop.png", fullPage: true });

  const FEE = 102.56 * 1.13;
  let checked = 0;
  for (const price of [350000, 575000, 899000, 1200000, 1499000, 1600000, 2500000, 3500000, 5000000, 12000000, 25000000])
    for (const tor of [true, false])
      for (const ftb of [true, false])
        for (const pct of [5, 10, 20, 35]) {
          await page.fill("#price", String(price));
          await page.fill("#downPct", String(pct));
          await page.click(`[data-key=loc] [data-v=${tor ? "toronto" : "ontario"}]`);
          await page.click(`[data-key=fthb] [data-v=${ftb ? "yes" : "no"}]`);
          const down = Math.max((price * pct) / 100, calc.minDownPayment(price));
          const ltt = calc.ontarioLTT(price) - (ftb ? calc.ontarioFtbRebate(price) : 0) +
            (tor ? calc.torontoLTT(price) - (ftb ? calc.torontoFtbRebate(price) : 0) + FEE : 0);
          // 30-year insured mortgages (first-time buyers) carry a 0.20% surcharge
          const insured = down / price < 0.2 - 1e-9 && price < 1500000;
          const premRate = insured ? calc.cmhcPremiumRate(price, down) + (ftb ? 0.002 : 0) : 0;
          const prem = (price - down) * premRate;
          const want = down + ltt + prem * 0.08 + 1500 + 350;
          const got = n(await page.textContent("#rCash"));
          assert.ok(Math.abs(got - want) <= 1, `cash ${got} != ${want} @ ${price}/${pct}/${tor}/${ftb}`);
          const pay = calc.monthlyPayment(price - down + prem, 0.047, insured && !ftb ? 25 : 30);
          const gotPay = n(await page.textContent("#mrows tr:first-child td:last-child"));
          assert.ok(Math.abs(gotPay - pay) <= 1, `payment ${gotPay} != ${pay} @ ${price}/${pct}/${tor}/${ftb}`);
          checked++;
        }
  await page.click("[data-key=loc] [data-v=toronto]");
  await page.fill("#price", "5000000");
  assert.ok((await page.textContent("#rows")).includes("$159,975"));

  await page.fill("#price", "899000");
  await page.fill("#downPct", "20");
  await page.click("[data-key=fthb] [data-v=yes]");
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "no sideways scroll on phones");
  assert.ok(await page.isVisible("#bCash"));
  assert.strictEqual(await page.textContent("#bCash"), await page.textContent("#rCash"));
  if (SHOTS) {
    await page.evaluate(() => scrollTo(0, 300));
    await page.screenshot({ path: SHOTS + "/ghl-phone.png" });
    await page.evaluate(() => scrollTo(0, 1e6));
    await page.screenshot({ path: SHOTS + "/ghl-phone-end.png" });
  }
  assert.deepStrictEqual(errors, []);
  await browser.close();
  console.log(`GHL calculator OK (${checked} scenarios matched calc.js)`);
})().catch((e) => { console.error(e); process.exit(1); });
