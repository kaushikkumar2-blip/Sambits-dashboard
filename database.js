const { Pool, neonConfig } = require('@neondatabase/serverless');
const crypto  = require('crypto');
require('dotenv').config();

// Bypasses Node's internal certificate store limits to accept 
// corporate proxy SSL inspection chains during local execution.
process.env.NODE_TLS_REJECT_UNAUTHORIZED = '0';

// Explicitly override Node's native WebSocket global with the hardened 'ws' library.
const ws = require('ws');
neonConfig.webSocketConstructor = ws;

// Connect to Neon Postgres
const pool = new Pool({
  connectionString: process.env.DATABASE_URL
});

// Catch background socket drops safely to prevent application crashes
pool.on('error', (err) => {
  console.error('⚠️ Unexpected idle connection drop on Neon database pool:', err.message || err);
});

let _ready = false;

function convertToPg(sql) {
  let i = 1;
  let pgSql = sql.replace(/\?/g, () => `$${i++}`); // Replace ? With $1, $2...
  pgSql = pgSql.replace(/datetime\('now'\)/gi, 'CURRENT_TIMESTAMP');
  pgSql = pgSql.replace(/INTEGER PRIMARY KEY AUTOINCREMENT/gi, 'SERIAL PRIMARY KEY');
  return pgSql;
}

async function initDB() {
  if (_ready) return pool;

  const client = await pool.connect();
  try {
    await client.query(convertToPg(`CREATE TABLE IF NOT EXISTS users (
      id SERIAL PRIMARY KEY, name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
      role TEXT NOT NULL DEFAULT 'user', status TEXT NOT NULL DEFAULT 'pending',
      totp_secret TEXT, totp_setup INTEGER NOT NULL DEFAULT 0,
      reg_ip TEXT, reg_ua TEXT, reg_country TEXT, reg_city TEXT,
      reg_isp TEXT, reg_vpn_flag INTEGER NOT NULL DEFAULT 0,
      last_login TIMESTAMP, last_ip TEXT, approved_by TEXT, approved_at TIMESTAMP,
      created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
      blocked_at TIMESTAMP, blocked_by TEXT, block_reason TEXT,
      active_session TEXT)`));

    await client.query(convertToPg(`CREATE TABLE IF NOT EXISTS files (
      id SERIAL PRIMARY KEY, file_id TEXT NOT NULL UNIQUE,
      user_id INTEGER NOT NULL, original_name TEXT NOT NULL,
      dashboard TEXT NOT NULL, size_bytes BIGINT NOT NULL,
      compressed INTEGER NOT NULL DEFAULT 0, hash TEXT NOT NULL,
      uploaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, session_id TEXT,
      format TEXT NOT NULL DEFAULT 'original')`));

    await client.query(`ALTER TABLE files ADD COLUMN IF NOT EXISTS format TEXT NOT NULL DEFAULT 'original'`);

    await client.query(convertToPg(`CREATE TABLE IF NOT EXISTS audit_log (
      id SERIAL PRIMARY KEY, user_email TEXT,
      action TEXT NOT NULL, detail TEXT, ip TEXT,
      created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)`));

    await client.query(convertToPg(`CREATE TABLE IF NOT EXISTS metrics_cache (
      dashboard_type TEXT PRIMARY KEY,
      metrics_json TEXT NOT NULL,
      updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)`));

    const adminRows = await client.query("SELECT id FROM users WHERE role = 'admin'");
    if (adminRows.rowCount === 0) {
      const bcrypt    = require('bcryptjs');
      const adminHash = bcrypt.hashSync(process.env.ADMIN_PASSWORD, 12);
      const encSecret = encryptTOTP(process.env.ADMIN_TOTP_SECRET);
      await client.query(convertToPg(`INSERT INTO users (name,email,password,role,status,totp_secret,totp_setup,created_at)
              VALUES (?,?,?,'admin','active',?,1,CURRENT_TIMESTAMP)`),
             [process.env.ADMIN_NAME||'Admin', process.env.ADMIN_EMAIL, adminHash, encSecret]);
      console.log('✅ Admin account created in Neon DB:', process.env.ADMIN_EMAIL);
    }

    _ready = true;
  } finally {
    client.release();
  }
}

async function dbAll(sql, params = []) {
  const { rows } = await pool.query(convertToPg(sql), params);
  return rows;
}

async function dbGet(sql, params = []) { 
  const rows = await dbAll(sql, params);
  return rows[0]; 
}

async function dbRun(sql, params = []) {
  const res = await pool.query(convertToPg(sql), params);
  return { changes: res.rowCount || 0 };
}

function encryptTOTP(secret) {
  const key = Buffer.from(process.env.FILE_ENCRYPTION_KEY,'utf8').slice(0,32);
  const iv  = crypto.randomBytes(16);
  const c   = crypto.createCipheriv('aes-256-gcm', key, iv);
  const enc = Buffer.concat([c.update(secret,'utf8'), c.final()]);
  const tag = c.getAuthTag();
  return iv.toString('hex')+':'+tag.toString('hex')+':'+enc.toString('hex');
}

function decryptTOTP(encrypted) {
  const key   = Buffer.from(process.env.FILE_ENCRYPTION_KEY,'utf8').slice(0,32);
  const parts = encrypted.split(':');
  const iv    = Buffer.from(parts[0],'hex');
  const tag   = Buffer.from(parts[1],'hex');
  const enc   = Buffer.from(parts[2],'hex');
  const d     = crypto.createDecipheriv('aes-256-gcm', key, iv);
  d.setAuthTag(tag);
  return Buffer.concat([d.update(enc), d.final()]).toString('utf8');
}

async function auditLog(userEmail, action, detail, ip) {
  try { await dbRun(`INSERT INTO audit_log (user_email,action,detail,ip) VALUES (?,?,?,?)`,
              [userEmail||'system', action, detail||'', ip||'']); } catch(e) {}
}

module.exports = { initDB, dbAll, dbGet, dbRun, encryptTOTP, decryptTOTP, auditLog };