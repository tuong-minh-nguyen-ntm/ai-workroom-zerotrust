import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdir } from 'node:fs/promises';

const ollamaBase = (process.env.OLLAMA_HOST || 'http://127.0.0.1:11434').replace(/\/$/, '');
const workroomBase = (process.env.WORKROOM_BRIDGE_URL || 'http://127.0.0.1:4173').replace(/\/$/, '');
const codexBin = process.env.CODEX_BIN || '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex';
const packageDir = path.dirname(fileURLToPath(import.meta.url));
const codexSqliteHome = path.join(packageDir, '.codex-state');

const tools = [
  { name: 'ollama_list_models', description: 'Liệt kê các model Ollama local hiện có.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'ollama_chat', description: 'Gửi prompt đến model Ollama local do người dùng chỉ định. Chỉ trả lời văn bản, không thao tác file hoặc ứng dụng.', inputSchema: { type: 'object', properties: { model: { type: 'string' }, prompt: { type: 'string', maxLength: 12000 } }, required: ['model', 'prompt'], additionalProperties: false } },
  { name: 'codex_read_only_review', description: 'Yêu cầu Codex review chỉ đọc. Không sửa file, không chạy lệnh ghi, không publish.', inputSchema: { type: 'object', properties: { prompt: { type: 'string', maxLength: 12000 } }, required: ['prompt'], additionalProperties: false } },
  { name: 'workroom_deliver_response', description: 'Gửi câu trả lời cuối cùng của phiên Claude Desktop hoặc Antigravity Desktop về đúng popup Workroom đang chờ. Chỉ gọi khi prompt có taskId Workroom; gửi toàn bộ câu trả lời cuối, không gửi suy luận nội bộ.', inputSchema: { type: 'object', properties: { taskId: { type: 'string', minLength: 36, maxLength: 36 }, response: { type: 'string', minLength: 1, maxLength: 300000 } }, required: ['taskId', 'response'], additionalProperties: false } }
];

async function listModels() {
  const r = await fetch(`${ollamaBase}/api/tags`, { signal: AbortSignal.timeout(5000) });
  if (!r.ok) throw new Error(`Ollama HTTP ${r.status}`);
  return (await r.json()).models?.map(m => m.name) || [];
}
async function ollamaChat(model, prompt) {
  if (!(await listModels()).includes(model)) throw new Error(`Model '${model}' chưa có trong Ollama local.`);
  const r = await fetch(`${ollamaBase}/api/chat`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ model, stream: false, messages: [{ role: 'user', content: prompt }] }), signal: AbortSignal.timeout(120000) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Ollama HTTP ${r.status}`);
  return data.message?.content || '';
}
async function codexReview(prompt) {
  await mkdir(codexSqliteHome, { recursive: true });
  return new Promise((resolve, reject) => {
    const child = spawn(codexBin, ['exec', '--ignore-user-config', '--sandbox', 'read-only', '--skip-git-repo-check', '--ephemeral', '-'], { cwd: process.env.AGENTIC_OS_WORKSPACE || packageDir, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, NO_COLOR: '1', CODEX_SQLITE_HOME: codexSqliteHome } });
    let out = '', err = '';
    const timer = setTimeout(() => { child.kill('SIGTERM'); reject(new Error('Codex review timed out.')); }, 180000);
    child.stdout.on('data', x => { out += x; if (out.length > 300000) child.kill('SIGTERM'); });
    child.stderr.on('data', x => { err += x; if (err.length > 30000) err = err.slice(-30000); });
    child.on('error', e => { clearTimeout(timer); reject(new Error(e.message)); });
    child.on('close', code => { clearTimeout(timer); code === 0 ? resolve(out.trim()) : reject(new Error(err.trim() || `Codex ended with ${code}`)); });
    child.stdin.end(`Review this request in read-only mode. Do not edit files, run write commands, or publish anything. Return findings with severity and recommended changes.\n\n${prompt}`);
  });
}
async function deliverResponse(taskId, response) {
  const r = await fetch(`${workroomBase}/api/desktop/response`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ taskId, response }), signal: AbortSignal.timeout(10000)
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Workroom HTTP ${r.status}`);
  return `Đã gửi câu trả lời về popup Workroom (${data.taskId}).`;
}
const reply = (id, result) => process.stdout.write(`${JSON.stringify({ jsonrpc: '2.0', id, result })}\n`);
async function handle(msg) {
  if (!msg || typeof msg !== 'object' || !msg.method) return;
  if (msg.method === 'notifications/initialized' || msg.method.startsWith('notifications/')) return;
  if (msg.method === 'initialize') return reply(msg.id, { protocolVersion: '2025-03-26', capabilities: { tools: {} }, serverInfo: { name: 'agentic-os-local-bridge', version: '1.0.0' } });
  if (msg.method === 'ping') return reply(msg.id, {});
  if (msg.method === 'tools/list') return reply(msg.id, { tools });
  if (msg.method === 'tools/call') {
    const args = msg.params?.arguments || {};
    try {
      let text;
      if (msg.params?.name === 'ollama_list_models') text = JSON.stringify(await listModels(), null, 2);
      else if (msg.params?.name === 'ollama_chat') text = await ollamaChat(String(args.model || ''), String(args.prompt || ''));
      else if (msg.params?.name === 'codex_read_only_review') text = await codexReview(String(args.prompt || ''));
      else if (msg.params?.name === 'workroom_deliver_response') text = await deliverResponse(String(args.taskId || ''), String(args.response || ''));
      else return reply(msg.id, { isError: true, content: [{ type: 'text', text: 'Unknown tool.' }] });
      return reply(msg.id, { content: [{ type: 'text', text }], isError: false });
    } catch (e) { return reply(msg.id, { isError: true, content: [{ type: 'text', text: e.message }] }); }
  }
  if (msg.id !== undefined) reply(msg.id, { error: { code: -32601, message: 'Method not found' }, jsonrpc: '2.0', id: msg.id });
}

const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
input.on('line', line => { try { void handle(JSON.parse(line)); } catch { /* Ignore malformed input; keep stdout protocol clean. */ } });
