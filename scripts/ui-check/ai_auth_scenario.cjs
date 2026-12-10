// End-to-end verification: clean prompt bars, zero dots/animations, and full-view Settings sections.
const cp = require('child_process');
const fs = require('fs');
const path = require('path');

module.exports = async ({ page, send, DATA, PROJ }) => {
  const shots = process.env.UI_SHOTS || path.join(require('os').tmpdir(), 'uitest');
  const assert = (cond, msg) => {
    if (!cond) throw new Error(`UI Assertion Failed: ${msg}`);
  };

  const credsRoot = path.join(DATA, '.credentials');
  for (const sub of ['antigravity', 'codex', 'gemini_web']) {
    fs.mkdirSync(path.join(credsRoot, sub), { recursive: true });
  }
  const SAMPLE_AVATAR_URI =
    'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAANElEQVR42mP8z8BQz0BAwMAwauBoGBgY/zMwMDD8Z8ABGBgYGBhGDWBkYGBgIBgGGIAKAKZCAw16X3aJAAAAAElFTkSuQmCC';
  fs.writeFileSync(
    path.join(credsRoot, 'antigravity', 'jay@example.com.json'),
    JSON.stringify({ email: 'jay@example.com', name: 'Jay', avatar_url: SAMPLE_AVATAR_URI, access_token: 'tok', refresh_token: 'ref_1' })
  );
  fs.writeFileSync(
    path.join(credsRoot, 'codex', 'builder@openai.com.json'),
    JSON.stringify({ email: 'builder@openai.com', access_token: 'tok2', refresh_token: 'ref_2', plan_type: 'pro', account_id: 'acct_1' })
  );

  send('get_ai_config', {});
  await page.waitForTimeout(700);

  // 1. Home screen: clean prompt bar (zero added pills/dots) & Account/Settings footer
  assert((await page.locator('.home-ai-cpb').count()) === 0, 'Home prompt bar must stay clean');
  assert((await page.locator('.sidebar-account-bar').count()) === 1, 'Sidebar Account footer missing');
  assert((await page.locator('.sidebar-gear-btn').count()) === 1, 'Sidebar gear button missing');
  await page.screenshot({ path: path.join(shots, '01_home_clean.png') });

  // 2. Collapsed rail view: clean gear icon at bottom (no dots)
  await page.locator('button[title*="Collapse"], button[aria-label*="Collapse"]').first().click();
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(shots, '02_sidebar_collapsed.png') });

  // 3. Open full-view Settings -> Models & test custom monochrome dropdown
  await page.getByRole('button', { name: 'Open settings' }).click();
  await page.waitForTimeout(350);
  assert((await page.locator('.cs-dlg').count()) === 0, 'Must open full view, not pop-up modal');
  assert((await page.locator('.st-page select').count()) === 0, 'Native <select> elements must not exist');
  assert((await page.getByRole('button', { name: /Back to app/i }).count()) === 1, 'Back to app button missing');
  await page.getByRole('button', { name: 'Antigravity model' }).click();
  await page.waitForTimeout(150);
  assert((await page.locator('.st-select-menu').count()) === 1, 'Custom dropdown menu did not open');
  await page.keyboard.press('Escape');
  await page.waitForTimeout(150);
  assert((await page.locator('.st-select-menu').count()) === 0, 'Escape should close dropdown');
  assert((await page.locator('.st-page').count()) === 1, 'Escape from dropdown must keep Settings open');
  await page.screenshot({ path: path.join(shots, '03_settings_models.png') });

  // 4. Switch to Accounts -> test start/cancel OAuth + Gemini Web paste drawer
  await page.getByRole('button', { name: 'Accounts', exact: true }).click();
  await page.waitForTimeout(250);
  assert((await page.getByText('jay@example.com').count()) >= 1, 'Antigravity account missing');
  assert((await page.getByText('builder@openai.com').count()) >= 1, 'Codex account missing');
  await page.screenshot({ path: path.join(shots, '04_settings_accounts.png') });

  await page.getByRole('button', { name: 'Sign in with ChatGPT' }).click();
  await page.waitForTimeout(400);
  assert((await page.getByText('Waiting for browser sign-in').count()) >= 1, 'Pending state missing');
  await page.getByRole('button', { name: 'Cancel' }).first().click();
  await page.waitForTimeout(250);

  await page.getByRole('button', { name: 'Paste cookies' }).click();
  await page.waitForTimeout(200);
  await page.screenshot({ path: path.join(shots, '05_settings_accounts_cookies.png') });

  // 5. Switch to Compute -> verify dropdown & expandable Configure drawer
  await page.getByRole('button', { name: 'Compute', exact: true }).click();
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(shots, '06_settings_compute.png') });
  await page.getByRole('button', { name: 'Configure' }).click();
  await page.waitForTimeout(200);
  await page.screenshot({ path: path.join(shots, '07_settings_compute_expanded.png') });

  // 6. Switch to General -> verify paths + Open folder buttons
  await page.getByRole('button', { name: 'General', exact: true }).click();
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(shots, '08_settings_general.png') });

  // 7. Return via Back to app -> Home stays crisp
  await page.getByRole('button', { name: /Back to app/i }).click();
  await page.waitForTimeout(250);
  assert((await page.locator('.st-page').count()) === 0, 'Settings did not close on Back to app');
};
