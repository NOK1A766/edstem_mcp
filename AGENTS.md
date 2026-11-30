# AGENTS.md — edstem-mcp

Read-only MCP server (stdio, Python 3.11, `uv`) that lets a Codex agent read EdStem course threads.

Two sources of truth — do not blur them:
- `spec/edstem-mcp-spec.md` — **WHAT** to build. Behaviour changes start there.
- `AGENTS.md` (this file) — **WHERE** code lives and **HOW** to verify it.

## Current state

Scaffold only: `src/edstem_mcp/__init__.py` still holds the `uv` stub `main()` that prints to stdout. Everything in **Layout** below except `__init__.py` must be created. Delete this section once the layout exists and `HANDOFF.md` has been removed.

## Layout (authoritative)

| Path | Responsibility |
| --- | --- |
| `src/edstem_mcp/__init__.py` | Package marker only. No server instance, no logic, no `print()`. |
| `src/edstem_mcp/__main__.py` | Entry point: `main()` calls `mcp.run()` under `if __name__ == "__main__":`. |
| `src/edstem_mcp/server.py` | The single `MCPServer` instance, its `lifespan` (config + HTTP client lifecycle), and `register_all(mcp)`. |
| `src/edstem_mcp/config.py` | Env → `Settings` via `pydantic-settings` (`EDSTEM_TOKEN`, `EDSTEM_BASE_URL`, `EDSTEM_TIMEOUT_S`). Validated at server startup (`lifespan`/`main()`), not at module import time. |
| `src/edstem_mcp/errors.py` | Typed errors: `AuthError`, `NotFoundError`, `UpstreamError`, `NoResults`. |
| `src/edstem_mcp/schemas.py` | Pydantic models for tool I/O: `CourseSummary`, `CourseList`, `ThreadResult`, `ThreadList`. The tool contract lives here. |
| `src/edstem_mcp/formatting.py` | Shape the thread number, verbatim original post, and full replies for Codex to summarize. |
| `src/edstem_mcp/tools/__init__.py` | `register_all(mcp)` wires every tool group onto the `MCPServer` instance. |
| `src/edstem_mcp/tools/courses.py` | Thin async MCP tool handler (`edstem_list_courses`) for resolving user-facing course names/codes to `course_id`. |
| `src/edstem_mcp/tools/threads.py` | Thin async MCP tool handlers (`validate -> edstem/ -> domain/ -> formatting`). |
| `src/edstem_mcp/edstem/__init__.py` | Package marker for the EdStem HTTP layer. |
| `src/edstem_mcp/edstem/client.py` | `httpx2.AsyncClient` wrapper: auth header, pagination, retries, HTTP status → `errors.py` mapping. |
| `src/edstem_mcp/edstem/courses.py` | EdStem enrolled-courses endpoint call (e.g. `/api/user`) returning parsed course metadata, with optional short in-memory TTL cache. |
| `src/edstem_mcp/edstem/threads.py` | EdStem thread endpoint calls returning parsed API payloads. |
| `src/edstem_mcp/domain/__init__.py` | Package marker for pure domain logic. |
| `src/edstem_mcp/domain/window.py` | Pure time-window filtering functions. No I/O, no MCP types, no async. |
| `src/edstem_mcp/domain/rank.py` | Pure ranking and tie-breaking functions. No I/O, no MCP types, no async. |
| `.env.example` | Documents `EDSTEM_TOKEN`, `EDSTEM_BASE_URL` (default `https://au.edstem.org/api`), and `EDSTEM_TIMEOUT_S`. |
| `spec/edstem-mcp-spec.md` | Requirements document (committed to git); read before changing any behaviour. |

## Tools

| Function / tool name | Purpose / ranks by | Windows / filters |
| --- | --- | --- |
| `edstem_list_courses` | Maps active, current-year course names/codes to `course_id` (`course_id`, `code`, `name`, `year`, `session`, `status`, `role`) | Optional `query` substring filter |
| `edstem_top_viewed_threads` | view count, with author role for highlighting tutor threads | 7 / 14 / 30 days |
| `edstem_top_replied_threads` | reply count | 3 / 7 / 14 days |
| `edstem_top_rated_threads` | stars or likes (`metric`) | 7 / 14 / 30 days |
| `edstem_staff_threads` | unpinned lecturer and tutor threads with author roles | Entire course history |

**Course name → `course_id` workflow.** When the user names a course without a known `course_id`, Codex asks the user for the ID and reuses the confirmed mapping within the current chat. Each thread call takes one explicit `course_id`. `edstem_list_courses` can help the user find it.

Every thread result carries the thread number, EdStem's verbatim plain-text `document` as `original_post`, and full replies. Codex adds the clearly labelled summary when presenting results. Report both star and like counts, with likes sourced from `vote_count`.

## Where new code goes

| Task | Files to touch |
| --- | --- |
| New tool | `src/edstem_mcp/tools/<group>.py`, `tools/__init__.py`, `schemas.py` |
| New ranking metric | `domain/rank.py`, `schemas.py` (`Literal`) |
| New window set | `domain/window.py`, the tool's signature |
| New EdStem endpoint | `edstem/courses.py`, `edstem/threads.py`, or a new module in `edstem/` |
| Change response shape | `formatting.py`, `schemas.py` |

## Rules

- **Stdio safety:** NEVER call `print()`. `stdout` is the JSON-RPC wire. Use `logging` configured to write to `stderr`.
- **MCP SDK v2 (`mcp>=2.3.0`):** Use `from mcp.server import MCPServer` (not legacy `FastMCP`). Keep `mcp.run()` strictly under `if __name__ == "__main__":` so `mcp dev` can import `server.py` without starting a server.
- **HTTP client is `httpx2`, not `httpx`:** `mcp 2.3.0` depends on `httpx2`; `import httpx` fails in this environment. Never use `httpx` or `requests`.
- **Startup & client lifecycle:** Load and validate `Settings` and create/close the shared `httpx2.AsyncClient` inside `MCPServer`'s `lifespan` (and pass it to handlers via `Context` or explicit injection). Do **not** instantiate `Settings()` at module import time (breaks `mcp dev` and module inspection without a live token), and never construct an `httpx2.AsyncClient` inside a tool handler.
- **Tool naming & docstrings:** Tool name = Python function name, `snake_case`, `edstem_` prefix. Rename the function rather than overriding via decorator arguments. The docstring is the tool description shown to Codex — state clearly what it returns.
- **Course resolution.** `edstem_list_courses` exposes only the optional case-insensitive `query` filter on `code` and `name`. Apply the active and current-year requirements in the spec to every lookup. The course and thread tool descriptions must explain the course ID workflow.
- **Thin handlers:** `validate -> call edstem/ -> filter/rank via domain/ -> shape via formatting.py`. No inline HTTP calls or business logic inside `tools/`.
- **Async end to end:** All tool handlers and `edstem/` calls are `async`; no blocking I/O or sync HTTP calls inside async handlers.
- **Explicit errors:** Raise typed errors from `errors.py`. A bad or expired token must raise `AuthError` — never return login-page HTML and never return an empty list as success.
- **Read-only:** HTTP `GET` only. No posting, replying, voting, starring, or editing.
- **Spec integrity:** Never edit `spec/edstem-mcp-spec.md` unilaterally; propose spec changes first.
- **Dependencies:** Runtime deps go in `[project] dependencies` (`mcp[cli]`, `httpx2`, `pydantic-settings`). Dev tools go in `[dependency-groups] dev` (`ruff`, `pyright`). Commit `uv.lock`. Do not add a new runtime dependency without asking.

## Codex MCP configuration

Because Codex may invoke this server from any working directory, launch it with `uv --directory` and pass credentials via `env` (do not rely on a relative `.env` file at runtime):

```toml
[mcp_servers.edstem]
command = "uv"
args = ["--directory", "/ABSOLUTE/PATH/TO/edstem_mcp", "run", "edstem-mcp"]

[mcp_servers.edstem.env]
EDSTEM_TOKEN = "your-token-here"
EDSTEM_BASE_URL = "https://au.edstem.org/api"
EDSTEM_TIMEOUT_S = "15"
```

## Commands

- Sync environment: `uv sync`
- Add runtime dep: `uv add <pkg>`
- Add dev dep: `uv add --dev <pkg>`
- Inspect tools (requires Node.js `npx`): `uv run mcp dev src/edstem_mcp/server.py`
- Run stdio server: `uv run edstem-mcp` (or `uv run mcp run src/edstem_mcp/server.py`)
- Lint: `uv run ruff check .`
- Type-check: `uv run pyright`
- Build package: `uv build`

## Done means

- `uv sync` succeeds cleanly from a fresh clone with committed `uv.lock` and `spec/`.
- `uv run ruff check .` and `uv run pyright` pass with zero errors.
- No `print()` exists anywhere in `src/`, and `uv run edstem-mcp` speaks clean stdio.
- `uv run mcp dev src/edstem_mcp/server.py` lists all five tools with accurate parameter schemas and enums.
- `edstem_list_courses` finds IDs by course name or code for active, current-year enrolments. Verify that an archived course from the current year and an active course from a past year are both excluded. Codex reuses the user's confirmed ID within the current chat.
- Verify that Codex presents tutor-authored entries from `edstem_top_viewed_threads` with a bold heading and a **Tutor** label while preserving view-count order.
- An invalid token raises `AuthError` (never HTML or an empty success response).
- Live calls against a real course verify rankings and all unpinned staff threads as specified. The responses include the thread number, verbatim original post, and full replies. Codex presents a clearly labelled summary for each result.
