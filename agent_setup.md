# Set up EdStem MCP for your agent

Follow these steps to connect the current client to Ed Discussion through a local `stdio` MCP server. Execute the setup and registration steps on the user’s Windows or macOS machine under the same OS account that will launch the server. The user enters their API key at the terminal prompt.

## 1. Check prerequisites

- Identify the current client and confirm it supports launching local `stdio` MCP servers. Use the registration mechanism for that client even if other agent CLIs are installed.
- Run `uvx --version` on the user’s machine to check that `uv` is installed.
- The user needs a personal Ed API key. Point them to the [API key walkthrough](README.md#how-to-create-an-ed-api-key) if they need one.

## 2. Verify and save the API key

If the user has already completed setup for this API endpoint, go to registration. Otherwise, open an interactive terminal the user can type into and run this command.

```sh
uvx --with tzdata edstem-mcp setup --base-url https://edstem.org/api
```

Have the user enter their key directly at the hidden terminal prompt. Keep the key out of chat, command arguments, and MCP configuration. Setup verifies the key and saves it in Windows Credential Manager or macOS Keychain.

If you can only run background commands, give the setup command to the user to run in their own terminal. Continue when setup succeeds or the user confirms it has already succeeded.

## 3. Register the MCP server

As soon as setup succeeds, register the server in the current client using its supported settings tool, CLI, or configuration format. Reuse a matching `edstem` entry if one exists. Update only the EdStem entry and preserve the client's other settings.

| Setting | Value |
| --- | --- |
| Name | `edstem` |
| Transport | Local `stdio` |
| Command | `uvx` |
| Arguments, in order | `--with`, `tzdata`, `edstem-mcp` |
| Server environment | `EDSTEM_BASE_URL=https://edstem.org/api` |
| Tool-call timeout, if supported | 600 seconds |

Keep `uvx` as the launcher so the client can recreate the package environment after a cache clear. If the institution requires a different endpoint, use the same API URL in `--base-url` and `EDSTEM_BASE_URL`.

For a new entry, use the matching CLI command when it is available. Run only the command for the current client.

**Codex**

```sh
codex mcp add edstem --env EDSTEM_BASE_URL=https://edstem.org/api -- uvx --with tzdata edstem-mcp
```

**Claude Code**

```sh
claude mcp add --scope user --env EDSTEM_BASE_URL=https://edstem.org/api --transport stdio edstem -- uvx --with tzdata edstem-mcp
```

For any other client that supports local `stdio` MCP, apply the settings from the table using that client’s configuration mechanism. If you lack permission to register the server, direct the user to the [manual registration example](README.md#method-1-register-it-manually).

## 4. Verify the connection

Confirm that the client discovers `edstem_list_courses`, then call that tool with `{}` to verify authenticated access. Reload the MCP configuration if the client supports it. If a restart requires user action, tell the user how to resume the check after restarting. Report whether the lookup succeeded. For a later thread request, obtain the user’s confirmed course ID before calling a thread tool.
