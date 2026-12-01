# EdStem MCP

![EdStem MCP — Read EdStem discussions in Codex](assets/edstem-mcp-banner.png)

Read Ed Discussion courses and threads from Codex or another agent that supports local `stdio` MCP servers.

## Get started

Install `uv` and have your personal Ed API key ready.

### Ask your agent to download it

Send this to an agent that can run terminal commands and configure local MCP servers:

> Clone https://github.com/NOK1A766/edstem_mcp. Read its setup instructions and give me the command to run in my terminal. After I enter my Ed API key there, register the local EdStem MCP server in this client using the launch settings from setup.

### Download from your terminal

In PowerShell on Windows or Terminal on macOS, run:

```sh
git clone https://github.com/NOK1A766/edstem_mcp.git
cd edstem_mcp
```

### Run setup on Windows or macOS

From the cloned repository, run one command:

```sh
uv run edstem-mcp setup --base-url https://edstem.org/api
```

Enter your key at the hidden prompt. Setup verifies it and saves it in Windows Credential Manager or macOS Keychain. If your institution uses a different Ed API endpoint, use that URL with `--base-url`.

Setup displays one line of local MCP launch settings with the repository path, API URL, and Windows time-zone support when needed. Give that line to your agent if it needs it. The agent registers the server in its own client, and the server reads the saved key when it starts. Keep the API key in the terminal prompt.

Once the client has connected, try asking “Which of my Ed courses are active this year?” Rerun setup to rotate your key.
