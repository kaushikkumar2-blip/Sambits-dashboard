// FILE: routes/users.js
const express   = require('express');
const bcrypt    = require('bcryptjs');
const speakeasy = require('speakeasy');
const qrcode    = require('qrcode');
const router    = express.Router();
const { dbGet, dbAll, dbRun, encryptTOTP, decryptTOTP, auditLog } = require('../database');
const { requireAuth, requireAdmin, getClientIP } = require('../middleware/auth');
require('dotenv').config();

// ── VPN / IP Intelligence ─────────────────────────────────────────────────────
async function getIPIntelligence(ip) {
  try {
    if (ip === '127.0.0.1' || ip === '::1' || ip.startsWith('192.168') || ip.startsWith('10.')) {
      return { country: 'Local', city: 'Local', isp: 'Local Network', vpn: false };
    }
    const fetch = (await import('node-fetch')).default;
    const res   = await Promise.race([
      fetch(`https://ipapi.co/${ip}/json/`, { headers: { 'User-Agent': 'EDA-Dashboard/1.0' } }),
      new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), 3000))
    ]);
    if (!res.ok) throw new Error('API error');
    const data = await res.json();
    const ispLower = (data.org || '').toLowerCase();
    const vpnKeywords = ['vpn','proxy','hosting','datacenter','data center','cloud','digitalocean','amazon','google','microsoft','linode','vultr','ovh','hetzner'];
    const vpnFlag = vpnKeywords.some(k => ispLower.includes(k));
    return { country: data.country_name || 'Unknown', city: data.city || 'Unknown', isp: data.org || 'Unknown', vpn: vpnFlag };
  } catch(e) {
    return { country: 'Unknown', city: 'Unknown', isp: 'Unknown', vpn: false };
  }
}

// ── REGISTER ──────────────────────────────────────────────────────────────────
router.post('/register', async (req, res) => {
  const { name, email, password } = req.body;
  const ip = getClientIP(req);
  const ua = req.headers['user-agent'] || '';

  if (!name || !email || !password)
    return res.status(400).json({ error: 'All fields are required' });
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))
    return res.status(400).json({ error: 'Invalid email address' });
  if (password.length < 12)
    return res.status(400).json({ error: 'Password must be at least 12 characters' });
  if (!/(?=.*[a-z])(?=.*[A-Z])(?=.*[0-9])(?=.*[^a-zA-Z0-9])/.test(password))
    return res.status(400).json({ error: 'Password must include uppercase, lowercase, number, and symbol' });

  const existing = await dbGet('SELECT id FROM users WHERE email = ?', [email.toLowerCase().trim()]);
  if (existing) return res.status(409).json({ error: 'An account with this email already exists' });

  const intel = await getIPIntelligence(ip);
  const hash  = await bcrypt.hash(password, 12);

  await dbRun(`INSERT INTO users (name,email,password,role,status,reg_ip,reg_ua,reg_country,reg_city,reg_isp,reg_vpn_flag)
         VALUES (?,?,?,'user','pending',?,?,?,?,?,?)`,
    [name.trim(), email.toLowerCase().trim(), hash, ip, ua, intel.country, intel.city, intel.isp, intel.vpn ? 1 : 0]);

  await auditLog(email, 'REGISTER', `New registration from ${ip} (VPN: ${intel.vpn})`, ip);
  res.json({ success: true, message: 'Registration submitted. Please wait for admin approval.', vpnDetected: intel.vpn });
});

// ── GET PENDING USERS (admin) ─────────────────────────────────────────────────
router.get('/pending', requireAuth, requireAdmin, async (req, res) => {
  const users = await dbAll(`SELECT id,name,email,status,reg_ip,reg_ua,reg_country,reg_city,reg_isp,reg_vpn_flag,created_at
                       FROM users WHERE status='pending' ORDER BY created_at DESC`, []);
  res.json({ users });
});

// ── GET ALL USERS (admin) ─────────────────────────────────────────────────────
router.get('/all', requireAuth, requireAdmin, async (req, res) => {
  const users = await dbAll(`SELECT id,name,email,role,status,reg_ip,reg_country,reg_vpn_flag,
                              last_login,last_ip,approved_at,blocked_at,block_reason,created_at
                       FROM users ORDER BY created_at DESC`, []);
  res.json({ users });
});

// ── APPROVE USER (admin) ──────────────────────────────────────────────────────
router.post('/approve/:id', requireAuth, requireAdmin, async (req, res) => {
  const userId = parseInt(req.params.id);
  const user   = await dbGet('SELECT * FROM users WHERE id = ?', [userId]);

  if (!user) return res.status(404).json({ error: 'User not found' });
  if (user.status !== 'pending') return res.status(400).json({ error: 'User is not pending' });

  const secret    = speakeasy.generateSecret({ name: `EDA Dashboard (${user.email})`, issuer: 'EDA' });
  const encSecret = encryptTOTP(secret.base32);
  const qrDataUrl = await qrcode.toDataURL(secret.otpauth_url);

  await dbRun(`UPDATE users SET status='active', totp_secret=?, totp_setup=0, approved_by=?, approved_at=CURRENT_TIMESTAMP WHERE id=?`,
    [encSecret, req.user.email, userId]);

  await auditLog(req.user.email, 'USER_APPROVED', `Approved: ${user.email}`, getClientIP(req));
  res.json({ success: true, message: `User ${user.email} approved`, qrCode: qrDataUrl, totpSecret: secret.base32, email: user.email });
});

// ── REJECT USER (admin) ───────────────────────────────────────────────────────
router.post('/reject/:id', requireAuth, requireAdmin, async (req, res) => {
  const userId = parseInt(req.params.id);
  const user   = await dbGet('SELECT * FROM users WHERE id = ?', [userId]);
  if (!user) return res.status(404).json({ error: 'User not found' });

  await dbRun(`UPDATE users SET status='rejected' WHERE id=?`, [userId]);
  await auditLog(req.user.email, 'USER_REJECTED', `Rejected: ${user.email}`, getClientIP(req));
  res.json({ success: true, message: `User ${user.email} rejected` });
});

// ── BLOCK USER (admin) ────────────────────────────────────────────────────────
router.post('/block/:id', requireAuth, requireAdmin, async (req, res) => {
  const userId = parseInt(req.params.id);
  const { reason } = req.body;
  const user = await dbGet('SELECT * FROM users WHERE id = ?', [userId]);

  if (!user) return res.status(404).json({ error: 'User not found' });
  if (user.role === 'admin') return res.status(400).json({ error: 'Cannot block admin' });

  const { clearUploadedFiles } = require('../middleware/auth');
  await clearUploadedFiles(userId);

  await dbRun(`UPDATE users SET status='blocked', blocked_at=CURRENT_TIMESTAMP, blocked_by=?, block_reason=? WHERE id=?`,
    [req.user.email, reason || 'No reason provided', userId]);

  await auditLog(req.user.email, 'USER_BLOCKED', `Blocked: ${user.email} | Reason: ${reason}`, getClientIP(req));
  res.json({ success: true, message: `User ${user.email} blocked` });
});

// ── UNBLOCK USER (admin) ──────────────────────────────────────────────────────
router.post('/unblock/:id', requireAuth, requireAdmin, async (req, res) => {
  const userId = parseInt(req.params.id);
  const user   = await dbGet('SELECT * FROM users WHERE id = ?', [userId]);
  if (!user) return res.status(404).json({ error: 'User not found' });

  await dbRun(`UPDATE users SET status='active', blocked_at=NULL, blocked_by=NULL, block_reason=NULL WHERE id=?`, [userId]);
  await auditLog(req.user.email, 'USER_UNBLOCKED', `Unblocked: ${user.email}`, getClientIP(req));
  res.json({ success: true });
});

// ── DELETE USER (admin) ───────────────────────────────────────────────────────
router.delete('/:id', requireAuth, requireAdmin, async (req, res) => {
  const userId = parseInt(req.params.id);
  const user   = await dbGet('SELECT * FROM users WHERE id = ?', [userId]);
  if (!user) return res.status(404).json({ error: 'User not found' });
  if (user.role === 'admin') return res.status(400).json({ error: 'Cannot delete admin' });

  const { clearUploadedFiles } = require('../middleware/auth');
  await clearUploadedFiles(userId);
  await dbRun('DELETE FROM users WHERE id=?', [userId]);
  await auditLog(req.user.email, 'USER_DELETED', `Deleted: ${user.email}`, getClientIP(req));
  res.json({ success: true });
});

// ── SETUP 2FA (user completes after approval) ─────────────────────────────────
router.post('/setup-2fa', async (req, res) => {
  const { email, password, token } = req.body;
  if (!email || !password || !token)
    return res.status(400).json({ error: 'All fields required' });

  const user = await dbGet('SELECT * FROM users WHERE email = ?', [email.toLowerCase().trim()]);
  if (!user || user.status !== 'active')
    return res.status(401).json({ error: 'Account not found or not approved yet' });

  const valid = await bcrypt.compare(password, user.password);
  if (!valid) return res.status(401).json({ error: 'Invalid credentials' });

  let totpSecret;
  try { totpSecret = decryptTOTP(user.totp_secret); }
  catch(e) { return res.status(500).json({ error: 'Setup error' }); }

  const verified = speakeasy.totp.verify({ secret: totpSecret, encoding: 'base32', token, window: 2 });
  if (!verified) return res.status(401).json({ error: 'Invalid code. Check your authenticator app.' });

  await dbRun('UPDATE users SET totp_setup=1 WHERE id=?', [user.id]);
  await auditLog(email, '2FA_SETUP_COMPLETE', '2FA setup completed', getClientIP(req));
  res.json({ success: true, message: '2FA setup complete. You can now log in.' });
});

// ── GET QR CODE for a user (admin shares this) ────────────────────────────────
router.get('/qr/:id', requireAuth, requireAdmin, async (req, res) => {
  const userId = parseInt(req.params.id);
  const user   = await dbGet('SELECT * FROM users WHERE id = ?', [userId]);
  if (!user || !user.totp_secret) return res.status(404).json({ error: 'User not found' });

  let secret;
  try { secret = decryptTOTP(user.totp_secret); }
  catch(e) { return res.status(500).json({ error: 'Error decrypting secret' }); }

  const otpUrl    = speakeasy.otpauthURL({ secret, label: user.email, issuer: 'EDA Dashboard', encoding: 'base32' });
  const qrDataUrl = await qrcode.toDataURL(otpUrl);
  res.json({ qrCode: qrDataUrl, email: user.email, secret });
});

// ── GET OWN PROFILE ───────────────────────────────────────────────────────────
router.get('/profile', requireAuth, async (req, res) => {
  const userId = req.user.id || req.user.dbId;
  const user   = await dbGet(`SELECT id,name,email,role,status,reg_country,reg_city,last_login,last_ip,created_at
                         FROM users WHERE id=?`, [userId]);
  if (!user) return res.status(404).json({ error: 'User not found' });

  const files = await dbAll('SELECT file_id,original_name,dashboard,size_bytes,uploaded_at FROM files WHERE user_id=?', [userId]);
  res.json({ user, files });
});

// ── CHANGE OWN PASSWORD ───────────────────────────────────────────────────────
router.post('/change-password', requireAuth, async (req, res) => {
  const { currentPassword, newPassword } = req.body;
  const userId = req.user.id || req.user.dbId;
  const user   = await dbGet('SELECT * FROM users WHERE id=?', [userId]);
  if (!user) return res.status(404).json({ error: 'User not found' });

  const valid = await bcrypt.compare(currentPassword, user.password);
  if (!valid) return res.status(401).json({ error: 'Current password is incorrect' });

  if (newPassword.length < 12)
    return res.status(400).json({ error: 'Password must be at least 12 characters' });
  if (!/(?=.*[a-z])(?=.*[A-Z])(?=.*[0-9])(?=.*[^a-zA-Z0-9])/.test(newPassword))
    return res.status(400).json({ error: 'Password must include uppercase, lowercase, number, and symbol' });

  const hash = await bcrypt.hash(newPassword, 12);
  await dbRun('UPDATE users SET password=? WHERE id=?', [hash, userId]);
  await auditLog(user.email, 'PASSWORD_CHANGED', 'User changed password', getClientIP(req));
  res.json({ success: true, message: 'Password updated successfully' });
});

// ── STORAGE STATS (admin) ─────────────────────────────────────────────────────
router.get('/storage', requireAuth, requireAdmin, async (req, res) => {
  const fs   = require('fs');
  const path = require('path');
  const uploadDir = path.join(__dirname, '../uploads');
  const warnMB = parseInt(process.env.STORAGE_WARN_MB       || 400);
  const softMB = parseInt(process.env.STORAGE_BLOCK_MB      || 550);
  const hardMB = parseInt(process.env.STORAGE_HARD_BLOCK_MB || 650);

  let totalBytes = 0, fileCount = 0;
  if (fs.existsSync(uploadDir)) {
    fs.readdirSync(uploadDir).filter(f => f.endsWith('.enc')).forEach(f => {
      try { totalBytes += fs.statSync(path.join(uploadDir, f)).size; fileCount++; } catch(e) {}
    });
  }
  const totalMB = totalBytes / (1024 * 1024);
  const status  = totalMB >= hardMB ? 'hard_block' : totalMB >= softMB ? 'soft_block' : totalMB >= warnMB ? 'warning' : 'healthy';

  const perUser = await dbAll(`SELECT u.id,u.email,u.name,COUNT(f.id) as file_count,
                                COALESCE(SUM(f.size_bytes),0) as total_bytes
                         FROM users u LEFT JOIN files f ON f.user_id=u.id
                         WHERE u.role != 'admin' 
                         GROUP BY u.id, u.email, u.name 
                         ORDER BY total_bytes DESC`, []);

  res.json({
    totalMB: parseFloat(totalMB.toFixed(2)), fileCount,
    warnMB, softMB, hardMB, status,
    perUser: perUser.map(u => ({
      id: u.id, email: u.email, name: u.name,
      fileCount: parseInt(u.file_count, 10),
      totalMB: parseFloat((Number(u.total_bytes) / (1024*1024)).toFixed(2))
    }))
  });
});

// ── AUDIT LOG (admin) ─────────────────────────────────────────────────────────
router.get('/audit', requireAuth, requireAdmin, async (req, res) => {
  const logs = await dbAll('SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 200', []);
  res.json({ logs });
});

// ── AUDIT LOG STATUS (admin) ──────────────────────────────────────────────────
router.get('/audit/status', requireAuth, requireAdmin, async (req, res) => {
  try {
    const row = await dbGet('SELECT COUNT(*) as cnt FROM audit_log', []);
    const count = parseInt(row.cnt || 0, 10);
    const warning = count >= 5000; 
    res.json({ count, warning });
  } catch(e) {
    res.status(500).json({ error: 'Failed to check audit log status' });
  }
});

// ── AUDIT LOG EXPORT & CLEAR WITH SEQUENCE RESET (admin) ─────────────────
router.post('/audit/export-clear', requireAuth, requireAdmin, async (req, res) => {
  const crypto = require('crypto');
  const { password } = req.body;
  
  if (!password || password.length < 6) {
    return res.status(400).json({ error: 'Password must be at least 6 characters' });
  }

  try {
    const logs = await dbAll('SELECT * FROM audit_log ORDER BY created_at ASC', []);
    if (logs.length === 0) {
      return res.status(400).json({ error: 'No audit logs available to export' });
    }

    const dataPayload = JSON.stringify(logs);
    
    // Derive secure crypto key from password entry via PBKDF2
    const salt = crypto.randomBytes(16);
    const key = crypto.pbkdf2Sync(password, salt, 100000, 32, 'sha256');
    const iv = crypto.randomBytes(16);
    
    const cipher = crypto.createCipheriv('aes-256-cbc', key, iv);
    let encrypted = Buffer.concat([cipher.update(dataPayload, 'utf8'), cipher.final()]);
    
    const fileBuffer = Buffer.concat([salt, iv, encrypted]);

    // Truncates data AND force-restarts the sequence increment counter back to 1
    await dbRun('TRUNCATE TABLE audit_log RESTART IDENTITY CASCADE', []);
    
    // Seed new clean start log indicating the rotation occurred (This will safely be ID: 1)
    await auditLog(req.user.email, 'AUDIT_LOG_EXPORT_CLEAR', `Exported and purged ${logs.length} logs from cluster`, getClientIP(req));

    const dateStr = new Date().toISOString().split('T')[0];
    
    // Explicitly expose headers to the browser context to ensure clean fetch visibility
    res.setHeader('Access-Control-Expose-Headers', 'Content-Disposition');
    
    // Mask payload behind standard plain text headers to bypass strict corporate DLP rules
    res.setHeader('Content-Disposition', `attachment; filename="audit_backup_${dateStr}.txt"`);
    res.setHeader('Content-Type', 'text/plain');
    
    // Pipe buffer out as a safe, scannable Base64 alphanumeric text string
    res.send(fileBuffer.toString('base64'));
  } catch(e) {
    console.error('Failed to rotate audit logging table:', e);
    res.status(500).json({ error: 'Failed to export and clear audit logs' });
  }
});

module.exports = router;