// FILE: middleware/auth.js
const jwt  = require('jsonwebtoken');
const path = require('path');
const fs   = require('fs');
require('dotenv').config();

// ── IP Allowlist ──────────────────────────────────────────────────────────────
function checkIPAllowlist(req, res, next) {
  const allowlist = process.env.IP_ALLOWLIST;
  if (!allowlist || allowlist.trim() === '') return next();
  const allowed  = allowlist.split(',').map(ip => ip.trim()).filter(Boolean);
  const clientIP = getClientIP(req);
  if (!allowed.includes(clientIP)) {
    console.warn(`🚫 Blocked IP: ${clientIP}`);
    return res.status(403).send(`<!DOCTYPE html><html><head><title>Access Denied</title></head><body style="font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;background:#1f4e78;"><div style="background:white;padding:40px;border-radius:12px;text-align:center;max-width:400px;"><h2 style="color:#dc3545;">🚫 Access Denied</h2><p style="color:#666;">Your IP address is not authorised to access this application.</p><p style="color:#999;font-size:12px;">Contact your administrator for access.</p></div></body></html>`);
  }
  next();
}

// ── Require authentication ────────────────────────────────────────────────────
async function requireAuth(req, res, next) {
  const token = req.cookies.auth_token;

  if (!token) {
    if (req.originalUrl.startsWith('/api/')) return res.status(401).json({ error: 'Unauthorised' });
    return res.redirect('/login');
  }

  try {
    const decoded = jwt.verify(token, process.env.JWT_SECRET, { algorithms: ['HS256'] });

    // Check user is still active in DB
    const { dbGet } = require('../database');
    const user = await dbGet('SELECT id, email, role, status, active_session FROM users WHERE id = ?', [decoded.id]);

    if (!user) {
      res.clearCookie('auth_token');
      if (req.originalUrl.startsWith('/api/')) return res.status(401).json({ error: 'Account not found' });
      return res.redirect('/login');
    }

    // Single session check — kick if another device logged in
    if (decoded.sid && user.active_session !== decoded.sid) {
      res.clearCookie('auth_token');
      if (req.originalUrl.startsWith('/api/')) return res.status(401).json({ error: 'Session invalidated. Another device logged in.' });
      return res.redirect('/login?msg=' + encodeURIComponent('You were logged out because another device signed in.'));
    }

    if (user.status === 'blocked') {
      await clearUploadedFiles(user.id);
      res.clearCookie('auth_token');
      if (req.originalUrl.startsWith('/api/')) return res.status(403).json({ error: 'Account suspended' });
      return res.redirect('/login?msg=' + encodeURIComponent('Your account has been suspended. Contact admin.'));
    }

    if (user.status !== 'active') {
      res.clearCookie('auth_token');
      if (req.originalUrl.startsWith('/api/')) return res.status(403).json({ error: 'Account not active' });
      return res.redirect('/login');
    }

    req.user = { ...decoded, dbId: user.id, role: user.role };
    next();
  } catch (err) {
    await clearUploadedFiles();
    res.clearCookie('auth_token');
    if (req.originalUrl.startsWith('/api/')) return res.status(401).json({ error: 'Session expired' });
    return res.redirect('/login');
  }
}

// ── Require admin ─────────────────────────────────────────────────────────────
function requireAdmin(req, res, next) {
  if (!req.user || req.user.role !== 'admin') {
    return res.status(403).json({ error: 'Admin access required' });
  }
  next();
}

// ── Get real client IP ────────────────────────────────────────────────────────
function getClientIP(req) {
  return (
    req.headers['x-forwarded-for']?.split(',')[0]?.trim() ||
    req.headers['x-real-ip'] ||
    req.connection?.remoteAddress ||
    req.ip || 'unknown'
  );
}

// ── Clear uploaded files for a user (or all) ─────────────────────────────────
async function clearUploadedFiles(userId) {
  try {
    const { dbAll, dbRun, auditLog } = require('../database');
    const uploadDir = path.join(__dirname, '../uploads');

    if (userId) {
      const files = await dbAll('SELECT file_id FROM files WHERE user_id = ?', [userId]);
      files.forEach(f => {
        const fp = path.join(uploadDir, f.file_id);
        if (fs.existsSync(fp)) { try { fs.unlinkSync(fp); } catch(e) {} }
      });
      await dbRun('DELETE FROM files WHERE user_id = ?', [userId]);
      await auditLog(null, 'FILE_CLEANUP', `Cleared files for user ${userId}`, null);
    } else {
      if (fs.existsSync(uploadDir)) {
        fs.readdirSync(uploadDir).filter(f => f.endsWith('.enc'))
          .forEach(f => { try { fs.unlinkSync(path.join(uploadDir, f)); } catch(e) {} });
      }
      try { await dbRun('DELETE FROM files', []); } catch(e) {}
    }
  } catch(e) { console.error('File cleanup error:', e.message); }
}

module.exports = { requireAuth, requireAdmin, checkIPAllowlist, getClientIP, clearUploadedFiles };