#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const logDir = path.join(repoRoot, 'logs');
const logFile = path.join(logDir, 'daily-checkin.log');

const pad = (n) => String(n).padStart(2, '0');
const now = new Date();
const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;

fs.mkdirSync(logDir, { recursive: true });
const existing = fs.existsSync(logFile) ? fs.readFileSync(logFile, 'utf8') : '';
const lines = existing.split(/\r?\n/).filter(Boolean);

if (lines.some((line) => line.startsWith(`${today}\t`))) {
	console.log(`[每日签到] ${today} 今日已签到，无需重复记录`);
	process.exit(0);
}

const time = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
const record = `${today}\t${time}\t签到成功`;
const prefix = existing && !existing.endsWith('\n') ? '\n' : '';
fs.appendFileSync(logFile, `${prefix}${record}\n`, 'utf8');

console.log(`[每日签到] ${today} ${time} 签到成功（累计 ${lines.length + 1} 次）`);
console.log(`[每日签到] 日志文件：${path.relative(repoRoot, logFile)}`);
