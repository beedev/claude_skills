# Build a custom MCP server

Accept a project/API to expose, optional `--lang typescript|python`, `--out DIR`, and `--setup`.
Preserve the original analysis → tool-manifest gate → implementation → verification workflow.

1. Inspect the target project, its public interfaces, and existing authentication. Fetch current
   official MCP/SDK documentation before choosing protocol types or SDK imports. Use an analysis
   subagent for an independently useful exploration if permitted by the host.
2. Propose a small tool manifest: name, purpose, inputs, outputs, read/write behavior, and auth.
   Obtain any missing approval before implementation; prior approval for this design counts.
   Prefer task-oriented tools over exposing every internal function. Do not wrap shell evaluation.
3. Implement the server using the project's stack or selected language. Resolve configuration
   from environment, validate inputs, return documented structured results and explicit errors,
   and keep credentials out of responses and logs. TypeScript uses the current supported MCP SDK
   with schemas; Python uses its current supported SDK. Do not copy outdated SDK stubs verbatim.
4. Implement the actual requested tool behavior, not TODO placeholders. Build, exercise tools/list,
   call a representative read-only tool, and verify invalid input and missing-auth failures.
   Test mutating tools only in a fixture or explicitly authorized environment. An independent
   testing pass is useful when available. Retry a demonstrated fix once; surface remaining failure.
5. Document tool schemas, environment variable names, run commands, and a Codex TOML example:

   ```toml
   [mcp_servers.my_server]
   command = "node"
   args = ["/absolute/path/to/dist/index.js"]
   ```

   For Python, use the actual Python interpreter and server entrypoint. For HTTP, document the
   streamable HTTP URL and environment-backed authentication supported by Codex.
6. With `--setup`, continue through `$mcp-setup` using the built server's actual entrypoint.
   Otherwise deliver the working server and verification evidence. Log project changes.
