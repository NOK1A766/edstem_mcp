## EdStem MCP Server — Requirements

**Normative terms.** MUST = required and directly testable; SHOULD = expected unless a stated reason prevents it. The server is read-only: it retrieves content from EdStem and never posts, votes, stars, or edits. Every requirement below is independent and ordered as originally specified.

### 1. Authenticated read access to EdStem

**Problem.** When the agent issues a plain HTTPS request to EdStem, the request is intercepted by the login page and no content is returned.

**Requirement.** The MCP server MUST give Codex read access to EdStem course content. It MUST accept the student's personal Ed API key from `EDSTEM_TOKEN` on every supported platform and send it in the `Authorization: Bearer <token>` header. The API URL MUST default to `https://au.edstem.org/api` and allow an override through `EDSTEM_BASE_URL`. With a valid key, Codex MUST be able to read threads and their replies in full. A missing, malformed, or expired key MUST produce an explicit authentication error. Login-page HTML MUST be treated as an authentication error.

**Terminal setup.** On macOS and Windows, `uv run edstem-mcp setup` MUST read the personal API key through a hidden interactive terminal prompt and verify it with a read-only request to the configured EdStem API before saving or replacing it in the current user's credential store. Use macOS Keychain on macOS and Windows Credential Manager with local-machine persistence on Windows. Entries MUST be scoped to the configured API URL. When `EDSTEM_TOKEN` is absent on macOS or Windows, normal server startup MUST read the matching entry without prompting. An explicitly set `EDSTEM_TOKEN` takes precedence. The setup command runs separately from MCP stdio and MUST keep the key out of command arguments, project files, and logs.

**Course selection.** Every thread tool MUST take one explicit `course_id`. If the user names a course or gives its code without a known ID, Codex MUST ask the user for the ID before calling a thread tool. Codex MUST reuse the confirmed name or code and ID mapping within the current chat. The server does not persist that mapping.

**Course lookup.** `edstem_list_courses` MUST return only active enrolments whose EdStem course year matches the current calendar year in `Australia/Sydney`. A course with an unknown year cannot match. The tool accepts only an optional case-insensitive `query` substring filter on course code and name. Each matching offering includes its course ID, code, name, year, session, status, and role.

**Rolling windows.** The windowed ranking tools (requirements 2 and 3) MUST filter by thread creation time. An `N`-day window runs from `N × 24` hours before the call through the call time, inclusive. Rank matching threads by their lifetime counts for the selected metric.

### 2. Highest-viewed threads — last 7 / 14 / 30 days

The MCP tool MUST return the highest-viewed threads for a rolling window chosen from **7, 14, or 30 days**. Results MUST be ordered by view count, descending.

Each result MUST include the author's course role when EdStem provides it. When Codex presents a tutor-authored thread, it MUST bold the thread heading and include a **Tutor** label in that heading. The highlight is applied after ranking.

### 3. Highest-replied threads — last 3 / 7 / 14 days

The MCP tool MUST return the highest-replied threads for a rolling window chosen from **3, 7, or 14 days**. Results MUST be ordered by reply count, descending.

### 4. Highest likes — entire course history

The MCP tool MUST rank all visible threads in the selected course by **likes** (from EdStem's `vote_count` field), descending, with no day limit (across the entire course history).

### 5. Lecturer and tutor threads

The MCP tool MUST return all visible unpinned threads written by lecturers and tutors in the selected course, regardless of when they were created. Each returned thread MUST state the author's role (lecturer or tutor).

### 6. Thread result shape

Every thread returned by requirements 2–5 MUST include these fields.

1. **Thread number** — the thread number as EdStem displays it for the course, so the agent can cite or re-fetch that exact thread.
2. **Original content** — `original_post` contains the full plain-text value of EdStem's `document` field verbatim.
3. **Replies** — the thread's full replies, so Codex can summarize the whole discussion.
4. **Reaction counts** — the star count and the like count as separate values.

Codex MUST use the returned post and replies to write a short, clearly labelled, faithful summary when presenting each thread. Summary generation takes place in Codex after the tool call.

**Definition of done.** With a valid personal Ed API key against a real course, tools 2 and 3 rank threads correctly for their supported windows, tool 4 ranks all visible threads in the course by likes across the course history, and tool 5 returns all matching staff threads across the course history. Bad credentials, unknown courses, no matching threads, and upstream failures each produce explicit, distinguishable errors. Codex presents the original post and a clearly labelled summary for each returned thread.

### Implementation notes

- Confirm the count field names against a live response. Rank client-side when the API does not support sorting by the requested metric.
- Send only GET requests.
- Respect rate limits and follow pagination to retrieve every page needed for the selected window, or the entire course history for the likes ranking and staff tools. Retrieve all reply pages for returned threads.
