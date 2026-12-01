# EdStem MCP

![EdStem MCP — Read EdStem discussions in Codex](https://raw.githubusercontent.com/NOK1A766/edstem_mcp/edstem-server-foundation/assets/edstem-mcp-banner.png)

Read Ed Discussion courses and threads from your agent that supports local `stdio` MCP servers.

## Run from PyPI with uvx

You’ll need `uv` and a personal Ed API key. `uvx` fetches and runs EdStem MCP directly from PyPI. [View EdStem MCP on PyPI](https://pypi.org/project/edstem-mcp/).

### Option 1. Ask your agent to set it up

Send this to an agent that can open a terminal you can type into and configure local MCP servers:

```text
Open an interactive terminal I can type into and run this command for me:
uvx --with tzdata edstem-mcp setup --base-url https://edstem.org/api

Wait for me to enter my Ed API key at the hidden terminal prompt and for setup to finish.
Then register uvx --with tzdata edstem-mcp as a local stdio MCP server in this client.
Set EDSTEM_BASE_URL=https://edstem.org/api in the server environment.
```

If your agent can only run background commands, use Option 2.

### Option 2. Set up from your terminal

With `uv` installed, run this in PowerShell on Windows or Terminal on macOS:

```sh
uvx --with tzdata edstem-mcp setup --base-url https://edstem.org/api
```

Enter your Ed API key at the hidden prompt. Setup verifies it and saves it in Windows Credential Manager or macOS Keychain.

Once setup finishes, choose one way to register the MCP server.

#### Method 1. Register it manually

For Codex, add this to `~/.codex/config.toml` (or `$CODEX_HOME/config.toml` if you set `CODEX_HOME`):

```toml
[mcp_servers.edstem]
command = "uvx"
args = ["--with", "tzdata", "edstem-mcp"]
tool_timeout_sec = 600

[mcp_servers.edstem.env]
EDSTEM_BASE_URL = "https://edstem.org/api"
```

For another MCP client, enter the same command, arguments, and environment variable in its local `stdio` server settings.

#### Method 2. Ask your agent to register it

Paste this prompt into your agent’s chat:

```text
I’ve completed EdStem MCP setup. Register EdStem as a local stdio MCP server.
Use this launch command:
uvx --with tzdata edstem-mcp

Set EDSTEM_BASE_URL=https://edstem.org/api in the server environment.
```

Once connected, try asking **“Which of my Ed courses are active this year?”**

If your institution uses a different Ed API endpoint, use that URL in both setup and the server environment. Rerun setup to rotate your key.

## How to create an Ed API key

If you don’t have an Ed API key yet, follow this walkthrough. Ed calls it an **API token**.

1. Sign in to Ed and click your profile icon in the top-right corner of the dashboard.

   ![Ed dashboard with the profile icon in the top-right corner](https://raw.githubusercontent.com/NOK1A766/edstem_mcp/edstem-server-foundation/assets/api-key/01-dashboard.png)

2. Select **Settings** from the profile menu.

   <img src="https://raw.githubusercontent.com/NOK1A766/edstem_mcp/edstem-server-foundation/assets/api-key/02-settings.png" alt="Profile menu with an arrow pointing to Settings" width="460">

3. Select **API Tokens** in the Settings sidebar.

   <img src="https://raw.githubusercontent.com/NOK1A766/edstem_mcp/edstem-server-foundation/assets/api-key/03-api-tokens.png" alt="Settings sidebar with an arrow pointing to API Tokens" width="435">

4. Click **Create Token**.

   ![API Tokens page with an arrow pointing to Create Token](https://raw.githubusercontent.com/NOK1A766/edstem_mcp/edstem-server-foundation/assets/api-key/04-create-token.png)

5. Click the copy icon before dismissing the confirmation. Ed shows the full token only once. Paste it into the hidden prompt when you run [setup](#option-2-set-up-from-your-terminal).

   ![Token confirmation with the token covered and an arrow pointing to the copy icon](https://raw.githubusercontent.com/NOK1A766/edstem_mcp/edstem-server-foundation/assets/api-key/05-copy-token.png)
