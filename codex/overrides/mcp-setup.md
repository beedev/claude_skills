# Configure an MCP server for Codex

Accept a server name or local server path, optional `--scope user|project`, `--name`, and
`--remove`. Preserve existing unrelated server definitions. Read current official Codex MCP
documentation and `codex mcp --help` before changing wiring.

1. Discover the existing configured server and available connected tools. For a new server,
   inspect its own README/package metadata and official installation documentation. Do not use
   the old Claude package catalog as a guarantee that a package is maintained or even exists.
2. Resolve missing transport, executable, arguments, allowed paths, and required environment
   variable names. Read secret values only for the requested configuration; never print them
   or embed them in portable project files. Prefer environment-backed HTTP token configuration.
3. For user scope use `codex mcp add NAME -- COMMAND ARG...` for stdio or
   `codex mcp add NAME --url URL` for streamable HTTP. Check current help for auth options.
   For project scope merge a TOML `[mcp_servers.NAME]` table into `.codex/config.toml`.
   Inspect the file first, preserve other keys, and validate TOML. These are TOML definitions,
   not a JSON `mcpServers` object. Back up changed configuration.
4. An existing conflicting definition needs a concrete diff and a decision unless replacement
   was already authorized. `--remove` authorizes removing only the named server.
5. Validate through MCP initialization and tools/list, using the installed MCP client or a
   fresh Codex session. `codex mcp list` proves configuration, not a working connection.
   OAuth login may require the user; ask only at that point and explain which server needs it.
6. Report the server name, scope, verified tool capabilities, and any actual connection failure.
   Log the configuration change. Never display tokens, passwords, or full private config.
