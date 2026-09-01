// FILE: routes/files.js
const express    = require('express');
const multer     = require('multer');
const crypto     = require('crypto');
const fs         = require('fs');
const path       = require('path');
const zlib       = require('zlib');
const readline   = require('readline');
const parquet    = require('parquetjs');
const { requireAuth, requireAdmin } = require('../middleware/auth');
const { dbGet, dbAll, dbRun, auditLog } = require('../database');
const router   = express.Router();
require('dotenv').config();

const UPLOAD_DIR     = path.join(__dirname, '../uploads');
const TMP_DIR        = path.join(__dirname, '../uploads/tmp');
const ALGORITHM      = 'aes-256-gcm';
const MAX_FILE_MB    = parseInt(process.env.MAX_FILE_SIZE_MB   || 300);
const MAX_FILES_USER = parseInt(process.env.MAX_FILES_PER_USER || 4);

if (!fs.existsSync(TMP_DIR)) fs.mkdirSync(TMP_DIR, { recursive: true });

// Disk storage streams the upload straight to a temp file instead of
// buffering the whole thing in process memory (was OOM-ing on ~200MB CSVs).
const upload = multer({
  storage: multer.diskStorage({
    destination: (req, file, cb) => cb(null, TMP_DIR),
    filename:    (req, file, cb) => cb(null, `${Date.now()}_${crypto.randomBytes(8).toString('hex')}_upload${path.extname(file.originalname).toLowerCase()}`)
  }),
  limits:  { fileSize: MAX_FILE_MB * 1024 * 1024 },
  fileFilter: (req, file, cb) => {
    const ext = path.extname(file.originalname).toLowerCase();
    // .gz is accepted here for client-side pre-gzipped uploads (Render's proxy
    // caps request bodies at 100MB; large CSVs are gzipped in-browser first).
    // The real extension is validated below once the upload is decompressed.
    if (['.xls', '.xlsx', '.csv', '.gz'].includes(ext)) cb(null, true);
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

// ── CSV → Parquet conversion ─────────────────────────────────────────────────
// Naively infers a schema (everything as UTF8) since source CSVs are ad hoc
// MIS/report exports with no fixed schema. Parses a simple CSV (no embedded
// newlines in quoted fields) line by line to avoid loading the file into memory.
function parseCsvLine(line) {
  const out = [];
  let cur = '', inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (inQuotes) {
      if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (c === '"') inQuotes = false;
      else cur += c;
    } else {
      if (c === '"') inQuotes = true;
      else if (c === ',') { out.push(cur); cur = ''; }
      else cur += c;
    }
  }
  out.push(cur);
  return out;
}

async function convertCsvToParquet(csvPath, parquetPath) {
  const rl = readline.createInterface({ input: fs.createReadStream(csvPath, 'utf8'), crlfDelay: Infinity });

  let headers = null;
  let writer  = null;
  for await (const line of rl) {
    if (line === '') continue;
    const cells = parseCsvLine(line);
    if (!headers) {
      headers = cells.map(h => h.trim() || `col_${Math.random().toString(36).slice(2, 7)}`);
      const schemaFields = {};
      // SNAPPY, not GZIP: parquetjs defaults to UNCOMPRESSED (which made the
      // "compressed" file bigger than the source CSV on real data), and
      // hyparquet (the browser-side reader) has no GZIP codec support at all.
      headers.forEach(h => { schemaFields[h] = { type: 'UTF8', optional: true, compression: 'SNAPPY' }; });
      writer = await parquet.ParquetWriter.openFile(new parquet.ParquetSchema(schemaFields), parquetPath);
      continue;
    }
    const row = {};
    headers.forEach((h, idx) => { row[h] = cells[idx] !== undefined ? cells[idx] : ''; });
    await writer.appendRow(row);
  }
  if (writer) await writer.close();
  else {
    // Empty file — write an empty parquet with a single placeholder column.
    const w = await parquet.ParquetWriter.openFile(new parquet.ParquetSchema({ empty: { type: 'UTF8', optional: true } }), parquetPath);
    await w.close();
  }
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

  // Client gzips large files before upload to stay under Render's 100MB proxy
  // body-size cap. realOriginalName carries the pre-gzip filename/extension.
  const wasGzipped     = req.body.wasGzipped === 'true';
  const originalName   = wasGzipped ? (req.body.realOriginalName || req.file.originalname) : req.file.originalname;
  if (wasGzipped && !['.xls', '.xlsx', '.csv'].includes(path.extname(originalName).toLowerCase())) {
    fs.unlink(req.file.path, () => {});
    return res.status(400).json({ error: 'Only .xls, .xlsx, and .csv files are allowed' });
  }

  let uploadedPath   = req.file.path;
  const gzUploadPath = req.file.path;
  const isCsv        = path.extname(originalName).toLowerCase() === '.csv';
  let parquetPath     = null;

  try {
    if (!fs.existsSync(UPLOAD_DIR)) fs.mkdirSync(UPLOAD_DIR, { recursive: true });

    if (wasGzipped) {
      uploadedPath = `${gzUploadPath}.decompressed`;
      await new Promise((resolve, reject) => {
        fs.createReadStream(gzUploadPath)
          .pipe(zlib.createGunzip())
          .pipe(fs.createWriteStream(uploadedPath))
          .on('finish', resolve)
          .on('error', reject);
      });
    }

    // CSVs are converted to Parquet before compress/encrypt — cuts a ~200MB
    // CSV down enough to survive Render free-tier memory limits on retrieval.
    // XLSX is left as-is (already a compressed binary format).
    let sourcePath = uploadedPath;
    let format     = 'original';
    if (isCsv) {
      parquetPath = `${uploadedPath}.parquet`;
      await convertCsvToParquet(uploadedPath, parquetPath);
      sourcePath = parquetPath;
      format     = 'parquet';
    }

    const rawBuffer    = fs.readFileSync(sourcePath);
    const originalHash = crypto.createHash('sha256').update(fs.readFileSync(uploadedPath)).digest('hex');
    const originalSize = fs.statSync(uploadedPath).size;
    const compressed    = await compressBuffer(rawBuffer);
    const encrypted      = encryptBuffer(compressed, userId);
    const safeFilename    = `${Date.now()}_${crypto.randomBytes(8).toString('hex')}.enc`;
    const filePath          = path.join(UPLOAD_DIR, safeFilename);

    fs.writeFileSync(filePath, encrypted);

    await dbRun(
      `INSERT INTO files (file_id, user_id, original_name, dashboard, size_bytes, compressed, hash, session_id, format)
       VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)`,
      [safeFilename, userId, originalName, dashboard, originalSize, originalHash, req.sessionID || '', format]
    );

    const origMB  = (originalSize / (1024*1024)).toFixed(2);
    const storMB  = (encrypted.length / (1024*1024)).toFixed(2);
    const savings = (((originalSize - encrypted.length) / originalSize) * 100).toFixed(0);

    await auditLog(req.user.email, 'FILE_UPLOAD',
      `${originalName} | ${origMB}MB → ${storMB}MB (${savings}% saved) | dashboard:${dashboard} | format:${format}`,
      req.ip);

    res.json({
      success:        true,
      fileId:         safeFilename,
      originalName,
      originalMB:     parseFloat(origMB),
      storedMB:       parseFloat(storMB),
      savings:        parseInt(savings),
      format,
      storageWarning: storage.softBlocked
    });
  } catch(err) {
    console.error('Upload error:', err);
    res.status(500).json({ error: 'Upload failed: ' + err.message });
  } finally {
    try { if (fs.existsSync(gzUploadPath)) fs.unlinkSync(gzUploadPath); } catch(e) {}
    try { if (wasGzipped && fs.existsSync(uploadedPath)) fs.unlinkSync(uploadedPath); } catch(e) {}
    try { if (parquetPath && fs.existsSync(parquetPath)) fs.unlinkSync(parquetPath); } catch(e) {}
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

    // Integrity check is skipped for parquet-converted files since the stored
    // bytes are a conversion of the original, not the original itself — the
    // hash was taken from the pre-conversion upload in that case.
    if (fileMeta.format !== 'parquet') {
      const hash = crypto.createHash('sha256').update(decompressed).digest('hex');
      if (hash !== fileMeta.hash) {
        await auditLog(req.user.email, 'FILE_INTEGRITY_FAIL', `Hash mismatch for ${fileId}`, req.ip);
        return res.status(500).json({ error: 'File integrity check failed' });
      }
    }

    await auditLog(req.user.email, 'FILE_READ', `Read: ${fileMeta.original_name}`, req.ip);

    // Sent as raw binary rather than base64-in-JSON: base64 adds ~33% size and
    // forces the browser to JSON.parse a huge string then manually decode it
    // byte-by-byte, which hung the tab on large (Parquet-converted) files.
    // Metadata travels in headers instead of a JSON envelope.
    res.set('Content-Type', 'application/octet-stream');
    res.set('X-File-Format', fileMeta.format || 'original');
    res.set('X-Original-Name', encodeURIComponent(fileMeta.original_name));
    res.set('Access-Control-Expose-Headers', 'X-File-Format, X-Original-Name');
    res.send(decompressed);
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