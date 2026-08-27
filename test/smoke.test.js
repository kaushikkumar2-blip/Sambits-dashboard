// Smoke test: boots the real server as a child process against DATABASE_URL
// and exercises the golden path over HTTP. No mocks - catches config/boot
// regressions that unit tests on individual routes would miss.
const { spawn } = require('child_process');
const path = require('path');

const PORT = process.env.TEST_PORT || 3999;
const BASE = `http://localhost:${PORT}`;
const BOOT_TIMEOUT_MS = 15000;

let failures = 0;
function assert(cond, msg) {
  if (cond) {
    console.log(`  ok - ${msg}`);
  } else {
    console.error(`  FAIL - ${msg}`);
    failures++;
  }
}

function waitForHealth(deadline) {
  return fetch(`${BASE}/api/health`)
    .then(res => res.ok)
    .catch(() => false)
    .then(ok => {
      if (ok) return true;
      if (Date.now() > deadline) return false;
      return new Promise(r => setTimeout(r, 300)).then(() => waitForHealth(deadline));
    });
}

async function run() {
  const child = spawn(process.execPath, [path.join(__dirname, '..', 'server.js')], {
    cwd: path.join(__dirname, '..'),
    env: { ...process.env, PORT: String(PORT), NODE_ENV: 'test' },
    stdio: ['ignore', 'pipe', 'pipe']
  });

  let bootLog = '';
  child.stdout.on('data', d => { bootLog += d.toString(); });
  child.stderr.on('data', d => { bootLog += d.toString(); });

  try {
    const up = await waitForHealth(Date.now() + BOOT_TIMEOUT_MS);
    assert(up, 'server boots and /api/health responds');
    if (!up) {
      console.error(bootLog);
      process.exitCode = 1;
      return;
    }

    const health = await fetch(`${BASE}/api/health`).then(r => r.json());
    assert(health.status === 'ok', '/api/health returns status ok');

    const botRes = await fetch(`${BASE}/wp-admin`, { redirect: 'manual' });
    assert(botRes.status === 404, 'known bot-scanner path is blocked with 404');

    const rootRes = await fetch(`${BASE}/`, { redirect: 'manual' });
    assert(rootRes.status === 302 && rootRes.headers.get('location') === '/login', 'root redirects to /login');

    const meRes = await fetch(`${BASE}/api/me`);
    assert(meRes.status === 401, '/api/me without auth is unauthorized');

    // Regression: requireAuth used req.path (mount-relative) instead of
    // req.originalUrl, so sub-router API routes (files/users) redirected to
    // /login instead of returning 401 JSON like top-level routes did.
    const filesListRes = await fetch(`${BASE}/api/files/list`, { redirect: 'manual' });
    assert(filesListRes.status === 401, 'sub-router API route (/api/files/list) without auth returns 401, not a redirect');

    const profileRes = await fetch(`${BASE}/api/users/profile`, { redirect: 'manual' });
    assert(profileRes.status === 401, 'sub-router API route (/api/users/profile) without auth returns 401, not a redirect');

    const loginRes = await fetch(`${BASE}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: 'nonexistent@example.com', password: 'wrong' })
    });
    assert(loginRes.status === 401, 'login with unknown credentials is rejected');

    const regRes = await fetch(`${BASE}/api/users/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'Test', email: 'not-an-email', password: 'short' })
    });
    assert(regRes.status === 400, 'register rejects invalid email/weak password');

    const loginFile = await fetch(`${BASE}/login`);
    const loginHtml = await loginFile.text();
    assert(loginFile.status === 200 && !loginHtml.includes('NONCE_PLACEHOLDER'), '/login page renders with CSP nonce injected');

  } finally {
    child.kill();
  }

  if (failures > 0) {
    console.error(`\n${failures} smoke test check(s) failed.`);
    process.exitCode = 1;
  } else {
    console.log('\nAll smoke checks passed.');
  }
}

run().catch(err => {
  console.error('Smoke test crashed:', err);
  process.exitCode = 1;
});
