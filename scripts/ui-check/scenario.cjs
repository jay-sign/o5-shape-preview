// A tour of the real UI over the real backend: create a project, seed results, open each screen, screenshot it.
const cp = require('child_process'), path = require('path');
module.exports = async ({ page, send, PROJ }) => {
  const shots = process.env.UI_SHOTS || '/tmp/uitest';
  send('create_project', { name: 'x', path: PROJ });
  await page.waitForTimeout(3000);
  console.log(cp.execSync(`python3 ${path.join(__dirname, 'seed.py')} ${PROJ}`, { timeout: 120000 }).toString());
  send('open_project', { path: PROJ, name: 'x' });
  await page.waitForTimeout(2500);
  await page.getByText(path.basename(PROJ)).first().click();
  await page.locator('svg').nth(3).click().catch(() => {});
  await page.waitForTimeout(1200);
  for (const [name, file] of [['Flood Mitigation Planner', 'exp1'], ['Life on Another World', 'exp2'], ['World Setup', 'world']]) {
    await page.getByText(name).first().click();
    await page.waitForTimeout(3000);
    await page.screenshot({ path: `${shots}/tour_${file}.png` });
    console.log(name, 'Explore 3D buttons:', await page.getByText('Explore 3D').count());
  }
};
