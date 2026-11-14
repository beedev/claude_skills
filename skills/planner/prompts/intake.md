# Stage 1: Figma intake (snapshot the Prototype page)

Read {{PROMPTS}}/_shared.md first.

Goal: save today's state of the Figma file `{{FILE_KEY}}`, page "Prototype" (`{{PAGE_ID}}`), as a snapshot in `{{SNAPSHOT}}/` (create the folder):
- `outline.xml`: the full get_metadata output for the page (top-level frames and every layer: id, type, name, x, y, width, height, hidden);
- `edges.json`: `{"source":"mcp","fileKey":...,"page":...,"edges":[{"from":<frame id>,"to":<frame id or "CLOSE">,"kind":"navigate|overlay|swap|close","count":n}]}` built from the prototype reactions. Skip CHANGE_TO actions (button hover/focus variants). Count duplicates.
- `manifest.json`: `{"date":"{{DATE}}","source":"mcp"|"png","frames":n,"edges":n}`.

Figma calls are scarce (the account has a View seat with a tiny monthly quota). Budget: at most 4 calls.
1. Load the tools with ToolSearch "select:mcp__plugin_figma_figma__create_session,mcp__plugin_figma_figma__get_metadata,mcp__plugin_figma_figma__use_figma". Invoke the Skill "figma:figma-use" before any use_figma call, and keep use_figma READ-ONLY.
2. create_session (fileKey, short description) → sessionId; pass it on every call.
3. get_metadata(fileKey, nodeId={{PAGE_ID}}). The result is large and saved to a file; extract the "text" fields of the JSON into outline.xml.
4. One read-only use_figma that walks `page.children`, collects each node's `reactions` (actions[] or action) and returns a compact list. Return only from/to frame ids, kind and counts, to stay under the 48 KB return limit; if it is still too big, split it into two calls by frame index.

FALLBACK. If ANY Figma call is refused ("tool call limit", rate limit, auth), do not retry. Look for PNG exports in `{{PNG_DIR}}` (files named like their frames: "P10 · Your cart · Bass Pro Shops.png").
- If PNGs are present: build outline.xml for the frames you can read. For each PNG, Read the image and write a top-level `<frame id="png:<file stem>" name="<frame name>">` with one `<text>` child per visible text line. Positions are approximate; copy the text EXACTLY. Map each PNG to an existing frame id by its name using {{PREV}}/outline.xml. Set source "png", and write no edges.json (links can't be read from images). Then say clearly which frames were covered.
- If there are no PNGs: write manifest.json with source "none" and the reason, and stop. The workflow then uses the HTML prototype ({{PROTOTYPE_DIR}}) as the current design for this run: every later stage reads the prototype, not Figma. Say so in your summary.

Return: source, frame count, edge count, the snapshot path, and any problem.
