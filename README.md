# EdStem MCP

![EdStem MCP — Read EdStem discussions in Codex](assets/edstem-mcp-banner.png)

Read EdStem courses and discussions in Codex using your personal Ed API key.

## Windows

In PowerShell, run this from your checkout:

```powershell
uv run edstem-mcp setup
```

Enter your API key at the hidden prompt. Setup verifies it and saves it in Windows Credential Manager.

Add this to your Codex configuration and replace the path with your checkout’s absolute path. The `tzdata` package provides the Sydney time zone used by course lookup.

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "C:/Users/you/edstem_mcp", "run", "--with", "tzdata", "edstem-mcp"]
tool_timeout_sec = 600
```

## macOS

In Terminal, run this from your checkout:

```sh
uv run edstem-mcp setup
```

Enter your API key at the hidden prompt. Setup verifies it and saves it in macOS Keychain.

Add this to your Codex configuration and replace the path with your checkout’s absolute path.

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "/Users/you/edstem_mcp", "run", "edstem-mcp"]
tool_timeout_sec = 600
```

## If the Australian API redirects

On Windows, run `$env:EDSTEM_BASE_URL = "https://edstem.org/api"` in PowerShell, then rerun setup. On macOS, run `EDSTEM_BASE_URL=https://edstem.org/api uv run edstem-mcp setup`.

Use the same URL in your Codex configuration:

```toml
[mcp_servers.edstem.env]
EDSTEM_BASE_URL = "https://edstem.org/api"
```

Rerun setup after rotating your key. If you set `EDSTEM_TOKEN` in the server environment, it takes precedence over the saved key.
