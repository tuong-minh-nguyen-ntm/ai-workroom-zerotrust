import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const home = os.homedir();
const workroomDir = '/Users/_ngtminhhhh_/Project/Workroom/01_Workroom';
const nodeBin = process.execPath;
const mcpScript = path.join(workroomDir, 'mcp-server.mjs');
const launcher = path.join(workroomDir, 'workroom');

// 1. Install `workroom` and `node` symlinks into ~/.gemini/antigravity/bin (already on PATH) and ~/.local/bin
for (const binDir of [path.join(home, '.gemini/antigravity/bin'), path.join(home, '.local/bin')]) {
  try {
    fs.mkdirSync(binDir, { recursive: true });
    const targetWorkroom = path.join(binDir, 'workroom');
    try { fs.unlinkSync(targetWorkroom); } catch {}
    fs.symlinkSync(launcher, targetWorkroom);
    console.log(`Installed command: ${targetWorkroom} -> ${launcher}`);

    const targetNode = path.join(binDir, 'node');
    if (!fs.existsSync(targetNode)) {
      fs.symlinkSync(nodeBin, targetNode);
      console.log(`Linked node runtime: ${targetNode} -> ${nodeBin}`);
    }
  } catch (e) {
    console.warn(`Skipped ${binDir}: ${e.message}`);
  }
}

// 2. Ensure ~/.zshrc has ~/.local/bin and workroom alias
const zshrcPath = path.join(home, '.zshrc');
try {
  let zshrc = fs.existsSync(zshrcPath) ? fs.readFileSync(zshrcPath, 'utf8') : '';
  const marker = '# AI Workroom CLI';
  const snippet = `\n${marker}\nexport PATH="$HOME/.local/bin:$HOME/.gemini/antigravity/bin:$PATH"\nalias workroom="${launcher}"\n`;
  if (!zshrc.includes(marker)) {
    fs.writeFileSync(zshrcPath, zshrc.replace(/\s*$/, '\n') + snippet, 'utf8');
    console.log(`Updated ${zshrcPath}`);
  } else {
    console.log(`${zshrcPath} already configured`);
  }
} catch (e) {
  console.warn(`Could not update ${zshrcPath}: ${e.message}`);
}

// 3. Update MCP JSON configs (Antigravity & Claude Desktop)
const mcpJsonConfigs = [
  path.join(home, '.gemini/config/mcp_config.json'),
  path.join(home, 'Library/Application Support/Claude/claude_desktop_config.json')
];
for (const cfgPath of mcpJsonConfigs) {
  try {
    fs.mkdirSync(path.dirname(cfgPath), { recursive: true });
    let cfg = {};
    if (fs.existsSync(cfgPath)) {
      const raw = fs.readFileSync(cfgPath, 'utf8').trim();
      if (raw) cfg = JSON.parse(raw);
    }
    cfg.mcpServers = cfg.mcpServers || {};
    cfg.mcpServers['agentic-os-local'] = {
      command: nodeBin,
      args: [mcpScript]
    };
    fs.writeFileSync(cfgPath, JSON.stringify(cfg, null, 2) + '\n', 'utf8');
    console.log(`Configured MCP server in ${cfgPath}`);
  } catch (e) {
    console.warn(`Skipped MCP config ${cfgPath}: ${e.message}`);
  }
}
