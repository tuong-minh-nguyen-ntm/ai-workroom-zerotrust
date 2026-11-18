# Agentic OS — local bridge

This package turns the attached HTML prototype into a loopback web UI and includes an optional MCP server for Claude Desktop, Antigravity and Codex.

## Run the web UI

In Terminal, simply run:

```sh
workroom
```

Or run the server directly:

```sh
cd "/Users/_ngtminhhhh_/Project/Workroom/01_Workroom"
./workroom
```

Supported commands: `workroom` (starts background server and opens browser), `workroom status`, `workroom restart`, `workroom stop`, `workroom logs`, and `workroom fg`.

Open `http://127.0.0.1:4173`. The server binds only to loopback. Ollama requests go to `http://127.0.0.1:11434` by default. Set `OLLAMA_HOST` if your local endpoint differs.

The page shows which providers are actually available. Google AI Studio's Gemini API key is stored in macOS Keychain (`AgenticOS.GoogleAIStudio` / `workroom`); the bridge reads it server-side and never sends it to the browser. Codex review uses the installed Codex CLI in `read-only` and `ephemeral` mode. Claude Desktop and Antigravity Desktop are handed off to their native apps; this build does not invoke Claude Code CLI or Antigravity CLI.

## Use the bridge from Claude Desktop, Antigravity or Codex

The package includes a small MCP stdio server. It exposes four tools: list local Ollama models, send a prompt to a chosen Ollama model, request a Codex review in read-only mode, and deliver a Claude Desktop or Antigravity Desktop response to the matching Workroom popup.

Add the following server entry in each app's MCP configuration, preserving any existing entries:

```json
{
  "mcpServers": {
    "agentic-os-local": {
      "command": "/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node",
      "args": ["/Users/_ngtminhhhh_/Project/Workroom/01_Workroom/mcp-server.mjs"]
    }
  }
}
```

Claude Desktop normally stores this under `~/Library/Application Support/Claude/claude_desktop_config.json`; Antigravity uses `~/.gemini/config/mcp_config.json`. Codex uses `~/.codex/config.toml` with this TOML entry:

```toml
[mcp_servers.agentic-os-local]
command = "/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node"
args = ["/Users/_ngtminhhhh_/Project/Workroom/01_Workroom/mcp-server.mjs"]
```

Restart the client after adding the entry. The MCP server is launched by the client and talks only to local Ollama plus the installed Codex CLI. Do not add `ANTHROPIC_API_KEY` to these desktop app configs unless you specifically want that process to access the API key.

## Safety and current limits

- The web UI sends text only to the provider selected by the user. Attachment names are displayed, but attachment contents are not sent.
- Codex review is read-only. The bridge never applies edits, shell commands, sends messages, or publishes results.
- Claude Desktop's and Antigravity's MCP connections let those apps call Workroom tools; MCP does not expose their active chats to the web. Workroom opens Claude Desktop with a prefilled prompt using its documented deep link. For Antigravity, Workroom copies the prompt and opens the desktop app. The prompt includes an opaque task ID and asks the app to call `workroom_deliver_response` with its final answer. Workroom polls that task and shows the returned response in its matching popup. The user still reviews and sends the prompt in the desktop app. If the app does not call the MCP tool, its answer remains in that app. No CLI-based Claude or Antigravity generation is used.
- Gemini API calls send the selected prompt plus the Keychain credential to Google's Gemini API. The credential is never put in frontend JavaScript, localStorage, or project files.
- The bridge reached the local Ollama API and listed four local models: `gemma3:4b`, `qwen2.5-coder:7b`, `gemma3:12b`, and `qwen2.5:14b`. No prompt was sent as part of the connection check.
- The source HTML in Downloads is untouched by this package. `index.html` is the integrated copy.

## AI Workroom UI

The local workroom now keeps the navigation to Skills, Automations and AI research news. The landing page includes a live health panel for Ollama, Codex CLI, MCP tools, Claude and Antigravity. Only Ollama and read-only Codex review can receive web prompts in this build. Claude Desktop and Antigravity are shown as unavailable for direct web control unless an explicitly supported CLI/remote-control integration is installed and enabled; their desktop apps are not falsely marked connected.

Skills, schedules, and run history are stored in this browser's localStorage. Skills can be created in Workroom or installed from Markdown, TXT, and JSON files; type `/` in the prompt bar to choose an installed skill. New schedules start paused and can call only Ollama or Codex review. Each automation result waits for explicit approval or rejection in its card. Schedules run in the browser while the page is open; they stop when the page/browser is closed or the Mac sleeps. AI research news is fetched on demand from the public Hacker News API and filtered by AI-related titles.

The home orb's agent choice is synchronized with the bridge provider: Codex routes to the installed Codex CLI in read-only mode, Claude and Antigravity open their desktop apps for prompt handoff, and Local Agent routes to Ollama. API and Ollama responses appear in small floating panels beside the orb. Desktop handoffs first appear as pending cards; when the desktop app calls the MCP response tool, the final answer replaces the pending card and is saved with local Workroom history.
