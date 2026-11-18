# Token budget — every agent of every skill reads this first

Written 2026-11-18 from measurement (Bharath: "Every action is slow like in slow motion and consuming more tokens").
Promo Engine v3's planning and SL-00 build: 251 agents re-sent 268 million tokens of context and wrote only 2.9
million. An agent sends its WHOLE context to the model on every turn, so its cost is turns × context size, and
everything it reads stays in it until it ends. 110 million were the fixed start of each turn; most of the rest was
files, logs and images read in full and then carried for dozens of turns. The cheap agent is a short one with a small
context: read little, read once, keep output out, finish or hand over.

1. **Read only what you need, once.** Find the place with `grep -n`, then read that range (`sed -n a,bp`, at most 150
   lines). Never print a whole file over 200 lines, a whole long document, a whole pom tree or a deep listing. Never
   read the same file or range twice: note what you learned instead.
2. **Command output goes to a file.** Builds, tests, validators, containers and servers run through
   `python3 ~/.claude/skills/builder/scripts/quiet.py <name> <command…>`: you see the exit code, the failure lines and
   the tail; the whole log is in `.build-logs/<name>.log` for a targeted grep.
3. **Images cost the most.** A screenshot stays in your context for every later turn. Take it at the window size
   (never full page), look at each screen once per round, and when you must judge many screens, give each to a short
   checker agent that looks and answers in two lines, so the images never enter your own context.
4. **Hand over after about 30 tool calls.** If the job is not done, save what works, write a hand-over note (done,
   next, files touched, open failures with their last error lines, what you learned that the inputs do not say) where
   your prompt says, and return `handoff`. A fresh agent carries on from the note.
5. **Answer short.** Your answer enters the orchestrator's context and stays there for the rest of the run: at most
   15 lines — the result, paths to anything long, and what is open. Details go into files.
6. **Orchestrators pass paths, not contents,** give each agent one job, and read an agent's files only when the next
   step needs them.
