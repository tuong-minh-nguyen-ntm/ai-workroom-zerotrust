import http from 'node:http';
import { execFileSync, spawn } from 'node:child_process';
import { mkdir, readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';

const here = path.dirname(fileURLToPath(import.meta.url));
const host = '127.0.0.1';
const port = Number(process.env.PORT || 4173);
const ollamaBase = (process.env.OLLAMA_HOST || 'http://127.0.0.1:11434').replace(/\/$/, '');
const codexBin = process.env.CODEX_BIN || '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex';
const maxBody = 1024 * 1024;
const codexSqliteHome = path.join(here, '.codex-state');
const desktopHandoffs = new Map();
const desktopHandoffTtlMs = 6 * 60 * 60 * 1000;

const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8' };
const send = (res, code, body, type = 'application/json; charset=utf-8') => {
  res.writeHead(code, { 'content-type': type, 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' });
  res.end(Buffer.isBuffer(body) || typeof body === 'string' ? body : JSON.stringify(body));
};
const get = async (url, ms = 2500) => {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try { return await fetch(url, { signal: ctrl.signal }); } finally { clearTimeout(timer); }
};
async function bodyJson(req) {
  let raw = '';
  for await (const chunk of req) {
    raw += chunk;
    if (raw.length > maxBody) throw Object.assign(new Error('Request too large'), { status: 413 });
  }
  try { return JSON.parse(raw || '{}'); } catch { throw Object.assign(new Error('Invalid JSON'), { status: 400 }); }
}
async function ollamaStatus() {
  try {
    const r = await get(`${ollamaBase}/api/tags`);
    if (!r.ok) return { connected: false, models: [], detail: `Ollama HTTP ${r.status}` };
    const data = await r.json();
    return { connected: true, models: (data.models || []).map(m => m.name), detail: 'Ollama API ready' };
  } catch (e) { return { connected: false, models: [], detail: e.name === 'AbortError' ? 'Ollama request timed out' : 'Could not reach the Ollama API' }; }
}
async function cliStatus(bin, args = ['--version'], timeoutMs = 2500) {
  return new Promise(resolve => {
    const child = spawn(bin, args, { stdio: ['ignore', 'pipe', 'ignore'], env: process.env });
    let out = '';
    const timer = setTimeout(() => { child.kill('SIGTERM'); resolve({ installed: true, ready: false, detail: 'CLI is installed, but login/readiness could not be confirmed' }); }, timeoutMs);
    child.stdout.on('data', c => { out += c; });
    child.on('error', () => { clearTimeout(timer); resolve({ installed: false, ready: false, detail: 'CLI is not installed' }); });
    child.on('close', code => { clearTimeout(timer); resolve({ installed: true, ready: code === 0, detail: out.trim().split('\n')[0] || (code === 0 ? 'CLI is responding' : 'CLI is installed, but login may be required') }); });
  });
}
function geminiApiKey() {
  if (process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY) return process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY;
  try {
    return execFileSync('/usr/bin/swift', [path.join(here, 'keychain-gemini-read.swift')], { encoding: 'utf8', timeout: 6000, maxBuffer: 4096 }).trim();
  } catch { return ''; }
}
async function mcpClientConfig(file) {
  try {
    const config = JSON.parse(await readFile(file, 'utf8'));
    const args = config.mcpServers?.['agentic-os-local']?.args || [];
    return { configured: args.includes(path.join(here, 'mcp-server.mjs')) };
  } catch { return { configured: false }; }
}
async function ollamaChat(model, prompt) {
  if (!model) throw Object.assign(new Error('Choose a local model from the list first.'), { status: 400 });
  const r = await fetch(`${ollamaBase}/api/chat`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ model, stream: false, messages: [{ role: 'user', content: prompt }] }),
    signal: AbortSignal.timeout(120000)
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || `Ollama HTTP ${r.status}`), { status: 502 });
  return data.message?.content || '';
}
async function geminiModels() {
  const key = geminiApiKey();
  if (!key) throw Object.assign(new Error('Google AI Studio key is not saved in macOS Keychain.'), { status: 400 });
  const r = await fetch('https://generativelanguage.googleapis.com/v1beta/models', { headers: { 'x-goog-api-key': key }, signal: AbortSignal.timeout(15000) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error?.message || `Gemini API HTTP ${r.status}`), { status: 502 });
  return (data.models || []).filter(m => (m.supportedGenerationMethods || []).includes('interactions.create') || (m.supportedGenerationMethods || []).includes('generateContent'))
    .map(m => ({ name: String(m.name || '').replace(/^models\//, ''), displayName: m.displayName || m.name }))
    .filter(m => /^(gemini|gemma)-/i.test(m.name) && !/computer-use|robotics|deep-research|nano-banana|image|video|transcribe|tts|lyria|omni/i.test(m.name));
}
async function geminiChat(model, prompt) {
  const key = geminiApiKey();
  if (!key) throw Object.assign(new Error('Google AI Studio key is not saved in macOS Keychain.'), { status: 400 });
  if (!model) throw Object.assign(new Error('Choose a Gemini model from the list first.'), { status: 400 });
  const r = await fetch('https://generativelanguage.googleapis.com/v1beta/interactions', {
    method: 'POST', headers: { 'content-type': 'application/json', 'x-goog-api-key': key },
    body: JSON.stringify({ model, input: prompt }), signal: AbortSignal.timeout(120000)
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error?.message || `Gemini API HTTP ${r.status}`), { status: 502 });
  const text = data.output_text || (data.outputs || []).filter(x => x.type === 'text').map(x => x.text || '').join('\n');
  if (!text) throw Object.assign(new Error(`Gemini returned status ${data.status || 'no content'} without any text.`), { status: 502 });
  return text;
}
async function codexReview(prompt) {
  await mkdir(codexSqliteHome, { recursive: true });
  return new Promise((resolve, reject) => {
    const child = spawn(codexBin, ['exec', '--ignore-user-config', '--sandbox', 'read-only', '--skip-git-repo-check', '--ephemeral', '-'], {
      cwd: here, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, NO_COLOR: '1', CODEX_SQLITE_HOME: codexSqliteHome }
    });
    let out = '', err = '';
    const timer = setTimeout(() => { child.kill('SIGTERM'); reject(Object.assign(new Error('Codex review timed out.'), { status: 504 })); }, 180000);
    child.stdout.on('data', c => { out += c; if (out.length > 300000) child.kill('SIGTERM'); });
    child.stderr.on('data', c => { err += c; if (err.length > 30000) err = err.slice(-30000); });
    child.on('error', e => { clearTimeout(timer); reject(Object.assign(new Error(`Could not start Codex CLI: ${e.message}`), { status: 502 })); });
    child.on('close', code => {
      clearTimeout(timer);
      if (code !== 0) reject(Object.assign(new Error(err.trim() || `Codex exited with code ${code}`), { status: 502 }));
      else resolve(out.trim());
    });
    child.stdin.end(`Answer the following request. You are running in read-only mode: do not modify files, run write commands, or send data externally. If the request requires action, describe the steps instead of performing them.\n\n${prompt}`);
  });
}

const server = http.createServer(async (req, res) => {
  const origin = req.headers.origin;
  if (origin && origin !== `http://${host}:${port}`) return send(res, 403, { error: 'Origin not allowed' });
  const u = new URL(req.url, `http://${host}:${port}`);
  try {
    if (req.method === 'GET' && u.pathname === '/api/health') {
      const local = await ollamaStatus();
      const codex = await cliStatus(codexBin, ['login', 'status']);
      const claudeDesktopMcp = await mcpClientConfig(path.join(os.homedir(), 'Library/Application Support/Claude/claude_desktop_config.json'));
      const antigravityMcp = await mcpClientConfig(path.join(os.homedir(), '.gemini/config/mcp_config.json'));
      const hasGeminiKey = Boolean(geminiApiKey());
      return send(res, 200, {
        ollama: local,
        codexCli: codex.installed,
        codex,
        claudeDesktop: 'deep-link-prefill', antigravityDesktop: 'open-and-copy',
        geminiApi: { configured: hasGeminiKey, detail: hasGeminiKey ? 'Key is stored in macOS Keychain' : 'API key is not configured' },
        mcp: { configured: Boolean(claudeDesktopMcp.configured || antigravityMcp.configured), tools: ['ollama_list_models', 'ollama_chat', 'codex_read_only_review', 'workroom_deliver_response'], clients: { claudeDesktop: claudeDesktopMcp, antigravity: antigravityMcp } },
        safety: 'Codex performs read-only reviews only; file changes, desktop actions, sending, and publishing require user approval.'
      });
    }
    if (req.method === 'GET' && u.pathname === '/api/news') {
      const r = await get('https://hacker-news.firebaseio.com/v0/topstories.json', 8000);
      if (!r.ok) throw Object.assign(new Error(`Hacker News HTTP ${r.status}`), { status: 502 });
      const ids = (await r.json()).slice(0, 40);
      const items = await Promise.all(ids.map(async id => {
        try { const q = await get(`https://hacker-news.firebaseio.com/v0/item/${id}.json`, 5000); return q.ok ? q.json() : null; } catch { return null; }
      }));
      const stories = items.filter(x => x && x.type === 'story' && x.title);
      const ai = /\b(ai|artificial intelligence|llm|gpt|claude|gemini|agent|ollama|open.?source model|machine learning)\b/i;
      return send(res, 200, { source: 'Hacker News', fetchedAt: new Date().toISOString(), stories: stories.filter(x => ai.test(x.title)).slice(0, 20).map(({ id, title, url, score, by, time, descendants }) => ({ id, title, url: url || `https://news.ycombinator.com/item?id=${id}`, score, by, time, comments: descendants || 0 })) });
    }
    if (req.method === 'GET' && u.pathname === '/api/gemini/models') {
      return send(res, 200, { models: await geminiModels() });
    }
    if (req.method === 'POST' && u.pathname === '/api/desktop/handoffs') {
      const input = await bodyJson(req);
      const provider = String(input.provider || '');
      const prompt = String(input.prompt || '').trim();
      if (!['claude-desktop', 'antigravity-desktop'].includes(provider)) return send(res, 400, { error: 'Only Claude Desktop and Antigravity Desktop are supported.' });
      if (!prompt || prompt.length > 12000) return send(res, 400, { error: 'Prompt must be between 1 and 12,000 characters.' });
      const now = Date.now();
      for (const [id, task] of desktopHandoffs) if (now - task.createdAt > desktopHandoffTtlMs) desktopHandoffs.delete(id);
      const taskId = randomUUID();
      desktopHandoffs.set(taskId, { taskId, provider, prompt, status: 'pending', createdAt: now });
      return send(res, 201, { taskId });
    }
    if (req.method === 'GET' && u.pathname.startsWith('/api/desktop/handoffs/')) {
      const taskId = decodeURIComponent(u.pathname.slice('/api/desktop/handoffs/'.length));
      const task = desktopHandoffs.get(taskId);
      if (!task) return send(res, 404, { error: 'Handoff session does not exist or has expired.' });
      return send(res, 200, { taskId, provider: task.provider, status: task.status, response: task.response || null, completedAt: task.completedAt || null });
    }
    if (req.method === 'POST' && u.pathname === '/api/desktop/response') {
      const input = await bodyJson(req);
      const task = desktopHandoffs.get(String(input.taskId || ''));
      const response = String(input.response || '').trim();
      if (!task) return send(res, 404, { error: 'No Workroom session is waiting for a response.' });
      if (task.status === 'complete') return send(res, 409, { error: 'Workroom has already received a response for this session.' });
      if (!response || response.length > 300000) return send(res, 400, { error: 'Response must be between 1 and 300,000 characters.' });
      task.response = response;
      task.status = 'complete';
      task.completedAt = Date.now();
      return send(res, 200, { received: true, taskId: task.taskId, provider: task.provider });
    }
    if (req.method === 'POST' && u.pathname === '/api/desktop/open-antigravity') {
      const child = spawn('/usr/bin/open', ['-a', 'Antigravity'], { stdio: 'ignore' });
      child.on('error', e => console.error(`Could not open Antigravity Desktop: ${e.message}`));
      return send(res, 200, { opened: true, app: 'Antigravity Desktop' });
    }
    if (req.method === 'POST' && u.pathname === '/api/run') {
      const input = await bodyJson(req);
      const prompt = String(input.prompt || '').trim();
      if (!prompt) return send(res, 400, { error: 'Enter a request first.' });
      if (prompt.length > 12000) return send(res, 413, { error: 'Request cannot exceed 12,000 characters.' });
      let text;
      if (input.provider === 'ollama') text = await ollamaChat(String(input.model || ''), prompt);
      else if (input.provider === 'gemini') text = await geminiChat(String(input.model || ''), prompt);
      else if (input.provider === 'codex') text = await codexReview(prompt);
      else return send(res, 400, { error: 'Unsupported provider. Claude Desktop and Antigravity Desktop use app handoff mode.' });
      return send(res, 200, { text, provider: input.provider, reviewRequired: true });
    }
    const rel = u.pathname === '/' ? 'index.html' : decodeURIComponent(u.pathname.slice(1));
    const file = path.resolve(here, rel);
    if (!file.startsWith(here + path.sep)) return send(res, 403, 'Forbidden', 'text/plain; charset=utf-8');
    const data = await readFile(file);
    return send(res, 200, data, mime[path.extname(file)] || 'application/octet-stream');
  } catch (e) {
    return send(res, e.status || 500, { error: e.message || 'Internal error' });
  }
});
server.listen(port, host, () => console.log(`Agentic OS bridge: http://${host}:${port}`));
