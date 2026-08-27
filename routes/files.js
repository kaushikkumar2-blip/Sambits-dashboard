// FILE: routes/files.js
const express  = require('express');
const multer   = require('multer');
const crypto   = require('crypto');
const fs       = require('fs');
const path     = require('path');
const zlib     = require('zlib');
const { requireAuth, requireAdmin } = require('../middleware/auth');
const { dbGet, dbAll, dbRun, auditLog } = require('../database');
const router   = express.Router();
require('dotenv').config();

const UPLOAD_DIR     = path.join(__dirname, '../uploads');
const ALGORITHM      = 'aes-256-gcm';
const MAX_FILE_MB    = parseInt(process.env.MAX_FILE_SIZE_MB   || 100);
const MAX_FILES_USER = parseInt(process.env.MAX_FILES_PER_USER || 4);

const upload = multer({
  storage: multer.memoryStorage(),
  limits:  { fileSize: MAX_FILE_MB * 1024 * 1024 },
  fileFilter: (req, file, cb) => {
    const ext = path.extname(file.originalname).toLowerCase();
    if (['.xls', '.xlsx', '.csv'].includes(ext)) cb(null, true);
    else cb(new Error('Only .xls, .xlsx, and .csv files are allowed'));
  }
});

// ── Per-user encryption key derived from user ID + master key ─────────────────
function getUserKey(userId) {
  const master = Buffer.from(process.env.FILE_ENCRYPTION_KEY, 'utf8').slice(0, 32);
  return crypto.createHmac('sha256', master).update(String(userId)).digest();
}

function encryptBuffer(buffer, userId) {
  const key     = getUserKey(userId);
  const iv      = crypto.randomBytes(16);
  const cipher  = crypto.createCipheriv(ALGORITHM, key, iv);
  const enc     = Buffer.concat([cipher.update(buffer), cipher.final()]);
  const authTag = cipher.getAuthTag();
  return Buffer.concat([iv, authTag, enc]);
}

function decryptBuffer(buffer, userId) {
  const key     = getUserKey(userId);
  const iv      = buffer.slice(0, 16);
  const authTag = buffer.slice(16, 32);
  const enc     = buffer.slice(32);
  const dec     = crypto.createDecipheriv(ALGORITHM, key, iv);
  dec.setAuthTag(authTag);
  return Buffer.concat([dec.update(enc), dec.final()]);
}

function compressBuffer(buffer) {
  return new Promise((resolve, reject) => {
    zlib.gzip(buffer, { level: 6 }, (err, result) => {
      if (err) reject(err); else resolve(result);
    });
  });
}

function decompressBuffer(buffer) {
  return new Promise((resolve, reject) => {
    zlib.gunzip(buffer, (err, result) => {
      if (err) reject(err); else resolve(result);
    });
  });
}

// ── Storage check ─────────────────────────────────────────────────────────────
function getStorageStatus() {
  const hardMB = parseInt(process.env.STORAGE_HARD_BLOCK_MB || 650);
  const softMB = parseInt(process.env.STORAGE_BLOCK_MB      || 550);
  let totalBytes = 0;
  if (fs.existsSync(UPLOAD_DIR)) {
    fs.readdirSync(UPLOAD_DIR).filter(f => f.endsWith('.enc')).forEach(f => {
      try { totalBytes += fs.statSync(path.join(UPLOAD_DIR, f)).size; } catch(e) {}
    });
  }
  const totalMB = totalBytes / (1024 * 1024);
  return { totalMB, blocked: totalMB >= hardMB, softBlocked: totalMB >= softMB };
}

// ── Multer error handler (file too large, wrong type, etc.) ──────────────────
function handleUploadError(err, req, res, next) {
  if (!err) return next();
  if (err.code === 'LIMIT_FILE_SIZE') {
    return res.status(413).json({ error: `File exceeds the ${MAX_FILE_MB}MB upload limit.` });
  }
  return res.status(400).json({ error: err.message || 'Upload failed' });
}

// ── UPLOAD (all authenticated users) ─────────────────────────────────────────
router.post('/upload', requireAuth, upload.single('file'), handleUploadError, async (req, res) => {
  if (!req.file) return res.status(400).json({ error: 'No file provided' });

  const userId    = req.user.id || req.user.dbId;
  const dashboard = req.body.dashboard || 'unknown';

  // Storage check
  const storage = getStorageStatus();
  if (storage.blocked) {
    return res.status(507).json({ error: 'Storage full. Please wait for space to be freed or clear your files.' });
  }

  // Per-user file count check
  const userFileCount = await dbGet('SELECT COUNT(*) as cnt FROM files WHERE user_id = ?', [userId]);
  if (userFileCount && Number(userFileCount.cnt) >= MAX_FILES_USER) {
    return res.status(400).json({ error: `You have ${MAX_FILES_USER} files stored. Please clear existing files first.` });
  }

  try {
    if (!fs.existsSync(UPLOAD_DIR)) fs.mkdirSync(UPLOAD_DIR, { recursive: true });

    // Compress → encrypt
    const compressed   = await compressBuffer(req.file.buffer);
    const encrypted    = encryptBuffer(compressed, userId);
    const hash         = crypto.createHash('sha256').update(req.file.buffer).digest('hex');
    const safeFilename = `${Date.now()}_${crypto.randomBytes(8).toString('hex')}.enc`;
    const filePath     = path.join(UPLOAD_DIR, safeFilename);

    fs.writeFileSync(filePath, encrypted);

    await dbRun(
      `INSERT INTO files (file_id, user_id, original_name, dashboard, size_bytes, compressed, hash, session_id)
       VALUES (?, ?, ?, ?, ?, 1, ?, ?)`,
      [safeFilename, userId, req.file.originalname, dashboard, req.file.size, hash, req.sessionID || '']
    );

    const origMB  = (req.file.size / (1024*1024)).toFixed(2);
    const storMB  = (encrypted.length / (1024*1024)).toFixed(2);
    const savings = (((req.file.size - encrypted.length) / req.file.size) * 100).toFixed(0);

    await auditLog(req.user.email, 'FILE_UPLOAD',
      `${req.file.originalname} | ${origMB}MB → ${storMB}MB (${savings}% saved) | dashboard:${dashboard}`,
      req.ip);

    res.json({
      success:        true,
      fileId:         safeFilename,
      originalName:   req.file.originalname,
      originalMB:     parseFloat(origMB),
      storedMB:       parseFloat(storMB),
      savings:        parseInt(savings),
      storageWarning: storage.softBlocked
    });
  } catch(err) {
    console.error('Upload error:', err);
    res.status(500).json({ error: 'Upload failed: ' + err.message });
  }
});

// ── RETRIEVE (decrypt + decompress → base64 for browser) ─────────────────────
router.get('/file/:fileId', requireAuth, async (req, res) => {
  const userId = req.user.id || req.user.dbId;
  const fileId = path.basename(req.params.fileId);

  // Admin can access any file; users can only access their own
  const fileMeta = req.user.role === 'admin'
    ? await dbGet('SELECT * FROM files WHERE file_id = ?', [fileId])
    : await dbGet('SELECT * FROM files WHERE file_id = ? AND user_id = ?', [fileId, userId]);

  if (!fileMeta) return res.status(404).json({ error: 'File not found or access denied' });

  const filePath = path.join(UPLOAD_DIR, fileId);
  if (!fs.existsSync(filePath)) return res.status(404).json({ error: 'File not found on disk' });

  try {
    const encrypted    = fs.readFileSync(filePath);
    const decrypted    = decryptBuffer(encrypted, fileMeta.user_id);
    const decompressed = await decompressBuffer(decrypted);

    // Integrity check
    const hash = crypto.createHash('sha256').update(decompressed).digest('hex');
    if (hash !== fileMeta.hash) {
      await auditLog(req.user.email, 'FILE_INTEGRITY_FAIL', `Hash mismatch for ${fileId}`, req.ip);
      return res.status(500).json({ error: 'File integrity check failed' });
    }

    await auditLog(req.user.email, 'FILE_READ', `Read: ${fileMeta.original_name}`, req.ip);

    res.json({
      success:      true,
      data:         decompressed.toString('base64'),
      fileId,
      originalName: fileMeta.original_name
    });
  } catch(err) {
    console.error('Decrypt error:', err);
    res.status(500).json({ error: 'Failed to decrypt file' });
  }
});

// ── LIST files ────────────────────────────────────────────────────────────────
router.get('/list', requireAuth, async (req, res) => {
  const userId = req.user.id || req.user.dbId;
  const files  = req.user.role === 'admin'
    ? await dbAll('SELECT f.*, u.email FROM files f JOIN users u ON u.id = f.user_id ORDER BY f.uploaded_at DESC', [])
    : await dbAll('SELECT * FROM files WHERE user_id = ? ORDER BY uploaded_at DESC', [userId]);
  res.json({ files });
});

// ── DELETE one file ───────────────────────────────────────────────────────────
router.delete('/file/:fileId', requireAuth, async (req, res) => {
  const userId = req.user.id || req.user.dbId;
  const fileId = path.basename(req.params.fileId);

  const fileMeta = req.user.role === 'admin'
    ? await dbGet('SELECT * FROM files WHERE file_id = ?', [fileId])
    : await dbGet('SELECT * FROM files WHERE file_id = ? AND user_id = ?', [fileId, userId]);

  if (!fileMeta) return res.status(404).json({ error: 'File not found or access denied' });

  const filePath = path.join(UPLOAD_DIR, fileId);
  if (fs.existsSync(filePath)) fs.unlinkSync(filePath);
  await dbRun('DELETE FROM files WHERE file_id = ?', [fileId]);

  await auditLog(req.user.email, 'FILE_DELETE', `Deleted: ${fileMeta.original_name}`, req.ip);
  res.json({ success: true });
});

// ── CLEAR all files for current user ─────────────────────────────────────────
router.delete('/clear', requireAuth, async (req, res) => {
  const userId = req.user.id || req.user.dbId;
  const { clearUploadedFiles } = require('../middleware/auth');
  await clearUploadedFiles(userId);
  await auditLog(req.user.email, 'FILE_CLEAR_ALL', 'User cleared all their files', req.ip);
  res.json({ success: true });
});

// ── Admin: clear all files for a specific user ────────────────────────────────
router.delete('/clear/:userId', requireAuth, requireAdmin, async (req, res) => {
  const { clearUploadedFiles } = require('../middleware/auth');
  await clearUploadedFiles(parseInt(req.params.userId));
  await auditLog(req.user.email, 'ADMIN_FILE_CLEAR', `Admin cleared files for user ${req.params.userId}`, req.ip);
  res.json({ success: true });
});

// ── Storage stats ─────────────────────────────────────────────────────────────
router.get('/storage', requireAuth, requireAdmin, async (req, res) => {
  const warnMB = parseInt(process.env.STORAGE_WARN_MB       || 400);
  const softMB = parseInt(process.env.STORAGE_BLOCK_MB      || 550);
  const hardMB = parseInt(process.env.STORAGE_HARD_BLOCK_MB || 650);

  let totalBytes = 0, fileCount = 0;
  if (fs.existsSync(UPLOAD_DIR)) {
    fs.readdirSync(UPLOAD_DIR).filter(f => f.endsWith('.enc')).forEach(f => {
      try { totalBytes += fs.statSync(path.join(UPLOAD_DIR, f)).size; fileCount++; } catch(e) {}
    });
  }
  const totalMB = totalBytes / (1024 * 1024);
  const status  = totalMB >= hardMB ? 'hard_block' : totalMB >= softMB ? 'soft_block' : totalMB >= warnMB ? 'warning' : 'healthy';

  const perUser = await dbAll(`
    SELECT u.id, u.email, u.name, COUNT(f.id) as file_count, COALESCE(SUM(f.size_bytes),0) as total_bytes
    FROM users u LEFT JOIN files f ON f.user_id = u.id
    WHERE u.role != 'admin' 
    GROUP BY u.id, u.email, u.name 
    ORDER BY total_bytes DESC
  `, []);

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

// ── Postgres Master Metrics State Persistence ───────────────────────────────
router.post('/metrics/:dashboard', requireAuth, requireAdmin, async (req, res) => {
  const { dashboard } = req.params;
  try {
    const payload = JSON.stringify(req.body);
    await dbRun(
      `INSERT INTO metrics_cache (dashboard_type, metrics_json, updated_at)
       VALUES (?, ?, CURRENT_TIMESTAMP)
       ON CONFLICT (dashboard_type) 
       DO UPDATE SET metrics_json = EXCLUDED.metrics_json, updated_at = CURRENT_TIMESTAMP`,
      [dashboard, payload]
    );
    res.json({ success: true, message: `Master ${dashboard} metrics saved to Postgres` });
  } catch(err) {
    console.error(`Postgres save metrics error (${dashboard}):`, err);
    res.status(500).json({ error: 'Failed to preserve metrics in database' });
  }
});

router.get('/metrics/:dashboard', requireAuth, async (req, res) => {
  const { dashboard } = req.params;
  try {
    const record = await dbGet('SELECT metrics_json FROM metrics_cache WHERE dashboard_type = ?', [dashboard]);
    if (!record) return res.json({ exists: false });
    
    const parsedData = JSON.parse(record.metrics_json);
    res.json({ exists: true, ...parsedData });
  } catch(err) {
    console.error(`Postgres fetch metrics error (${dashboard}):`, err);
    res.status(500).json({ error: 'Failed to pull metrics from database' });
  }
});

router.delete('/metrics/:dashboard', requireAuth, requireAdmin, async (req, res) => {
  const { dashboard } = req.params;
  try {
    await dbRun('DELETE FROM metrics_cache WHERE dashboard_type = ?', [dashboard]);
    res.json({ success: true, message: `Master ${dashboard} metrics dropped from database` });
  } catch(err) {
    console.error(`Postgres clear metrics error (${dashboard}):`, err);
    res.status(500).json({ error: 'Failed to flush metrics record' });
  }
});

module.exports = router;