# EdStem MCP

![EdStem MCP — Read EdStem discussions in Codex](assets/edstem-mcp-banner.png)

Read EdStem courses and discussions in Codex using your personal Ed API key.

## Quick setup (Windows & macOS)

From your checkout, run:

```sh
uv run edstem-mcp setup
```

1. Paste your EdStem API key at the hidden prompt.
2. Setup verifies the key against EdStem and saves it in **macOS Keychain** or **Windows Credential Manager**.
3. Press Enter to automatically add `[mcp_servers.edstem]` (with your checkout path, `tool_timeout_sec = 600`, and `--with tzdata` on Windows) to `~/.codex/config.toml` (or `$CODEX_HOME/config.toml`).
4. Restart Codex.

## If the Australian API redirects

On Windows (PowerShell):

```powershell
$env:EDSTEM_BASE_URL = "https://edstem.org/api"
uv run edstem-mcp setup
```

On macOS:

```sh
EDSTEM_BASE_URL=https://edstem.org/api uv run edstem-mcp setup
```

Setup will also write the matching `[mcp_servers.edstem.env]` override into Codex's `config.toml` automatically.

## Manual Codex configuration

To save your key without editing Codex's config file, pass `--skip-codex-config` (`uv run edstem-mcp setup --skip-codex-config`). Setup will print the exact TOML block for your OS so you can paste it into `~/.codex/config.toml` yourself:

**Windows:**

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "C:/Users/you/edstem_mcp", "run", "--with", "tzdata", "edstem-mcp"]
tool_timeout_sec = 600
```

**macOS:**

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "/Users/you/edstem_mcp", "run", "edstem-mcp"]
tool_timeout_sec = 600
```

Rerun `uv run edstem-mcp setup` after rotating your key. If you set `EDSTEM_TOKEN` in the server environment, it takes precedence over the saved key.
