const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const http = require('http'), fs = require('fs'), os = require('os'), path = require('path'), cp = require('child_process');
const REPO = path.resolve(__dirname, '..', '..'), OUT = REPO + '/out/renderer';
const SHOTS = process.env.UI_SHOTS || path.join(os.tmpdir(), 'uitest');
fs.mkdirSync(SHOTS, { recursive: true });
const DATA = fs.mkdtempSync(SHOTS + '/data-'), PROJ = fs.mkdtempSync(SHOTS + '/proj-');
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };
const srv = http.createServer((q, r) => {
  let p = path.join(OUT, decodeURIComponent(q.url.split('?')[0])); if (p.endsWith('/')) p += 'index.html';
  fs.readFile(p, (e, d) => e ? (r.writeHead(404), r.end()) : (r.writeHead(200, { 'content-type': types[path.extname(p)] || 'application/octet-stream' }), r.end(d)));
});
(async () => {
  await new Promise(r => srv.listen(8765, r));
  const venvPy = process.platform === 'win32'
    ? path.join(REPO, '.venv', 'Scripts', 'python.exe')
    : path.join(REPO, '.venv', 'bin', 'python');
  const pyExe = fs.existsSync(venvPy) ? venvPy : (process.platform === 'win32' ? 'python' : 'python3');
  const pyEnv = {
    ...process.env,
    PYTHONUNBUFFERED: '1',
    O5_CREDS_DIR: path.join(DATA, '.credentials'),
    O5_ISOLATE_CREDS: '1',
  };
  if (process.platform === 'linux') pyEnv.MUJOCO_GL = 'egl';
  const py = cp.spawn(pyExe, ['server.py'], { cwd: REPO, env: pyEnv });
  let id = 0, ready = false, projects = [], page, buf = '';
  const log = [];
  py.stderr.on('data', d => log.push('PY ' + d.toString().slice(0, 300)));
  const push = m => page && page.evaluate(m => window.__push(m), m).catch(() => {});
  py.stdout.on('data', c => {
    buf += c; let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line) continue;
      let m; try { m = JSON.parse(line); } catch { continue; }
      if (m.event === 'ready') { send('set_data_dir', { path: DATA }); setTimeout(() => send('list_projects', {}), 800); continue; }
      if (Array.isArray(m.result)) { projects = m.result; if (!ready) { ready = true; push({ event: 'ready', projects }); } }
      push(m);
    }
  });
  const send = (method, params) => { py.stdin.write(JSON.stringify({ id: ++id, method, params }) + '\n'); return id; };
  const browser = await chromium.launch();
  page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 300)); });
  page.on('pageerror', e => errors.push('PAGEERROR ' + e.message.slice(0, 300)));
  await page.exposeFunction('__send', (m, p) => send(m, p));
  await page.exposeFunction('__status', () => ({ ready, projects }));
  await page.exposeFunction('__readFile', f => { try { return Array.from(fs.readFileSync(f)); } catch { return null; } });
  await page.addInitScript(({ PROJ }) => {
    const listeners = new Set();
    window.__openedUrls = [];
    window.__push = m => {
      for (const fn of Array.from(listeners)) {
        try { fn(m); } catch {}
      }
    };
    window.api = new Proxy({
      getBackendStatus: () => window.__status(),
      send: (m, p) => window.__send(m, p),
      sendGuidance: (message, files = []) => window.__send('send_guidance', { message, files }),
      resumeBuild: (slug, instruction = '', files = []) => window.__send('resume_build', { slug, instruction, files }),
      createProject: (name, path) => window.__send('create_project', { name, path }),
      openProject: (path, name) => window.__send('open_project', { path, name }),
      listChats: project => window.__send('list_chats', { project }),
      newChat: (project, prompt) => window.__send('new_chat', { project, prompt }),
      getChat: (project, chatId) => window.__send('get_chat', { project, chat_id: chatId }),
      deleteChat: (project, chatId) => window.__send('delete_chat', { project, chat_id: chatId }),
      readFile: async f => { const a = await window.__readFile(f); return a ? new Uint8Array(a).buffer : null; },
      openUrl: async u => { window.__openedUrls.push(u); },
      captureGeminiWebLogin: async () => window.__mockGeminiWebCapture || { ok: false, cancelled: true },
      clearGeminiWebLoginSession: async () => ({ ok: true }),
      selectDirectory: async () => PROJ,
      getPathForFile: () => '',
      getStarterAssetPath: async f => f,
      onBackendMessage: c => { listeners.add(c); return () => listeners.delete(c); },
      removeAllBackendListeners: () => { listeners.clear(); },
    }, { get: (t, k) => k in t ? t[k] : (() => Promise.resolve(null)) });
  }, { PROJ });
  await page.goto('http://localhost:8765/');
  await page.waitForTimeout(4000);
  await page.screenshot({ path: SHOTS + '/01_home.png' });
  fs.writeFileSync(SHOTS + '/state.json', JSON.stringify({ errors, log, ready, projects: projects.length, DATA, PROJ }));
  global.H = { page, send, browser, py, srv, errors, log, DATA, PROJ };
  if (process.argv[2]) await require(path.resolve(process.argv[2]))(global.H);
  await browser.close(); py.kill(); srv.close();
  console.log(JSON.stringify({ ready, errors, log: log.slice(0, 5) }, null, 1));
})();
