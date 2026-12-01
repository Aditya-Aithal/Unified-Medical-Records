import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
export const REPO_ROOT = path.resolve(__dirname, '..');

function loadRootEnv() {
  const envPath = path.join(REPO_ROOT, '.env');
  const parsed = {};
  if (!fs.existsSync(envPath)) return parsed;
  const lines = fs.readFileSync(envPath, 'utf-8').split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eq = trimmed.indexOf('=');
    if (eq === -1) continue;
    const key = trimmed.slice(0, eq).trim();
    const val = trimmed.slice(eq + 1).trim().replace(/^['"]|['"]$/g, '');
    parsed[key] = val;
  }
  return parsed;
}

const rootEnv = loadRootEnv();

function getEnv(name, fallback = '') {
  return process.env[name] ?? rootEnv[name] ?? fallback;
}

export function hasRealLlmKey() {
  const key = getEnv('LLM_API_KEY', '').trim();
  if (!key) return false;
  const lower = key.toLowerCase();
  if (
    lower.startsWith('placeholder') ||
    lower.startsWith('your_') ||
    lower.startsWith('your-') ||
    lower.startsWith('changeme') ||
    lower.startsWith('gemini-') ||
    lower.startsWith('gpt-') ||
    lower.startsWith('claude-')
  ) {
    return false;
  }
  return true;
}

export const CONFIG = {
  frontendUrl: getEnv('FRONTEND_URL', 'http://localhost:5173').replace(/\/+$/, ''),
  apiBaseUrl: getEnv('API_BASE_URL', 'http://localhost:8000').replace(/\/+$/, ''),
  outputDir: path.join(__dirname, 'output'),
  syntheticDir: path.join(REPO_ROOT, 'data', 'synthetic'),
  credentials: {
    doctor: {
      username: getEnv('DEMO_DOCTOR_USER', 'dr_rao'),
      password: getEnv('DEMO_DOCTOR_PASS', 'doctor123'),
    },
    admin: {
      username: getEnv('DEMO_ADMIN_USER', 'admin'),
      password: getEnv('DEMO_ADMIN_PASS', 'admin123'),
    },
    patient: {
      username: getEnv('DEMO_PATIENT_USER', 'patient_01'),
      password: getEnv('DEMO_PATIENT_PASS', 'patient123'),
    },
  },
  slowMoMs: 360,
  typeDelayMs: 60,
  readPauseMs: 1400,
};
