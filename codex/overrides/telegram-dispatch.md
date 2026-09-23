# Dispatch project work from an authorized Telegram relay

This is the Codex worker half of the original relay workflow. A connected, authenticated
Telegram receive/reply transport is a separate dependency; Claude channel plugins do not
register a Codex transport. Do not claim that installing this skill starts a bot.

When the user explicitly requests relay operation and the transport is available:

1. Load the user's existing project alias map from
   `~/.claude/channels/telegram/projects.json`, or an explicitly configured replacement.
   Preserve aliases; do not reconstruct paths from encoded Claude history folder names.
2. Support `projects`, `use ALIAS`, `status`, and `help`. Maintain selected-project state in
   `~/.codex/bharath/telegram/dispatch-state.json`, separating sessions/chats by sender identity.
   Only the authenticated owner's messages may select a project or initiate work.
3. Verify the selected alias resolves to an existing allowlisted project. Dispatch using
   `codex exec -C PROJECT --sandbox workspace-write --output-last-message OUTPUT -`, passing
   the prompt on stdin with a subprocess argument list. Use a separate worker process so
   receiving messages remains responsive. Never interpolate a message into shell code.
4. Keep the configured sandbox and permissions. If the worker needs approval, report it to the
   owner. A sender allowlist is not justification for bypassing filesystem or command approvals.
5. Capture the final output, exit status, and timeout; report through the authorized transport,
   chunking messages to its documented limits. Cancel the worker on timeout and do not label
   partial output a completed task. Prevent overlapping workers on the same project.

If no Telegram transport is connected, explain that dependency and provide the project-worker
command for local use. Do not send messages or provision a bot merely because this skill loaded.
