# EdStem MCP

![EdStem MCP — Read EdStem discussions in Codex](assets/edstem-mcp-banner.png)

EdStem MCP gives Codex read-only access to EdStem courses using your personal Ed API key.

## Set up on macOS or Windows

From your checkout, run:

```sh
uv run edstem-mcp setup
```

Paste your key at the hidden terminal prompt. Setup verifies it against EdStem and saves it in macOS Keychain or Windows Credential Manager, depending on your platform. Run the same command to replace the saved key after rotating it.

If the default Australian API URL redirects, run setup with the global API URL. On macOS:

```sh
EDSTEM_BASE_URL=https://edstem.org/api uv run edstem-mcp setup
```

In PowerShell on Windows:

```powershell
$env:EDSTEM_BASE_URL = "https://edstem.org/api"
uv run edstem-mcp setup
```

Configure the MCP server under the same OS user account, with the absolute path to your checkout:

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "/absolute/path/to/edstem_mcp", "run", "edstem-mcp"]
tool_timeout_sec = 600
```

On Windows, use a path such as `C:/Users/you/edstem_mcp`. Add `--with tzdata` to the server launch so Python can resolve the Sydney timezone used by course lookup:

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "C:/Users/you/edstem_mcp", "run", "--with", "tzdata", "edstem-mcp"]
tool_timeout_sec = 600
```

If you used the global API URL during setup, add the matching override:

```toml
[mcp_servers.edstem.env]
EDSTEM_BASE_URL = "https://edstem.org/api"
```

On any platform, you can supply `EDSTEM_TOKEN` in the MCP server's launch environment. An explicitly configured token takes precedence over the saved key. Remove an existing `EDSTEM_TOKEN` setting to use the stored key.

Full-history tools can take several minutes on a large course because they fetch the full replies for each matching thread. The Codex timeout in the examples allows time for those requests. [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)

Use the same checkout and Python environment for setup and MCP startup. If macOS denies Keychain access after a Python change, open Keychain Access and check the access settings for the `edstem-mcp` item whose account is your API URL.
