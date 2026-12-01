# EdStem MCP

![EdStem MCP — Read EdStem discussions in Codex](assets/edstem-mcp-banner.png)

Read Ed Discussion courses and threads from Codex or another agent that supports local `stdio` MCP servers.

## Get started

You’ll need `uv` and a personal Ed API key. The same setup command works on Windows and macOS.

### Option 1. Ask your agent to download it

Send this to an agent that can run terminal commands and configure local MCP servers:

```text
Clone https://github.com/NOK1A766/edstem_mcp and give me the setup command to run in my terminal.
After I enter my Ed API key there, register EdStem as a local stdio MCP server in this client.
```

### Option 2. Download it from your terminal

With Git installed, run these commands in PowerShell on Windows or Terminal on macOS:

```sh
git clone https://github.com/NOK1A766/edstem_mcp.git
cd edstem_mcp
```

### Run setup

From the cloned repository, run one command:

```sh
uv run edstem-mcp setup --base-url https://edstem.org/api
```

Enter your Ed API key at the hidden prompt. Setup verifies it, saves it in Windows Credential Manager or macOS Keychain, and displays the launch settings for your agent.

If your agent asks for the launch settings, share the line that setup displays. Keep the API key in the terminal. Your agent uses those settings to register EdStem in its client, so you can complete setup without editing a configuration file.

Once connected, try asking **“Which of my Ed courses are active this year?”**

If your institution uses a different Ed API endpoint, pass that URL with `--base-url`. Rerun setup to rotate your key.
