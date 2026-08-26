// FILE: server.js (ROOT folder)
const express      = require('express');
const session      = require('express-session');
const cookieParser = require('cookie-parser');
const helmet       = require('helmet');
const cors         = require('cors');
const rateLimit    = require('express-rate-limit');
const path         = require('path');
const crypto       = require('crypto');
const fs           = require('fs');
require('dotenv').config();

const { initDB, dbGet, dbRun } = require('./database');
const authRoutes      = require('./routes/auth');
const fileRoutes      = require('./routes/files');
const userRoutes      = require('./routes/users');
const { requireAuth, checkIPAllowlist } = require('./middleware/auth');

const app = express();
app.disable('x-powered-by');
app.set('trust proxy', 1);

// ── IP Allowlist ──────────────────────────────────────────────────────────────
app.use(checkIPAllowlist);

// ── Block common bot/scanner paths ──────────────────────────────────────────
const botPaths = [
  '/wp-admin', '/wp-login', '/admin', '/phpmyadmin',
  '/.env', '/config', '/backup', '/shell', '/api/v1',
  '/actuator', '/.git', '/robots.txt'
];

app.use((req, res, next) => {
  if (botPaths.some(p => req.path.toLowerCase().startsWith(p))) {
    return res.status(404).send('Not found');
  }
  next();
});

// ── Step 1: Generate nonce for every request ────────────────────────────────
app.use((req, res, next) => {
  res.locals.nonce = crypto.randomBytes(16).toString('base64');
  next();
});

// ── Step 2: Helmet with nonce-based CSP ─────────────────────────────────────
app.use((req, res, next) => {
  helmet({
    contentSecurityPolicy: {
      directives: {
        defaultSrc:    ["'self'"],
        scriptSrc:     [
          "'self'",
          "https://cdn.jsdelivr.net",
          "https://cdnjs.cloudflare.com",
          (req, res) => `'nonce-${res.locals.nonce}'`
        ],
        scriptSrcAttr: ["'none'"],
        styleSrc:      ["'self'", "'unsafe-inline'"],
        imgSrc:        ["'self'", "data:"],
        connectSrc:    ["'self'"],
        frameAncestors: ["'none'"],      // ← stops clickjacking
        formAction:     ["'self'"],      // ← forms can only submit to your server
        baseUri:        ["'self'"]       // ← stops base tag injection
      }
    },
    hsts:            process.env.NODE_ENV === 'production',
    frameguard:      { action: 'deny' },       // ← no iframes
    noSniff:         true,                     // ← no MIME sniffing
    referrerPolicy:  { policy: 'no-referrer' } // ← hides your URL from external sites
  })(req, res, next);
});

// ── Rate Limiting ───────────────────────────────────────────────────────────
const loginLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 10,
  message: 'Too many login attempts. Please wait 15 minutes.'
});
app.use('/api/auth', loginLimiter);
app.use('/api/users/register', rateLimit({ windowMs: 60 * 60 * 1000, max: 5, message: 'Too many registrations.' }));

// ── Core Middleware ─────────────────────────────────────────────────────────
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use(cookieParser());

// ── Session ─────────────────────────────────────────────────────────────────
app.use(session({
  secret: process.env.SESSION_SECRET,
  resave: false,
  saveUninitialized: false,
  cookie: {
    httpOnly: true,
    secure:   process.env.NODE_ENV === 'production',
    sameSite: 'strict',
    maxAge:   4 * 60 * 60 * 1000
  }
}));

// ── CORS ────────────────────────────────────────────────────────────────────
app.use(cors({
  origin:      process.env.ALLOWED_ORIGIN,
  credentials: true
}));

// ── Root → redirect to login ────────────────────────────────────────────────
app.get('/', (req, res) => {
  res.redirect('/login');
});

// ── Login page — inject nonce into HTML ─────────────────────────────────────
app.get('/login', (req, res) => {
  const loginFile = path.join(__dirname, 'public/login/index.html');
  let html = fs.readFileSync(loginFile, 'utf8');
  html = html.replace(/NONCE_PLACEHOLDER/g, res.locals.nonce);
  res.setHeader('Content-Type', 'text/html');
  res.send(html);
});

// ── Register + Setup 2FA pages ───────────────────────────────────────────────
app.get('/register', (req, res) => {
  const regFile = path.join(__dirname, 'public/register/index.html');
  let html = fs.readFileSync(regFile, 'utf8');
  html = html.replace(/NONCE_PLACEHOLDER/g, res.locals.nonce);
  res.setHeader('Content-Type', 'text/html');
  res.send(html);
});

app.get('/setup-2fa', (req, res) => {
  const setupFile = path.join(__dirname, 'public/setup-2fa/index.html');
  let html = fs.readFileSync(setupFile, 'utf8');
  html = html.replace(/NONCE_PLACEHOLDER/g, res.locals.nonce);
  res.setHeader('Content-Type', 'text/html');
  res.send(html);
});

// ── Auth API routes ─────────────────────────────────────────────────────────
app.use('/api/auth', authRoutes);

// ── File API routes ─────────────────────────────────────────────────────────
app.use('/api/files', fileRoutes);

// ── Users API routes ──────────────────────────────────────────────────────
app.use('/api/users', userRoutes);

// ── Health check (Render) ───────────────────────────────────────────────────
app.get('/api/health', (req, res) => {
  res.json({ status: 'ok' });
});

// ── Who am I (role check for frontend) ─────────────────────────────────────
app.get('/api/me', requireAuth, async (req, res) => {
  const user = await dbGet('SELECT id, name, email, role, status FROM users WHERE id = ?', [req.user.id || req.user.dbId]);
  if (!user) return res.status(404).json({ error: 'Not found' });
  res.json({ id: user.id, name: user.name, email: user.email, role: user.role });
});

// ── Dashboard — inject nonce into HTML ──────────────────────────────────────
app.get('/dashboard', requireAuth, (req, res) => {
  const dashFile = path.join(__dirname, 'public/dashboard.html');
  let html = fs.readFileSync(dashFile, 'utf8');
  html = html.replace(/NONCE_PLACEHOLDER/g, res.locals.nonce);
  res.setHeader('Content-Type', 'text/html');
  res.send(html);
});

// ── Catch all — redirect to login ──────────────────────────────────────────
app.get('/robots.txt', (req, res) => {
  res.type('text/plain');
  res.send('User-agent: *\nDisallow: /');
});

app.use((req, res) => {
  res.redirect('/login');
});

// ── Start ───────────────────────────────────────────────────────────────────
const PORT = process.env.PORT || 3000;

// ── Boot: init DB then start ────────────────────────────────────────────────
(async () => {
  await initDB();
  console.log('✅ Database ready');
  
  // Clear all active sessions on server start
  try {
    await dbRun('UPDATE users SET active_session = NULL', []);
    console.log('✅ Active sessions cleared');
  } catch(e) {}

  // ── Clean uploads sequentially on server start ─────────────────────────────
  const uploadDir = path.join(__dirname, 'uploads');
  try {
    if (fs.existsSync(uploadDir)) {
      const files = fs.readdirSync(uploadDir).filter(f => f.endsWith('.enc'));
      files.forEach(f => {
        try { fs.unlinkSync(path.join(uploadDir, f)); } catch(e) {}
      });
      await dbRun('DELETE FROM files', []);
      if (files.length > 0) {
        console.log(`🧹 Cleaned ${files.length} leftover encrypted file(s) from previous session`);
      }
    }
  } catch(e) {
    console.error('Failed to purge leftover upload storage on boot:', e);
  }

  // Open the network interface ONLY after database queries have cleanly finished writing
  app.listen(PORT, () => {
    console.log(`✅ Server running at http://localhost:${PORT}`);
    console.log(`📊 Dashboard at   http://localhost:${PORT}/dashboard`);
    console.log(`🔐 Login at       http://localhost:${PORT}/login`);
    console.log(`📝 Register at    http://localhost:${PORT}/register`);
    console.log(`🔑 Setup 2FA at   http://localhost:${PORT}/setup-2fa`);
  });
})();