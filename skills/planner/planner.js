export const meta = {
  name: 'planner',
  description: 'AI SDLC Planner: plan which deliverables can be made from a project\'s inputs (stops for approval in Elixa), or run an approved plan with a review, fix, review-again loop per deliverable, reporting to Elixa',
  whenToUse: 'Started by the /planner skill, never by hand: mode "plan" (plan and stop), "run" (execute the plan approved in Elixa) or "review" (re-run review loops).',
  phases: [
    { title: 'Plan', detail: 'inventory inputs; decide produce / reuse / skip / blocked per deliverable; review the plan' },
    { title: 'Execute', detail: 'each approved deliverable as soon as its prerequisites finish, each followed by its review loop' },
    { title: 'Finish', detail: 'run record, Start here page, register and documents to Elixa' },
  ],
}

// Ported from bp_promo .claude/workflows/promo-refresh.js (2026-11-14). What changed, and why:
// - project-agnostic: the project root, the skill folder and the project profile (.elixa/planner.json) are args;
// - Elixa is the record: the /planner session creates the Elixa run and saves the plan; inside this workflow each
//   producing agent reports its own start and end over MCP (a workflow script cannot call tools itself), says in
//   its structured answer whether it did, and a small reporter agent covers any report it missed. Elixa also
//   refuses a deliverable that was not approved, so the gate does not depend on this script;
// - publishing is Elixa: `register` and `pack` are deterministic steps whose results are uploaded.
// args: { mode: 'plan'|'run'|'review', root, skillDir, runId (YYYY-MM-DD[-n], from Elixa), plannerRunId,
//         profile: { projectName, paths: {prototype, dataModel, customerExcel, architectureDoc, runs, state}, figma: {fileKey, pageId} },
//         request: {...CONTRACT request.json fields}, maxRounds?, egm?, only?, mcpServer? (default 'codeloom'), approvedBy?,
//         answers? (run: codeloom_planner_get_run's `answers`), documentFixes? (run: get_decisions' document_fixes) }
// args may arrive as a JSON string (the Workflow tool sometimes passes it so; the simple-rag setup run 2026-12-01
// failed at once with "runId undefined"), so read either form
const A = (typeof args === 'string' ? JSON.parse(args) : args) || {}
const MODE = A.mode || 'plan'
const RUN = A.runId
if (!RUN || !/^\d{4}-\d{2}-\d{2}(-\d+)?$/.test(RUN)) throw new Error("args.runId must be the Elixa run key, YYYY-MM-DD[-n]")
if (!A.root || !A.skillDir) throw new Error('args.root (the project folder) and args.skillDir are required')
const ROOT = A.root
const SKILL = A.skillDir
const PROFILE = A.profile || {}
const P = PROFILE.paths || {}
const RUNS = P.runs || '.elixa/planner/runs'
const STATE = P.state || '.elixa/planner/state.json'
const RUN_DIR = `${RUNS}/${RUN}`
const SNAPSHOT = `tools/pipeline/snapshots/${RUN}`
const REPORTS = `docs/reports/${RUN}`        // the run's own index (README.md)
const ROLE_REPORTS = 'docs/reports'         // role reports: one stable folder per role, made on demand (2026-11-16)
const MAX_ROUNDS = A.maxRounds || 3
const PRID = A.plannerRunId || ''
const MCP = A.mcpServer || 'codeloom'
const R = A.request || {}
const TEAM_ARG = A.team || null
const RI = R.inputs || {}
const FIGMA = PROFILE.figma || {}

// Deliverables being redone and why (request.redo = {id: "what is wrong"}). The reasons go to the producer AND to
// the reviewer's first round as issues to verify, so "fixed" is checked by a reviewer, not claimed by the producer.
const REDO = R.redo || {}
// People's answers to this run's plan questions (Elixa todo 5c item 21). /planner run passes codeloom_planner_get_run's
// `answers` as args.answers. Until 2026-11-28 the skill put them into request.notes, which this script never hands to
// a run's agents: they read request.notes from request.json, written before the plan raised the question. Run
// 2026-11-28-3 of the CRM App had the "channels" question answered (option 1) and its data-model agent, told by the
// plan-time redo reason to "raise it as a question", wrote Q-020 instead. Every agent of a run now gets them, and
// they win over a redo reason or an issue written before the answer.
const ANSWERS = [].concat(A.answers || []).filter(a => a && a.question && a.answer)
const DECIDED = ANSWERS.length
  ? `\nPEOPLE'S ANSWERS to this run's questions, given in Elixa after the plan was written. They are decisions: apply ` +
    `them as answered, cite them as "answered in Elixa: <question>", and never raise them as an open question again. ` +
    `They win over any REDO reason, issue or document text written before them that says to leave the point open or ` +
    `to raise it as a question: ${JSON.stringify(ANSWERS.map(a => ({ question: a.question, answer: a.answer })))}\n`
  : ''
// Board rows that fix a planning document (todo 5c items 17 and 21), from args.documentFixes: [{key, docs}]. Each is
// handed to the deliverables whose REDO reason names its key; each such deliverable says per key whether it fixed it,
// and the run reports the verdict to Elixa, which closes a row only when the run reports it fixed.
const fixOutcome = new Map()     // "<deliverable>|<row key>" -> {key, fixed, why}: the producer's, then a fixer's
const DOC_FIXES = [].concat(A.documentFixes || []).filter(f => f && f.key)
const fixKeysOf = (id) => (id && REDO[id])
  ? DOC_FIXES.map(f => String(f.key)).filter(k => String(REDO[id]).split(/[^A-Za-z0-9-]+/).includes(k)) : []
const askFixes = (id) => fixKeysOf(id).length
  ? `\nDOCUMENT FIXES: the board rows ${fixKeysOf(id).join(', ')} are handed to you. Return "documentFixes" with one ` +
    `entry per row: {key, fixed: true|false, why}. fixed true only when the documents now say what the row asks; ` +
    `false when you could not (why = what is missing, e.g. "the documents do not define it; raised as Q-020"). A row ` +
    `you mark fixed is closed in Elixa; one marked not fixed stays open with your why.\n`
  : ''
const REQUEST = {
  contract: 2, runId: RUN, approve: MODE === 'run', notes: R.notes || '', redo: REDO,
  inputs: {
    reqSource: RI.reqSource || '', dataModel: RI.dataModel || '',
    archConstraints: [].concat(RI.archConstraints || []), designDocs: [].concat(RI.designDocs || []),
    nfrs: RI.nfrs || '', pngDir: RI.pngDir || `tools/pipeline/png/${RUN}`, skipFigma: Boolean(RI.skipFigma),
    designSystem: RI.designSystem || '', prototypeGenerated: Boolean(RI.prototypeGenerated),
    dataModelGenerated: Boolean(RI.dataModelGenerated), architectureGenerated: Boolean(RI.architectureGenerated),
    autoApprove: [].concat(RI.autoApprove || []),
    reqDocs: [].concat(RI.reqDocs || []),
    scopeDocs: [].concat(RI.scopeDocs || []), refDocs: [].concat(RI.refDocs || []),
    figma: { fileKey: FIGMA.fileKey || '', pageId: FIGMA.pageId || '' },
  },
  want: [].concat(R.want || []), skip: [].concat(R.skip || []),
  team: TEAM_ARG ? { version: TEAM_ARG.version, not_chosen: TEAM_ARG.not_chosen || {}, owner_of: TEAM_ARG.owner_of || {} } : null,
  select: { phases: [].concat((R.select || {}).phases || []), deliverables: [].concat((R.select || {}).deliverables || []),
    stage: (R.select || {}).stage || '' },
}

// Every agent follows the session's model: Elixa starts the planner session on the project's planner model (How Elixa
// runs; default Opus, Bharath 2026-12-12; ELIXA_MODEL_PLANNER on the machine). A run started by hand uses the
// person's own /model. History: on 2026-11-14 ~100 agents inherited a default model and used up the 5-hour allowance,
// so Sonnet was forced here; the choice is now a setting, not a constant.
// Every agent gets the token budget first (2026-11-18: 251 agents re-sent 268M tokens to write 2.9M).
const BUDGET = 'TOKEN BUDGET (every turn re-sends your whole context; ~/.claude/commands/shared/token-budget.md): grep then read at most 150 lines, never a whole file over 200 lines, never the same thing twice; run builds, tests, validators and servers through `python3 ~/.claude/skills/builder/scripts/quiet.py <name> <command…>`; look at each screenshot once; after about 30 tool calls save your work, write a hand-over note and return `handoff`; answer in at most 15 lines, details in files.'
const ag = (prompt, opts) => agent(`${BUDGET}\n\n${prompt}`, { ...(opts || {}) })

const fill = (vars) => Object.entries(vars).map(([k, v]) => `{{${k}}} = ${v}`).join('\n')
const BASE = {
  DATE: RUN, RUN_ID: RUN, SNAPSHOT, REPORTS, ROLE_REPORTS, ROOT, SKILL, PROMPTS: `${SKILL}/prompts`, SCRIPTS: `${SKILL}/scripts`,
  CATALOG: `${SKILL}/catalog.json`, RUNS, STATE, MCP,
  PROJECT_NAME: PROFILE.projectName || 'the project', PROTOTYPE_DIR: P.prototype || 'prototype/',
  DATA_MODEL: P.dataModel || '(no default data model)', CUSTOMER_EXCEL: P.customerExcel || '(no customer Excel)',
  ARCHITECTURE_DOC: P.architectureDoc || '(no default architecture document)',
  FILE_KEY: REQUEST.inputs.figma.fileKey, PAGE_ID: REQUEST.inputs.figma.pageId, PNG_DIR: REQUEST.inputs.pngDir,
}
const tool = (name) => `mcp__${MCP}__codeloom_planner_${name}`

// A stage's own progress: the CONTRACT file (kept, it sits next to the work in git) and Elixa.
const progress = (id, event) =>
  `\nPROGRESS: (1) append one JSON line to ${RUN_DIR}/progress.jsonl (create the folder if needed): ` +
  `{"t": <the time>, "deliverable": "${id}", "event": "${event}", ...} (CONTRACT section 5). Take "t" from the clock: ` +
  `run \`date +%Y-%m-%dT%H:%M:%S%z\` and copy its output; never write a time yourself (typed times came out rounded, ` +
  `in another zone or in the future).` +
  (PRID && id !== '_run' ? ` (2) Report the same to Elixa: load the tool with ToolSearch "select:${tool('event')}" and call it with ` +
    `{"planner_run_id": "${PRID}", "deliverable_id": "${id}", "event": "${event}", "payload": {...the same extra fields}}.` +
    (event === 'started' ? ' If its answer has "stop": true, a person asked the run to stop: do NO work and return summary "stopped by a person", stopped true.' : '') +
    ' Set "reported": true in your answer only if Elixa answered without an error.' : '')
// The team (2026-11-17, Elixa docs/planner/TEAM-AND-PERSONAS-DESIGN.md): args.team is Elixa's
// codeloom_planner_get_team answer. Every stage is done by its owner wearing the owner's JD; its reviewer wears the
// same JD as the senior peer; roles the document is handed to review it too; the Product Owner settles what the team
// leaves open, only with a citation. Without args.team (an older project), stages run as before.
const TEAM = A.team || null
const JDS = (TEAM && TEAM.jds) || {}
const OWNER = (TEAM && TEAM.owner_of) || {}
const HANDOFF = (TEAM && TEAM.handoff_reviewers) || {}
const TITLE = { 'product-owner': 'Product Owner', ba: 'BA', architect: 'Architect', 'data-modeller': 'Data Modeller',
  qa: 'QA', 'ux-designer': 'UX Designer', dev: 'Developer', devops: 'DevOps Engineer' }
// `writes`: the deliverable id when this agent writes its documents (it then adds the "Written by" line).
const hat = (role, as, writes) => (role && JDS[role])
  ? `YOUR JOB DESCRIPTION (${as || 'wear this hat for all of this work'}): ${JDS[role]}\n` +
    (writes ? `Every document you write for this starts with the line "Written by: ${TITLE[role] || role} (team v${TEAM.version}) · ` +
      `Reviewed by: ${[TITLE[role] || role, ...((HANDOFF[writes] || []).map(r => TITLE[r] || r))].join(', ')}".\n` : '') + '\n'
  : ''
const stage = (file, vars, id, event) =>
  (id ? hat(OWNER[id], '', id) : '') +
  `Read and follow ${SKILL}/prompts/${file} exactly. The project root is ${ROOT}: every relative path is relative to it. ` +
  `Fill its placeholders with:\n${fill({ ...BASE, ...vars })}` + DECIDED + (id ? progress(id, event || 'started') : '')
const PO_ON = Boolean(JDS['product-owner'])
const PO_DECIDE = { type: 'object', properties: { items: { type: 'array', items: { type: 'object', properties: {
  ref: { type: 'string' }, decision: { type: 'string', enum: ['decide', 'accept', 'escalate'] }, answer: { type: 'string' },
  citation: { type: 'string' }, why: { type: 'string' } }, required: ['ref', 'decision'] } } }, required: ['items'] }
// The Product Owner settles what the documents answer; the rest goes to the person with a recommendation.
async function productOwner(items, label) {
  if (!PO_ON || !items.length) return new Map()
  const r = await ag(hat('product-owner', 'you decide for the team') +
    `Read and follow ${SKILL}/prompts/po-decide.md exactly. The project root is ${ROOT}. ` +
    `Fill its placeholders with:\n${fill({ ...BASE, ITEMS: JSON.stringify(items) })}`,
    { label: `product-owner:${label}`, phase: MODE === 'plan' ? 'Plan' : 'Execute', schema: PO_DECIDE })
  const out = new Map()
  for (const d of ((r && r.items) || [])) if (d && d.ref) out.set(String(d.ref), d)
  return out
}

const SUMMARY = { type: 'object', properties: { summary: { type: 'string' }, problems: { type: 'array', items: { type: 'string' } },
  reported: { type: 'boolean' }, stopped: { type: 'boolean' },
  documentFixes: { type: 'array', items: { type: 'object', properties: { key: { type: 'string' }, fixed: { type: 'boolean' },
    why: { type: 'string' } }, required: ['key', 'fixed'] } } }, required: ['summary'] }
const ISSUE = { type: 'object', properties: {
  key: { type: 'string' }, severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' },
  location: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' },
  impact: { type: 'string' } },
  required: ['key', 'severity', 'problem', 'fix'] }
const REVIEW = { type: 'object', properties: {
  pass: { type: 'boolean' }, previousFixed: { type: 'array', items: { type: 'string' } },
  issues: { type: 'array', items: ISSUE }, summary: { type: 'string' } }, required: ['pass', 'issues', 'summary'] }
const QUESTION = { type: 'object', properties: {
  question: { type: 'string' }, context: { type: 'string' },
  options: { type: 'array', items: { type: 'object', properties: { label: { type: 'string' }, consequence: { type: 'string' } }, required: ['label', 'consequence'] } },
  recommendation: { type: 'string' }, ifUnanswered: { type: 'string' }, affects: { type: 'array', items: { type: 'string' } } },
  required: ['question', 'context', 'options', 'recommendation', 'ifUnanswered'] }
const PLAN = { type: 'object', properties: {
  summary: { type: 'string' }, questions: { type: 'array', items: QUESTION },
  stale: { type: 'boolean' }, problem: { type: 'string' },
  deliverables: { type: 'array', items: { type: 'object', properties: {
    id: { type: 'string' }, decision: { type: 'string', enum: ['produce', 'reuse', 'skip', 'blocked'] },
    after: { type: 'array', items: { type: 'string' } }, prompt: { type: 'string' }, review: { type: ['string', 'null'] },
    reason: { type: 'string' }, awaitsApproval: { type: 'array', items: { type: 'string' } } },
    required: ['id', 'decision', 'after', 'prompt', 'review'] } } },
  required: ['summary', 'deliverables'] }
const ACK = { type: 'object', properties: { ok: { type: 'boolean' }, answer: { type: 'string' } }, required: ['ok'] }

// A tiny agent whose only job is one MCP call the script decided on (Sonnet like every agent, low effort).
const report = (name, payload, label) => !PRID ? Promise.resolve(null) : ag(
  `Load the tool with ToolSearch "select:${tool(name)}" and call it once with exactly these arguments: ` +
  `${JSON.stringify({ planner_run_id: PRID, ...payload })}. Return ok = (the answer has no "error" field) and answer = the answer as JSON text.`,
  { label: `elixa:${name}${label ? ':' + label : ''}`, phase: MODE === 'plan' ? 'Plan' : 'Execute', schema: ACK, effort: 'low' })

// ---------- the review -> fix -> review-again loop ----------
// Round 1, the full review: our reviewer + the handed-to roles + the EGM lenses review in parallel (fresh agents,
// never the producer or a previous reviewer); a separate fixer fixes the merged blockers and majors.
// Rounds 2 and 3, the fix check (todo 5c item 10, Bharath 2026-11-24: "I dont want it diluted"): ONE fresh reviewer,
// the owner's senior peer, checks only the issues the fixer was given (fixed, disputed or not fixed) and what those
// fixes changed, plus the target's scripted checks. Evidence from the v3 run: round 1 found 22 majors in 13 of 18
// documents; rounds 2 and 3, each a full panel again, found 1 new major in total. The first review keeps its full
// strength; only the re-review of fixes becomes a check. `fullRecheck: true` in the args brings back the full panel
// in every round. Stops when no blocker/major is left, or after MAX_ROUNDS; whatever is left is reported, never dropped.
const USE_EGM = A.egm !== false
const FULL_RECHECK = A.fullRecheck === true
function egmLenses(target) {
  if (target === 'prototype' || target === 'prototype-generated') return ['codebase-details', 'comprehension']
  if (target === 'data-model-generated') return ['design', 'codebase-details', 'comprehension']
  if (target === 'architecture-generated') return ['design', 'zoom-out', 'implementation-readiness']
  if (target === 'planner') return ['zoom-out', 'implementation-readiness']
  // a presentation for people who were not in the room: the naive reader, the simplicity lens, the design critic
  if (target === 'deliverable:architecture-overview' || target === 'deliverable:architecture-deck') return ['comprehension', 'zoom-out', 'design']
  if (/architecture-review|api-contracts|threat-model|feature-designs|risks|report:architect/.test(target)) return ['design', 'zoom-out', 'implementation-readiness']
  if (/delivery-plan|acceptance-tests|design-spec|nfr-baseline|demo-script/.test(target)) return ['implementation-readiness', 'comprehension', 'zoom-out']
  return ['comprehension', 'structural', 'style']
}
const egmPrompt = (target, lens, round, previous) =>
  `Review target "${target}" of the ${BASE.PROJECT_NAME} pipeline (project ${ROOT}), round ${round}, with your ${lens} lens only. ` +
  `What the target is and which files it covers: ${SKILL}/prompts/review-targets.md, section for "${target.split(':')[0]}" (and its <name>/<id>); ` +
  `relative paths there are relative to ${ROOT}, and {{RUNS}} there means ${RUNS}. ` +
  `The audience reads English as a second language and expects plain, detailed, first-principles writing (${SKILL}/prompts/_shared.md). ` +
  (previous.length ? `Issues from the previous round, now claimed fixed (confirm or re-raise): ${JSON.stringify(previous)}. ` : '') +
  `Report only actionable issues with evidence (file + location), each with a severity: blocker (a reader would be misled or couldn't act), major (an important gap or confusion), minor (polish). ` +
  `Give each a stable key starting "egm-${lens}:", and an "impact": why it matters to the person who reads the document, in plain words. pass = no blocker or major.`

const redoIssues = (id) => (id && REDO[id]) ? [{ key: `redo:${id}`, severity: 'major', problem: String(REDO[id]),
  fix: 'This deliverable is being redone to fix exactly this; verify it is fixed in the files.' }] : []

// The blind walk of a generated prototype (prompts/blind-walk.md; Elixa docs/elixa/PROTOTYPE-REVIEW-DESIGN-2026-12-09.md).
// Blind by construction, not by instruction: on 2026-12-09 a reviewer told to walk "before reading DESIGN-BRIEF.md"
// read it first and re-ran the generator's own walk script. One agent copies only the prototype's own files and the
// personas and scenarios into a folder outside the project; the walker is told that folder and never the project.
async function blindWalk(round, phaseTitle) {
  const packed = await ag(`Run exactly: python3 ${SKILL}/scripts/blind_walk_pack.py ${ROOT}\n` +
    `It prints one folder path, or a line starting FAIL. Return ok=true and answer=<the folder path>, or ok=false and ` +
    `answer=<the FAIL line>. Do nothing else.`, { label: `blind-walk-pack#${round}`, phase: phaseTitle, schema: ACK })
  if (!packed || !packed.ok || !packed.answer) {
    return { pass: false, summary: 'blind walk could not start', issues: [{ key: 'blind-walk:pack', severity: 'major',
      file: 'prototype-generated/', location: 'PERSONAS.md, SCENARIOS.md, index.html',
      problem: `The blind walk could not be set up: ${(packed && packed.answer) || 'the pack step failed'}`,
      evidence: 'scripts/blind_walk_pack.py', fix: 'Make sure PERSONAS.md, SCENARIOS.md and index.html exist in prototype-generated/.' }] }
  }
  const folder = String(packed.answer).trim()
  return ag(`Read and follow ${SKILL}/prompts/blind-walk.md exactly. Fill its placeholders with:\n` +
    fill({ FOLDER: folder, SCRIPTS: `${SKILL}/scripts` }) +
    `\nInclude "round": ${round} and your blocker/major/minor counts in the summary.`,
    { label: `blind-walk:prototype-generated#${round}`, phase: phaseTitle, schema: REVIEW })
}

async function reviewLoop(target, phaseTitle, id) {
  let previous = redoIssues(id)
  let fixAnswer = ''
  const history = []
  const lenses = USE_EGM ? egmLenses(target) : []
  let result = null
  // a diagram that does not parse shows "Syntax error" in Elixa, and reads fine as text (2026-11-27): a script checks
  const diagramCheck = ` First run: cd ${ROOT} && python3 ${SKILL}/scripts/diagram_check.py <every Markdown file or folder of ${target}>. ` +
    `Each FAIL line is a blocker issue, key "diagram:<file>:<line>", fix = the parser's message and the cause it names; ` +
    `CANNOT CHECK is a major issue saying so (never treat it as a pass).` +
    // Elixa reads a slice's stories only from its "- **Stories:**" line; a plan that said "Every story above"
    // left all 30 board rows in no slice (CRM App, 2026-11-28): a script reads the plan the way Elixa does
    (/delivery-plan/.test(target) ? ` Then run: cd ${ROOT} && python3 ${SKILL}/scripts/plan_check.py. ` +
      `Each FAIL line is a blocker issue, key "plan-slices:<the story or slice it names>", fix = the line it ` +
      `prints about the "- **Stories:**" line; CANNOT CHECK is a major issue saying so (never treat it as a pass).` : '') +
    // the prompt named no layout for the cases until 2026-11-30: four projects wrote four, and Elixa read only
    // bp_promo's, so the CRM App's 249 cases imported as 0 with no warning: a script reads them the way Elixa does
    (/acceptance-tests/.test(target) ? ` Then run: cd ${ROOT} && python3 ${SKILL}/scripts/acceptance_check.py. ` +
      `Each FAIL line is a blocker issue, key "acceptance-cases:<the story or case it names>", fix = the layout ` +
      `line it prints; CANNOT CHECK is a major issue saying so (never treat it as a pass).` : '')
  for (let round = 1; round <= MAX_ROUNDS && !result; round++) {
    const check = round > 1 && !FULL_RECHECK
    const reviewPrompt = (role, as) => hat(role, as) +
      `Read and follow ${SKILL}/prompts/review.md exactly. The project root is ${ROOT}: every relative path is relative to it. ` +
      `Fill its placeholders with:\n${fill({ ...BASE, TARGET: target, ROUND: round, MAX_ROUNDS, PREVIOUS_ISSUES: JSON.stringify(previous) })}` + DECIDED
    const checkPrompt = () => hat(id && OWNER[id], 'you are the senior peer checking a colleague\'s fixes; you did not write them') +
      `Read and follow ${SKILL}/prompts/fix-check.md exactly. The project root is ${ROOT}: every relative path is relative to it. ` +
      `Fill its placeholders with:\n${fill({ ...BASE, TARGET: target, ROUND: round, MAX_ROUNDS,
        PREVIOUS_ISSUES: JSON.stringify(previous), FIX_ANSWER: JSON.stringify(fixAnswer || 'the fixer gave no answer') })}` + DECIDED
    const reviewers = check
      ? [() => ag(checkPrompt() + diagramCheck +
          (id ? progress(id, 'review') + ` Include "round": ${round} and your blocker/major/minor counts.` : ''),
          { label: `check:${target}#${round}`, phase: phaseTitle, schema: REVIEW })]
      : [
      () => ag(reviewPrompt(id && OWNER[id], 'you are the senior peer reviewing a colleague\'s work; you did not write it') +
        diagramCheck +
        (id ? progress(id, 'review') + ` Include "round": ${round} and your blocker/major/minor counts.` : ''),
        { label: `review:${target}#${round}`, phase: phaseTitle, schema: REVIEW }),
      ...((id && HANDOFF[id]) || []).filter(r => JDS[r]).map(r => () => ag(
        reviewPrompt(r, `this document is handed to you as the ${TITLE[r] || r}: review it for what you need from it`) +
        ` Give each issue a key starting "${r}:".`,
        { label: `review-${r}:${target}#${round}`, phase: phaseTitle, schema: REVIEW })),
      ...lenses.map(lens => () => ag(egmPrompt(target, lens, round, previous.filter(i => String(i.key).startsWith(`egm-${lens}:`))),
        { label: `egm-${lens}:${target}#${round}`, phase: phaseTitle, schema: REVIEW, agentType: `egm:egm-${lens}` })),
      ...(target === 'prototype-generated' ? [() => blindWalk(round, phaseTitle)] : []),
    ]
    const reviews = (await parallel(reviewers)).filter(Boolean)
    if (!reviews.length) { history.push({ round, error: 'all reviewers failed' }); result = { target, converged: false, rounds: round, history, open: [] }; break }
    const issues = reviews.flatMap(r => r.issues || [])
    const serious = issues.filter(i => i.severity !== 'minor')
    history.push({ round, kind: check ? 'fix-check' : 'full', reviewers: reviews.length,
      blockers: serious.filter(i => i.severity === 'blocker').length,
      majors: serious.filter(i => i.severity === 'major').length, minors: issues.length - serious.length })
    log(`${target} ${check ? 'fix check' : 'review'} ${round} (${reviews.length} reviewer${reviews.length > 1 ? 's' : ''}` +
      `${!check && lenses.length ? ': ours + EGM ' + lenses.join(', ') : ''}): ` +
      `${serious.length} blocker/major, ${issues.length - serious.length} minor`)
    if (serious.length === 0) { result = { target, converged: true, rounds: round, history, open: [] }; break }
    if (round === MAX_ROUNDS) {
      log(`${target}: NOT converged after ${MAX_ROUNDS} rounds; ${serious.length} issue(s) left for a person`)
      result = { target, converged: false, rounds: round, history, open: serious }
      break
    }
    const fixed = await ag(stage('fix.md', { TARGET: target, ROUND: round, ISSUES: JSON.stringify(serious) }, id, 'fix') +
      (askFixes(id) ? askFixes(id) + 'Return documentFixes only for rows whose outcome your fixes changed.\n' : ''),
      { label: `fix:${target}#${round}`, phase: phaseTitle, schema: SUMMARY })
    for (const f of ((fixed && fixed.documentFixes) || [])) if (f && f.key) fixOutcome.set(`${id}|${f.key}`, f)
    fixAnswer = fixed ? [fixed.summary, ...(fixed.problems || [])].filter(Boolean).join(' | ') : ''
    previous = serious
  }
  result = result || { target, converged: false, rounds: 0, history, open: [] }
  // The Product Owner settles what the loop left open where the documents answer it (accept, with a citation);
  // the rest stays open for the person, with the Product Owner's recommendation.
  if (result.open.length) {
    const po = await productOwner(result.open.map(i => ({ ref: i.key, kind: 'review issue', target, severity: i.severity,
      problem: i.problem, fix: i.fix })), target)
    result.open = result.open.map(i => {
      const d = po.get(String(i.key))
      if (!d) return i
      return d.decision === 'accept' && d.citation && !String(i.key).startsWith('compliance-')
        ? { ...i, po: { decision: 'accept', note: d.answer || '', citation: d.citation } }
        : { ...i, fix: `${i.fix || ''}${d.answer ? ` | Product Owner recommends: ${d.answer}${d.why ? ' (' + d.why + ')' : ''}` : ''}` }
    })
    const settled = result.open.filter(i => i.po).length
    if (settled) log(`${target}: the Product Owner settled ${settled} of ${result.open.length} open issue(s), with citations`)
  }
  // Elixa keeps what a loop left open, so a person can decide it; an empty list marks earlier ones fixed.
  if (id) await report('save_issues', { target, deliverable_id: id, round: result.rounds, issues: result.open }, id)
  return result
}

// ---------- review: re-run review loop(s) on the current files ----------
// Uploads to Elixa are done by scripts/elixa_upload.py, never by an agent reading a file and pasting it
// (lesson L1: that dropped every file above ~130 KB and shortened others). The agent only runs the command
// and passes its one-line JSON answer back; the script verifies every checksum Elixa stored.
const UPLOAD = `cd ${ROOT} && python3 ${SKILL}/scripts/elixa_upload.py`
const runCommands = (cmds, label, phaseName, extra) => ag(
  `In ${ROOT}, run exactly these commands, in order, and nothing else:\n` + cmds.map((c, i) => `${i + 1}. ${c}`).join('\n') +
  `\nThe last one prints one JSON line. Return ok = that JSON's "ok", and answer = the JSON line unchanged. ` +
  `Do not read, copy or upload any file yourself, and do not edit anything.` + (extra || ''),
  { label, phase: phaseName, schema: ACK, effort: 'low' })

if (MODE === 'review') {
  const targets = [].concat(A.only || [])
  phase('Execute')
  const results = await parallel(targets.map(t => () => reviewLoop(t, 'Execute')))
  // a review may rebuild register.json (trace, analysis:*); Elixa builds the board from the register it last
  // received, so send it when it changed (Elixa tasks/todo.md 5e item 5). Unchanged: the script says so, sends nothing.
  let register = null, outputs = null
  if (PRID) {
    const r = await runCommands([`${UPLOAD} register --if-changed --run ${PRID} docs/requirements/register.json`],
      'register', 'Execute')
    register = r ? (r.ok ? r.answer : 'FAILED: ' + r.answer) : 'agent failed'
    log(`Register after the review: ${register}`)
    // the documents the review fixed go to Elixa too (CRM rerun 5, 14 Dec): the builder reads them from Elixa
    // (story packs: PlannerOutput), never from disk, so a fix that stays on disk never reaches the build.
    // `deliverables`: the plan's deliverables whose review target was reviewed; a "deliverable:<id>" target names its own.
    const ids = [...new Set([].concat(A.deliverables || [],
      targets.filter(t => /^deliverable:/.test(t)).map(t => t.slice('deliverable:'.length))))].filter(Boolean)
    if (ids.length) {
      const o = await runCommands([`${UPLOAD} outputs --run ${PRID} --deliverables ${ids.join(',')} --catalog --run-key ${RUN}`],
        'elixa:outputs:review', 'Execute')
      outputs = o ? (o.ok ? o.answer : 'FAILED: ' + o.answer) : 'agent failed'
      log(`Documents after the review (${ids.join(', ')}): ${outputs}`)
    } else log('No deliverable named for the reviewed target(s): nothing uploaded besides the register')
  }
  return { mode: 'review', results, register, outputs }
}

// ---------- plan: inventory, decide, review the plan, and stop ----------
if (MODE === 'plan') {
  phase('Plan')
  const plan = await ag(stage('planner.md', { REQUEST_JSON: JSON.stringify(REQUEST),
    PROFILE_JSON: JSON.stringify(PROFILE) }) + progress('_run', 'started'), { label: 'planner', phase: 'Plan', schema: PLAN })
  if (!plan) return { mode: 'plan', stopped: 'planner-failed', runId: RUN }
  const planReview = await reviewLoop('planner', 'Plan')
  const po = await productOwner((plan.questions || []).map((q, i) => ({ ref: String(i), kind: 'question', ...q })), 'plan')
  plan.questions = (plan.questions || []).map((q, i) => {
    const d = po.get(String(i))
    if (!d) return q
    return d.decision === 'decide' && d.citation
      ? { ...q, po: { decision: 'decide', answer: d.answer || '', citation: d.citation } }
      : { ...q, recommendation: `${d.answer ? 'Product Owner: ' + d.answer + (d.why ? ' (' + d.why + ')' : '') + ' | ' : ''}${q.recommendation || ''}`,
          // an escalation travels to Elixa as one, so no default answers it (Elixa ONE-LANE-DESIGN-2026-12-13)
          ...(d.decision === 'escalate' ? { po: { decision: 'escalate', answer: d.answer || '', why: d.why || '' } } : {}) }
  })
  if (po.size) log(`Product Owner: ${plan.questions.filter(q => q.po).length} of ${plan.questions.length} question(s) decided with a citation; the rest go to the person`)
  const counts = {}
  plan.deliverables.forEach(d => { counts[d.decision] = (counts[d.decision] || 0) + 1 })
  log(`Plan: ${plan.summary}`)
  log(`Decisions: ${JSON.stringify(counts)} · questions: ${(plan.questions || []).length}`)
  return { mode: 'plan', runId: RUN, plan: `${RUN_DIR}/plan.json`, planMd: `${RUN_DIR}/plan.md`, inputs: `${RUN_DIR}/inputs.json`,
    counts, questions: plan.questions || [], planReview: { converged: planReview.converged, rounds: planReview.rounds, open: planReview.open } }
}

// ---------- run: load the approved plan, refuse a stale one ----------
phase('Plan')
// Resuming a run that stopped part-way (usage limit, crash): deliverables Elixa already shows as done are kept, not
// redone; what comes after them proceeds as usual. Passed by /planner run as args.alreadyDone, with what Elixa
// recorded about each (args.alreadyDoneInfo: {id: {converged, rounds, open_issues}}). A kept deliverable keeps its
// review result and is uploaded again (lesson L5: the 2026-11-14-3 report missed a kept, unconverged review, and a
// kept deliverable's documents never reached Elixa).
const ALREADY_DONE = new Set([].concat(A.alreadyDone || []))
const DONE_INFO = A.alreadyDoneInfo || {}
// A resumed run changed some of its own inputs before it stopped (run 2026-11-17-5 of v2: its traceability step
// rewrote docs/analysis/traceability-and-gaps.md, and the resume called its own work "stale"). Those changes are
// this run's, not the world's: they never make it stale. Any other change still does.
const OWN_WORK = ALREADY_DONE.size
  ? ` This run is being RESUMED: ${[...ALREADY_DONE].join(', ')} were already made by it. A changed fingerprint on a ref that is one of THEIR outputs (the "outputs" of those ids in ${SKILL}/catalog.json, <runId> = ${RUN}) is this run's own work, not a changed input: it does not make the plan stale. List those refs under problem only as "own work: <refs>" and do NOT set stale for them; any other changed ref is stale as usual.`
  : ''
const loaded = await ag(
  `Load the approved plan for run ${RUN} (project ${ROOT}). Read ${RUN_DIR}/plan.json and ${RUN_DIR}/inputs.json. ` +
  `Recompute every input fingerprint listed in inputs.json, including each input's extraRefs, with \`python3 ${SKILL}/scripts/fingerprint.py <ref>\` run in ${ROOT} (the same script the planner used), and recompute inputsFingerprint with \`python3 ${SKILL}/scripts/fingerprint.py --combine <all of them>\`. If any differs, return stale: true and say which in problem (the inputs changed since the plan; it must be planned again).${OWN_WORK} ` +
  `Otherwise set "approved": true, "approvedBy": "${A.approvedBy || ''}" and "approvedAt": <now ISO> in plan.json (approval itself happened in Elixa), ` +
  `and return its summary, questions and deliverables (id, decision, after, prompt, review, reason, awaitsApproval) exactly as saved.` + progress('_run', 'started'),
  { label: 'load-approved-plan', phase: 'Plan', schema: PLAN })
// `stale` is the signal; `problem` is the loader's free text (2026-11-17: v3's resume stopped twice on the note "all
// fingerprints match"). The run stops only when the plan is stale or could not be loaded (no deliverables).
if (loaded && !loaded.stale && loaded.problem) {
  log(`Plan loaded; the loader noted: ${loaded.problem}`)
  loaded.problem = ''
}
if (!loaded || loaded.stale || !Array.isArray(loaded.deliverables) || !loaded.deliverables.length) {
  const why = !loaded || !Array.isArray(loaded.deliverables) || !loaded.deliverables.length ? 'could not load the plan'
    : (loaded.problem || 'the inputs changed since the plan was made')
  log(`Stopped: ${why}`)
  return { mode: 'run', stopped: loaded && loaded.stale ? 'stale' : 'plan-not-loaded', runId: RUN, detail: why }
}

phase('Execute')
// The review target never depends on an agent's copy of plan.json: run 2026-11-16-6 (v2) lost data-model-generate's
// `review` in the loader's answer, so its review loop never ran and it reported itself clean. The catalog's targets come
// in as args.catalogReviews (SKILL.md, /planner run step 3) and fill any target the copy dropped.
const CATALOG_REVIEWS = A.catalogReviews || {}
const nodes = new Map(loaded.deliverables.filter(d => d.decision === 'produce')
  .map(d => [d.id, { ...d, review: d.review || CATALOG_REVIEWS[d.id] || null }]))
for (const [id, n] of nodes) if (!n.review && CATALOG_REVIEWS[id] === undefined) log(`${id}: no review target in the plan or the catalog arguments`)
const results = new Map()
const running = new Map()
const extraVars = {
  'prototype-stories': () => ({ UPDATE_NOTES: (results.get('prototype-refresh') || {}).summary || 'prototype not refreshed this run' }),
  'requirements-intake': () => ({ REQ_SOURCE: REQUEST.inputs.reqSource }),
  // the customer's scope documents (2026-11-17) are the requirement documents too; reference documents are background
  'stories-from-documents': () => ({ REQ_DOCS: JSON.stringify([...REQUEST.inputs.reqDocs, ...REQUEST.inputs.scopeDocs]) +
    (REQUEST.inputs.refDocs.length ? ` (scope documents: they bind; the Product Owner's docs/planning/scope.json says each one's kind). Reference documents, background only, never a source of stories: ${JSON.stringify(REQUEST.inputs.refDocs)}` : '') }),
  'excel-stories': () => ({ EXCEL: REQUEST.inputs.scopeDocs.length
      ? 'the scope documents of kind use-cases in docs/planning/scope.json (project root)'
      : `${BASE.CUSTOMER_EXCEL} (project root)`,
    EXCEL_NOTE: 'the customer Excel changed, or no itemisation exists yet' }),
}

async function prototypeRefresh(id) {
  const intake = await ag(stage('intake.md', { PREV: 'the newest tools/pipeline/snapshots/<date> before ' + RUN }, id, 'started'), {
    label: 'figma-intake', phase: 'Execute', schema: { type: 'object', properties: {
      source: { type: 'string', enum: ['mcp', 'png', 'none'] }, frames: { type: 'number' }, edges: { type: 'number' }, problem: { type: 'string' },
      stopped: { type: 'boolean' } }, required: ['source', 'frames', 'edges'] } })
  if (intake && intake.stopped) return { summary: 'stopped by a person', stopped: true }
  // Figma unreachable (MCP error, seat limit) and no PNG export: the HTML prototype stands as the design (Bharath,
  // 2026-11-14). Not a failure: failing here would skip every deliverable that comes after the prototype.
  if (!intake || intake.source === 'none') {
    const why = (intake && intake.problem) || 'no Figma MCP answer and no PNG export'
    log(`prototype-refresh: Figma not available (${why}); the HTML prototype (${BASE.PROTOTYPE_DIR}) is used as the current design`)
    return { summary: `Figma not available (${why}); the HTML prototype in ${BASE.PROTOTYPE_DIR} stands as the design, unchanged this run`,
      reported: intake ? Boolean(intake.reported) : false, figmaFallback: true }
  }
  const diff = await ag(
    `Run: cd ${ROOT} && python3 ${SKILL}/scripts/figma_diff.py <newest earlier snapshot in tools/pipeline/snapshots/> ${SNAPSHOT} ${SNAPSHOT} (in ${ROOT}). Read ${SNAPSHOT}/figma-diff.json. ` +
    `Return the counts and, per file in files_to_update, the JSON of its changes as a string (frames_changed for that file, frames_removed, links whose from_route belongs to it). ` +
    `Assign each frame in frames_added to the screen file it belongs with and append it to that file's change JSON as {"new_frame": {...}}.`,
    { label: 'figma-diff', phase: 'Execute', schema: { type: 'object', properties: { counts: { type: 'object' },
      files: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, changes_json: { type: 'string' } }, required: ['file', 'changes_json'] } } },
      required: ['counts', 'files'] } })
  const updates = await pipeline(diff.files, f => ag(stage('update-area.md', { FILE: f.file, CHANGES_JSON: f.changes_json }),
    { label: `update:${f.file.split('/').pop()}`, phase: 'Execute', schema: { type: 'object', properties: { summary: { type: 'string' },
      closureConflicts: { type: 'array', items: { type: 'string' } }, sharedChanges: { type: 'array', items: { type: 'string' } } }, required: ['summary'] } }))
  const verify = await ag(stage('verify.md', {}), { label: 'verify', phase: 'Execute', schema: { type: 'object', properties: {
    found: { type: 'number' }, missing: { type: 'number' }, money: { type: 'string' }, summary: { type: 'string' } }, required: ['missing', 'summary'] } })
  const notes = updates.filter(Boolean).map((u, i) => `${diff.files[i].file}: ${u.summary}`).join(' | ') || 'no screen changes'
  return { summary: `Figma ${intake.source}; diff ${JSON.stringify(diff.counts)}; ${notes}; links missing ${verify.missing}`, reported: true,
    closureConflicts: updates.filter(Boolean).flatMap(u => u.closureConflicts || []), sharedChanges: updates.filter(Boolean).flatMap(u => u.sharedChanges || []) }
}

// register and pack: deterministic scripts, then a deterministic upload (no agent judgment involved).
const builtin = {
  register: async (id) => {
    const r = await runCommands([
      `cd ${ROOT} && python3 ${SKILL}/scripts/build_register.py ${RUN}`,
      ...(PRID ? [`${UPLOAD} register --run ${PRID} docs/requirements/register.json`] : [`echo '{"ok": true}'`]),
    ], id, 'Finish', progress(id, 'started'))
    return r ? { summary: `register built; Elixa upload ${r.ok ? 'verified' : 'FAILED: ' + r.answer}`, uploadOk: r.ok, reported: true }
      : { summary: 'agent failed', failed: true }
  },
  pack: async (id) => {
    const r = await runCommands([
      `cd ${ROOT} && python3 ${SKILL}/scripts/build_start_page.py ${RUN}`,
      // every deliverable's documents again, so Elixa ends equal to the folder whichever fix changed which file
      ...(PRID ? [`${UPLOAD} outputs --run ${PRID} --deliverable pack docs/START-HERE.md ${REPORTS}`,
                  `${UPLOAD} outputs --run ${PRID} --all --run-key ${RUN}`] : [`echo '{"ok": true}'`]),
    ], id, 'Finish', progress(id, 'started'))
    return r ? { summary: `start page built; Elixa upload ${r.ok ? 'verified' : 'FAILED: ' + r.answer}`, uploadOk: r.ok, reported: true }
      : { summary: 'agent failed', failed: true }
  },
}

// Saving to Elixa: one batch per stage of the work, never one agent per deliverable (todo 5c item 10, 2026-11-28).
// A stage here is the catalog phase (inputs, analysis, design, architecture, planning, reports; args.catalogPhases,
// from the catalog on disk like catalogReviews): when every deliverable of a phase in this run has finished, its
// review loop included, one small agent runs ONE upload command for all of them, and the script sends their files in
// as few calls as Elixa's limits allow (the batch form of codeloom_planner_save_outputs), verifying every checksum.
// The documents still reach Elixa during the run, a phase at a time. Without catalogPhases everything is one batch
// at the end. `pack` (and its `--all` upload) waits for these batches, so its final sweep is the last word.
const CATALOG_PHASES = A.catalogPhases || {}
const UPLOADS = []
async function uploadBatch(phaseId, ids) {
  const rs = await Promise.all(ids.map(run))
  const send = ids.filter((id, i) => rs[i] && !rs[i].failed && !rs[i].waits && !rs[i].stopped)
  if (!send.length) return
  const mark = (id, ok) => { const res = results.get(id); if (res) res.uploadOk = ok }
  if (!PRID) { send.forEach(id => mark(id, true)); return }
  const r = await runCommands([`${UPLOAD} outputs --run ${PRID} --deliverables ${send.join(',')} --catalog --run-key ${RUN}`],
    `elixa:outputs:${phaseId}`, 'Execute')
  let per = {}
  try { per = JSON.parse((r && r.answer) || '{}').per_deliverable || {} } catch (e) { per = {} }
  for (const id of send) mark(id, per[id] !== undefined ? Boolean(per[id]) : Boolean(r && r.ok))
  if (!r || !r.ok) log(`${phaseId}: Elixa upload NOT complete for ${send.filter(id => per[id] === false).join(', ') || send.join(', ')}: ${r ? r.answer : 'agent failed'}`)
  else log(`${phaseId}: ${send.length} deliverable(s) saved to Elixa in one batch`)
}
function startUploads() {
  const groups = new Map()
  for (const id of nodes.keys()) {
    if (builtin[id]) continue                      // register and pack upload in their own command
    const ph = CATALOG_PHASES[id] || 'run'
    if (!groups.has(ph)) groups.set(ph, [])
    groups.get(ph).push(id)
  }
  for (const [ph, ids] of groups) UPLOADS.push(uploadBatch(ph, ids))
}

// A summary written before the review loop goes stale when the loop changes the document (lesson L4: a
// stage table said 105 items where the file had 109). After any fix round, it is written again from the files.
async function refreshSummary(id, result) {
  const fixed = result.review && (result.review.history || []).length > 1
  if (!fixed) return result.summary
  const r = await ag(
    `Deliverable "${id}" was changed by its review loop after this summary was written: "${(result.summary || '').slice(0, 400)}". ` +
    `Its outputs are listed under "outputs" for id "${id}" in ${SKILL}/catalog.json (paths relative to ${ROOT}; <runId> = ${RUN}). ` +
    `Read them now and return a one-line summary of what they contain NOW, with every count taken from the files (count, do not estimate). Change nothing.`,
    { label: `summary:${id}`, phase: 'Execute', schema: SUMMARY, effort: 'low' })
  return (r && r.summary) || result.summary
}

async function finishRun() {
  const done = [...results.entries()].map(([k, v]) => ({ id: k, summary: v.summary, failed: Boolean(v.failed),
    uploadedToElixa: v.uploadOk !== false,
    review: v.review ? { target: v.review.target, converged: v.review.converged, rounds: v.review.rounds, open: v.review.open } : null }))
  await ag(
    `Finish pipeline run ${RUN} (project ${ROOT}):\n` +
    `1. Write ${RUN_DIR}/run.json (CONTRACT section 6 in ${SKILL}/CONTRACT.md): contract 2, runId "${RUN}", date, kind "pipeline run", a 2-3 sentence plain summary, ` +
    `inputs (from ${RUN_DIR}/inputs.json: requirements / dataModel / architecture in one line each), plan "plan.json", ` +
    `stages {deliverable id: one-line result}, reviews [{target, converged, rounds, open}], outputs {deliverable id: [paths]} (paths from ${SKILL}/catalog.json). Results: ${JSON.stringify(done)}\n` +
    `2. Update ${STATE}: last_run "${RUN}", and the input fingerprints from ${RUN_DIR}/inputs.json. Also write the build record of every deliverable produced without failure in this run: ` +
    `deliverables.<id> = {run: "${RUN}", inputs: {<ref>: <fingerprint>}} for each input it reads (its catalog needs and needsAny that are not missing in inputs.json, plus extraRefs whose readBy names it), with the fingerprints from inputs.json. Keep the records of deliverables not produced this run as they are. The planner's reuse rule compares against these records.\n` +
    `3. Write ${REPORTS}/README.md: a one-page index in plain English. Unresolved review issues, failed deliverables and any deliverable with uploadedToElixa false FIRST, as items for a person (they are also in Elixa, where the lead decides them); then each deliverable with its outputs.\n` +
    `4. Append a run entry to docs/changes/CHANGES-<today>.md.`,
    { label: 'finish-run', phase: 'Finish' })
}

// A generated input the project's approval policy approves inside this run (2026-11-17): the plan makes what needs
// it `produce` with awaitsApproval [input], after its generator. Elixa approves the input when the generator's review
// is clean (its "done" event); before making such a deliverable we ask Elixa which inputs are approved. One that is
// not (the review left something open, a compliance blocker) leaves the deliverable BLOCKED, exactly as a plan would
// have, and one touch plans again for it.
const INPUT_NAMES = { 'data-model': 'data model', architecture: 'architecture', prototype: 'prototype' }
async function approvedInputs() {
  const r = await report('event', { deliverable_id: '_run', event: 'inputs' }, 'inputs')
  try { return new Set(JSON.parse((r && r.answer) || '{}').approved_inputs || []) } catch (e) { return new Set() }
}
async function block(id, reason) {
  log(`${id}: blocked, ${reason}`)
  await report('event', { deliverable_id: id, event: 'blocked', payload: { reason } }, id)
  return { summary: `blocked: ${reason}`, waits: true }
}

function run(id) {
  if (running.has(id)) return running.get(id)
  if (ALREADY_DONE.has(id)) {
    const info = DONE_INFO[id] || {}
    const node = nodes.get(id) || {}
    const kept = (async () => {
      const result = { summary: 'made in an earlier attempt of this run; kept', reported: true, kept: true,
        review: node.review ? { target: node.review, converged: info.converged !== false, rounds: info.rounds || 0, history: [],
          open: Array.from({ length: info.open_issues || 0 }, () => ({ severity: 'major', problem: 'left open by the earlier attempt; see Elixa' })) } : null }
      log(`${id}: kept from an earlier attempt of this run` + (result.review && !result.review.converged ? ' (its review did NOT converge)' : ''))
      results.set(id, result)                      // uploaded again with its phase's batch
      return result
    })()
    running.set(id, kept)
    return kept
  }
  const node = nodes.get(id)
  const p = (async () => {
    const deps = id === 'pack' ? [...nodes.keys()].filter(k => k !== id) : (node.after || []).filter(a => nodes.has(a))
    const depResults = await Promise.all(deps.map(run))
    if (id !== 'pack' && depResults.some(r => r && r.waits) && !depResults.some(r => r && (r.failed || r.stopped))) {
      const r = await block(id, `waits for ${deps.filter(d => (results.get(d) || {}).waits).join(', ')}, which wait for a generated input to be approved`)
      results.set(id, r); return r
    }
    const awaits = [].concat(node.awaitsApproval || [])
    if (awaits.length && !depResults.some(r => r && (r.failed || r.stopped))) {
      const ok = await approvedInputs()
      const missing = awaits.filter(t => !ok.has(t))
      if (missing.length) {
        const r = await block(id, `waits for a person to approve the generated ${missing.map(t => INPUT_NAMES[t] || t).join(' and ')}: ` +
          `its review left something open (the ${missing.map(t => (INPUT_NAMES[t] || t)).join(' and ')} card${missing.length > 1 ? 's' : ''} in Elixa)`)
        results.set(id, r); return r
      }
    }
    if (depResults.some(r => r && (r.failed || r.stopped))) {
      const why = depResults.some(r => r && r.stopped) ? 'stopped by a person' : 'a prerequisite failed'
      log(`${id}: skipped, ${why}`)
      await report('event', { deliverable_id: id, event: 'skipped', payload: { reason: why } }, id)
      return { summary: `skipped: ${why}`, failed: !depResults.some(r => r && r.stopped), stopped: depResults.some(r => r && r.stopped) }
    }
    let result
    if (id === 'pack') { await Promise.all(UPLOADS); await finishRun(); phase('Finish') }
    if (node.prompt === 'builtin:prototype-refresh') {
      result = await prototypeRefresh(id)
    } else if (builtin[id]) {
      result = (await builtin[id](id)) || { summary: 'agent failed', failed: true }
    } else {
      const vars = extraVars[id] ? extraVars[id]() : {}
      // "done" is reported by this script after the review loop, so Elixa never shows done-then-in-review.
      const redo = REDO[id] ? `\nREDO: this deliverable is being REDONE, not reused, to fix this: ${REDO[id]}\n` +
        `Change what that needs and keep everything else that is still right. In the document's "Changes since the last run" ` +
        `section, say what you changed for each point. Your summary must say, point by point, whether it is fixed; a ` +
        `reviewer will check each one in the files.` : ''
      result = await ag(stage(node.prompt, vars, id, 'started') + redo + askFixes(id),
        { label: id, phase: 'Execute', schema: SUMMARY })
      if (!result) result = { summary: 'agent failed', failed: true }
      for (const f of (result.documentFixes || [])) if (f && f.key) fixOutcome.set(`${id}|${f.key}`, f)
    }
    if (result.stopped) { log(`${id}: not started, the run was stopped`); return result }
    if (!result.reported) {   // the agent did not confirm its report: say it for it
      await report('event', { deliverable_id: id, event: result.failed ? 'failed' : 'started' }, id)
    }
    if (node.review && !result.failed) result.review = await reviewLoop(node.review, 'Execute', id)
    if (!result.failed && result.review) result.summary = await refreshSummary(id, result)
    // the documents go to Elixa with the phase's batch (uploadBatch), after this "done"
    await report('event', { deliverable_id: id, event: result.failed ? 'failed' : 'done',
      payload: result.failed ? { error: result.summary } : { summary: (result.summary || '').slice(0, 500),
        converged: result.review ? result.review.converged : true, rounds: result.review ? result.review.rounds : 0 } }, id)
    log(`${id}: ${result.failed ? 'FAILED · ' : ''}${(result.summary || '').slice(0, 140)}` +
      (result.review ? ` · review ${result.review.converged ? 'clean' : 'NOT clean'} in ${result.review.rounds} round(s)` : ''))
    results.set(id, result)
    return result
  })()
  running.set(id, p)
  return p
}

startUploads()
await Promise.all([...nodes.keys()].map(run))
await Promise.all(UPLOADS)
if (!nodes.has('pack')) { phase('Finish'); await finishRun() }

// The run's own verdict on each document-fix row (todo 5c item 21): fixed only when every deliverable it was handed
// to was made, says it fixed it, and its review converged. Elixa closes a row only on fixed true (and every document
// it names saved by this run); a row reported not fixed stays open with the reason. Saving a file proves nothing:
// run 2026-11-28-3 saved DATA-MODEL.md, its log said "RQ-015 not fixed (Q-020)", and the row closed anyway.
function docFixVerdicts() {
  return DOC_FIXES.map(f => {
    const owners = [...new Set(Object.keys(REDO).filter(id => fixKeysOf(id).includes(f.key)))]
    if (!owners.length) return { key: f.key, fixed: false, why: 'no deliverable was redone for it in this run' }
    const why = []
    for (const id of owners) {
      const r = results.get(id)
      const o = fixOutcome.get(`${id}|${f.key}`)
      if (!r) why.push(`${id} was not made in this run`)
      else if (r.failed || r.waits || r.stopped) why.push(`${id} ${r.failed ? 'failed' : r.waits ? 'is blocked' : 'was stopped'}`)
      else if (r.kept) why.push(`${id} was kept from an earlier attempt, whose report on ${f.key} is not known`)
      else if (!o) why.push(`${id} did not say whether it fixed ${f.key}`)
      else if (!o.fixed) why.push(`${id}: ${o.why || 'not fixed'}`)
      else if (r.review && !r.review.converged) why.push(`${id}: its review did not converge (${(r.review.open || []).length} open issue(s))`)
    }
    return why.length ? { key: f.key, fixed: false, why: why.join('; ') }
      : { key: f.key, fixed: true, why: owners.map(id => (fixOutcome.get(`${id}|${f.key}`) || {}).why).filter(Boolean).join('; ') }
  })
}
const DOC_FIX_VERDICTS = MODE === 'run' ? docFixVerdicts() : []
let docFixReport = null
if (DOC_FIX_VERDICTS.length && PRID) {
  const r = await report('save_outputs', { files: [], document_fixes: DOC_FIX_VERDICTS }, 'document-fixes')
  docFixReport = r ? r.answer : 'agent failed'
  log(`document fixes reported to Elixa: ${DOC_FIX_VERDICTS.map(v => `${v.key} ${v.fixed ? 'fixed' : 'NOT fixed'}`).join(', ')}` +
    (r && r.ok ? '' : ` (the report FAILED: ${docFixReport})`))
}

const reviews = [...results.values()].map(r => r.review).filter(Boolean)
const failed = [...results.entries()].filter(([, r]) => r.failed).map(([k]) => k)
const blocked = [...results.entries()].filter(([, r]) => r.waits).map(([k]) => k)
const stopped = [...results.values()].some(r => r.stopped)
return {
  mode: 'run', runId: RUN, produced: [...results.keys()].filter(k => !results.get(k).waits), failed, stopped, blocked,
  // The run's closing summary is written from THIS, not from the plan's intentions (run 2026-11-14-5's summary
  // claimed an issue closed that the files still showed): each deliverable's own recorded summary and review.
  results: [...results.entries()].map(([k, r]) => ({ id: k, summary: r.summary, failed: Boolean(r.failed), kept: Boolean(r.kept),
    redone: Boolean(REDO[k]), review: r.review ? { converged: r.review.converged, rounds: r.review.rounds,
      openIssues: (r.review.open || []).length } : null, uploaded: r.uploadOk !== false })),
  reviews: reviews.map(r => ({ target: r.target, converged: r.converged, rounds: r.rounds })),
  unresolvedReviewIssues: reviews.filter(r => !r.converged).flatMap(r => (r.open || []).map(i => `${r.target}: [${i.severity}] ${i.problem}`)),
  notUploaded: [...results.entries()].filter(([, r]) => r.uploadOk === false).map(([k]) => k),
  closureConflicts: (results.get('prototype-refresh') || {}).closureConflicts || [],
  // the run's report on each document-fix row, and Elixa's answer (document_fixes_closed names the rows it closed)
  documentFixes: DOC_FIX_VERDICTS, documentFixesAnswer: docFixReport,
  reports: `${REPORTS}/`,
}
