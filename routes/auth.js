// FILE: routes/auth.js
const express   = require('express');
const bcrypt    = require('bcryptjs');
const jwt       = require('jsonwebtoken');
const speakeasy = require('speakeasy');
const router    = express.Router();
const { dbGet, dbRun, decryptTOTP, auditLog } = require('../database');
const { getClientIP, clearUploadedFiles } = require('../middleware/auth');
require('dotenv').config();

const loginAttempts = {};
const blockedIPs    = {};
const MAX_ATTEMPTS  = 5;
const LOCKOUT_MS    = 15 * 60 * 1000;
const BLOCK_MS      = 24 * 60 * 60 * 1000;

router.post('/login', async (req, res) => {
  const { email, password } = req.body;
  const ip = getClientIP(req);

  if (blockedIPs[ip]) {
    if (Date.now() - blockedIPs[ip].blockedAt < BLOCK_MS) {
      await auditLog(email, 'LOGIN_BLOCKED', 'IP hard blocked', ip);
      return res.status(429).json({ error: 'Access denied. Try again tomorrow.' });
    }
    delete blockedIPs[ip]; delete loginAttempts[ip];
  }

  if (loginAttempts[ip] && loginAttempts[ip].count >= MAX_ATTEMPTS) {
    if (Date.now() - loginAttempts[ip].firstAttempt < LOCKOUT_MS) {
      loginAttempts[ip].lockouts = (loginAttempts[ip].lockouts || 0) + 1;
      if (loginAttempts[ip].lockouts >= 3) {
        blockedIPs[ip] = { blockedAt: Date.now() };
        return res.status(429).json({ error: 'Too many failed attempts. Blocked for 24 hours.' });
      }
      return res.status(429).json({ error: 'Too many attempts. Try again in 15 minutes.' });
    }
    delete loginAttempts[ip];
  }

  if (!email || !password) return res.status(400).json({ error: 'Invalid credentials' });

  await new Promise(r => setTimeout(r, 300));

  const user = await dbGet('SELECT * FROM users WHERE email = ?', [email.toLowerCase().trim()]);

  if (!user) {
    trackFail(ip);
    await auditLog(email, 'LOGIN_FAIL', 'User not found', ip);
    return res.status(401).json({ error: 'Invalid credentials' });
  }
  if (user.status === 'pending')  return res.status(403).json({ error: 'Your account is pending admin approval.' });
  if (user.status === 'blocked')  return res.status(403).json({ error: 'Your account has been suspended. Contact admin.' });
  if (user.status === 'rejected') return res.status(403).json({ error: 'Your registration was not approved.' });
  if (user.status !== 'active')   return res.status(403).json({ error: 'Account not active.' });
  if (!user.totp_setup)           return res.status(403).json({ error: 'Please complete 2FA setup first. Visit /setup-2fa' });

  const valid = await bcrypt.compare(password, user.password);
  if (!valid) {
    trackFail(ip);
    await auditLog(email, 'LOGIN_FAIL', 'Wrong password', ip);
    return res.status(401).json({ error: 'Invalid credentials' });
  }

  delete loginAttempts[ip];
  req.session.pendingUser = { id: user.id, email: user.email, role: user.role };
  await auditLog(email, 'LOGIN_STEP1', 'Password verified, awaiting 2FA', ip);
  res.json({ success: true, step: '2fa' });
});

router.post('/verify-2fa', async (req, res) => {
  const { token } = req.body;
  const ip = getClientIP(req);

  if (!req.session.pendingUser) return res.status(401).json({ error: 'No pending authentication' });

  const { id, email, role } = req.session.pendingUser;
  const user = await dbGet('SELECT * FROM users WHERE id = ?', [id]);
  if (!user || !user.totp_secret) return res.status(401).json({ error: 'Invalid session' });

  let totpSecret;
  try { totpSecret = decryptTOTP(user.totp_secret); }
  catch(e) { return res.status(500).json({ error: 'Authentication error' }); }

  const verified = speakeasy.totp.verify({ secret: totpSecret, encoding: 'base32', token, window: 1 });
  if (!verified) {
    await auditLog(email, 'LOGIN_2FA_FAIL', 'Invalid TOTP code', ip);
    return res.status(401).json({ error: 'Invalid 2FA code' });
  }

  // Single session — generate ID first
  const newSessionId = require('crypto').randomBytes(32).toString('hex');

  const jwtToken = jwt.sign(
    { id, email, role, sid: newSessionId },
    process.env.JWT_SECRET,
    { expiresIn: '4h', algorithm: 'HS256' }
  );

  await dbRun('UPDATE users SET last_login = CURRENT_TIMESTAMP, last_ip = ?, active_session = ? WHERE id = ?', [ip, newSessionId, id]);
  delete req.session.pendingUser;
  req.session.user = { id, email, role };

  res.cookie('auth_token', jwtToken, {
    httpOnly: true,
    secure:   process.env.NODE_ENV === 'production',
    sameSite: 'strict',
    maxAge:   4 * 60 * 60 * 1000
  });

  await auditLog(email, 'LOGIN_SUCCESS', 'Full login complete', ip);
  res.json({ success: true, role });
});

router.post('/logout', async (req, res) => {
  const userId = req.session?.user?.id;
  const email  = req.session?.user?.email;
  const ip     = getClientIP(req);
  if (userId) {
    await clearUploadedFiles(userId);
    await dbRun('UPDATE users SET active_session = NULL WHERE id = ?', [userId]);
  }
  req.session.destroy();
  res.clearCookie('auth_token');
  await auditLog(email, 'LOGOUT', 'User logged out', ip);
  res.json({ success: true });
});

function trackFail(ip) {
  if (!loginAttempts[ip]) loginAttempts[ip] = { count: 0, firstAttempt: Date.now() };
  loginAttempts[ip].count++;
}

module.exports = router;