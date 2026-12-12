export const meta = {
  name: 'planner-run',
  description: 'The planner run, area by area: one author per area decides, hands render from the master, one independent review per area, one fix pass',
  whenToUse: 'Started by /planner run, one step at a time (args.step): author, render, designs, review, fix or solo. Never by hand.',
  phases: [
    { title: 'Author', detail: 'one author decides an area and writes it' },
    { title: 'Render', detail: 'hands render deliverables from the foundation master, in parallel' },
    { title: 'Designs', detail: 'one writer per epic group, in parallel' },
    { title: 'Review', detail: 'one independent reviewer per area, in parallel' },
    { title: 'Fix', detail: 'one fixer per area with findings' },
  ],
}

// Elixa docs/elixa/COWORK-SHAPE-PLANNER-BUILDER-DESIGN-2026-12-12.md section 3. The lead (the /planner session) makes
// every call to Elixa and runs every script between these steps; this script only starts agents. Agents follow the
// session's model (Elixa's planner model, How Elixa runs).
// args: { step, root, skillDir, runId, area?, ids?, prompts? ({id: prompt file}), groups?, areas?, fixes?,
//         extra? ({id or area: text}), egm?, answers? }
const A = (typeof args === 'string' ? JSON.parse(args) : args) || {}
const STEP = A.step
const RUN = A.runId
if (!A.root || !A.skillDir || !RUN) throw new Error('args.root, args.skillDir and args.runId are required')
const ROOT = A.root
const SKILL = A.skillDir
const PROMPTS = `${SKILL}/prompts`
const RUN_DIR = `${A.runs || '.elixa/planner/runs'}/${RUN}`
const EXTRA = A.extra || {}
const ANSWERS = [].concat(A.answers || []).filter(a => a && a.question && a.answer)
const DECIDED = ANSWERS.length
  ? `\nPEOPLE'S ANSWERS given in Elixa: decisions. Apply them as answered, cite "answered in Elixa: <question>", never ` +
    `raise them again; they win over any earlier text that leaves the point open: ` +
    `${JSON.stringify(ANSWERS.map(a => ({ question: a.question, answer: a.answer })))}\n` : ''
const BUDGET = 'TOKEN BUDGET (~/.claude/commands/shared/token-budget.md): grep then read what you need, never the same ' +
  'thing twice; run builds, tests and validators through `python3 ~/.claude/skills/builder/scripts/quiet.py <name> <command…>`; ' +
  'answer in at most 15 lines, details in files.'
const fill = (vars) => Object.entries({ PROMPTS, SCRIPTS: `${SKILL}/scripts`, ROOT, RUN, RUN_DIR, DATE: RUN, ...vars })
  .map(([k, v]) => `{{${k}}} = ${v}`).join('\n')
const use = (file, vars) => `${BUDGET}\n\nRead and follow ${file} exactly. The project root is ${ROOT}: every relative ` +
  `path is relative to it. Fill its placeholders with:\n${fill(vars)}${DECIDED}`

const FIXES = { type: 'array', items: { type: 'object', properties: { key: { type: 'string' }, fixed: { type: 'boolean' },
  why: { type: 'string' } }, required: ['key', 'fixed'] } }
const QUESTION = { type: 'object', properties: { question: { type: 'string' }, context: { type: 'string' },
  options: { type: 'array', items: { type: 'object', properties: { label: { type: 'string' }, consequence: { type: 'string' } },
    required: ['label', 'consequence'] } },
  recommendation: { type: 'string' }, ifUnanswered: { type: 'string' }, affects: { type: 'array', items: { type: 'string' } } },
  required: ['question', 'recommendation'] }
const AUTHOR = { type: 'object', properties: {
  summaries: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, summary: { type: 'string' } },
    required: ['id', 'summary'] } },
  questions: { type: 'array', items: QUESTION }, problems: { type: 'array', items: { type: 'string' } },
  remaining: { type: 'array', items: { type: 'string' } }, documentFixes: FIXES }, required: ['summaries'] }
const GAP = { type: 'object', properties: { missing: { type: 'string' }, section: { type: 'string' },
  recommendation: { type: 'string' } }, required: ['missing'] }
const RENDER = { type: 'object', properties: { summary: { type: 'string' }, gaps: { type: 'array', items: GAP },
  problems: { type: 'array', items: { type: 'string' } }, documentFixes: FIXES }, required: ['summary'] }
const ISSUE = { type: 'object', properties: { key: { type: 'string' }, target: { type: 'string' },
  severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, file: { type: 'string' }, location: { type: 'string' },
  problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' }, impact: { type: 'string' } },
  required: ['key', 'severity', 'problem', 'fix'] }
const REVIEW = { type: 'object', properties: { pass: { type: 'boolean' }, issues: { type: 'array', items: ISSUE },
  summary: { type: 'string' } }, required: ['pass', 'issues', 'summary'] }
const FIXED = { type: 'object', properties: { outcomes: { type: 'array', items: { type: 'object', properties: {
  key: { type: 'string' }, outcome: { type: 'string', enum: ['fixed', 'disputed', 'not-fixed'] }, why: { type: 'string' } },
  required: ['key', 'outcome'] } }, summary: { type: 'string' } }, required: ['outcomes'] }
const ids = [].concat(A.ids || [])

if (STEP === 'author') {
  phase('Author')
  const area = A.area
  const r = await agent(use(`${PROMPTS}/areas/${area}.md`, { AREA: area, IDS: ids.join(', '),
    EXTRA: [EXTRA[area] || '', ...ids.map(i => EXTRA[i] ? `${i}: ${EXTRA[i]}` : '')].filter(Boolean).join('\n') }),
  { label: `author:${area}`, phase: 'Author', schema: AUTHOR })
  return { step: STEP, area, result: r || { summaries: [], problems: ['the author failed'], remaining: ids } }
}

if (STEP === 'render' || STEP === 'solo') {
  // render: from the foundation master (render.md wraps the deliverable's own prompt); solo: the deliverable's own
  // prompt alone (an extra deliverable outside the four areas)
  phase('Render')
  const P = A.prompts || {}
  const out = await parallel(ids.map(id => () => agent(STEP === 'render'
    ? use(`${PROMPTS}/areas/render.md`, { ID: id, PROMPT: P[id], EXTRA: EXTRA[id] || '' })
    : use(`${PROMPTS}/${P[id]}`, {}) + (EXTRA[id] ? `\n${EXTRA[id]}` : ''),
  { label: `${STEP}:${id}`, phase: 'Render', schema: RENDER })))
  return { step: STEP, results: Object.fromEntries(ids.map((id, i) => [id, out[i] || { summary: 'agent failed', failed: true }])) }
}

if (STEP === 'designs') {
  phase('Designs')
  const groups = [].concat(A.groups || [])
  const out = await parallel(groups.map(g => () => agent(use(`${PROMPTS}/areas/designs.md`, {
    GROUP: g.name, EPICS: (g.epics || []).join(', '), FDS: (g.fds || []).join(', ') || '(none)' }),
  { label: `designs:${g.name}`, phase: 'Designs', schema: RENDER })))
  return { step: STEP, results: Object.fromEntries(groups.map((g, i) => [g.name, out[i] || { summary: 'agent failed', failed: true }])) }
}

if (STEP === 'review') {
  phase('Review')
  const areas = [].concat(A.areas || [])           // [{area, targets: [..], previous?: [..]}]
  const LENSES = { requirements: ['comprehension', 'zoom-out'], foundation: ['design', 'implementation-readiness'],
    experience: ['comprehension', 'codebase-details'], delivery: ['implementation-readiness', 'zoom-out'] }
  const jobs = []
  for (const a of areas) {
    const prev = (a.previous || []).length ? `Points this run had to fix (redo reasons): ${JSON.stringify(a.previous)}. ` +
      'Check each in the files; one not fixed is a finding.' : ''
    jobs.push({ area: a.area, who: 'ours', run: () => agent(use(`${PROMPTS}/areas/review.md`, {
      AREA: a.area, TARGETS: a.targets.join(', '), PREVIOUS: prev }), { label: `review:${a.area}`, phase: 'Review', schema: REVIEW }) })
    if (A.egm) for (const lens of LENSES[a.area] || []) {
      jobs.push({ area: a.area, who: lens, run: () => agent(
        `Review the ${a.area} area of the planning documents in ${ROOT} with your ${lens} lens only. Its targets and ` +
        `files: ${a.targets.join(', ')} (sections in ${PROMPTS}/review-targets.md). At most 5 findings, blockers and majors ` +
        `only, each with evidence (file and place), a key "egm-${lens}:<n>", its target, the fix and the impact.`,
        { label: `egm-${lens}:${a.area}`, phase: 'Review', schema: REVIEW, agentType: `egm:egm-${lens}` }) })
    }
    if (a.targets.includes('prototype-generated')) {
      jobs.push({ area: a.area, who: 'blind-walk', run: async () => {
        const folder = await agent(`Run exactly: python3 ${SKILL}/scripts/blind_walk_pack.py ${ROOT}\nReturn its last line ` +
          'as answer (a folder path, or a line starting FAIL). Do nothing else.', { label: 'blind-walk-pack', phase: 'Review',
          schema: { type: 'object', properties: { answer: { type: 'string' } }, required: ['answer'] }, effort: 'low' })
        const f = (folder && folder.answer || '').trim()
        if (!f || f.startsWith('FAIL')) return { pass: false, summary: 'blind walk could not start', issues: [{ key: 'blind-walk:pack',
          target: 'prototype-generated', severity: 'major', problem: `The blind walk could not be set up: ${f || 'no answer'}`,
          fix: 'Make sure PERSONAS.md, SCENARIOS.md and index.html exist in prototype-generated/.' }] }
        return agent(`Read and follow ${PROMPTS}/blind-walk.md exactly. Fill its placeholders with:\n` +
          `{{FOLDER}} = ${f}\n{{SCRIPTS}} = ${SKILL}/scripts`, { label: 'blind-walk:prototype-generated', phase: 'Review', schema: REVIEW })
      } })
    }
  }
  const out = await parallel(jobs.map(j => j.run))
  const byArea = {}
  jobs.forEach((j, i) => {
    const r = out[i] || { pass: false, issues: [], summary: `${j.who} reviewer failed` }
    const b = byArea[j.area] || (byArea[j.area] = { issues: [], summaries: [] })
    b.summaries.push(`${j.who}: ${r.summary}`)
    for (const iss of r.issues || []) b.issues.push({ ...iss, target: iss.target || (j.who === 'blind-walk' ? 'prototype-generated' : '') })
  })
  return { step: STEP, areas: byArea }
}

if (STEP === 'fix') {
  phase('Fix')
  const fixes = [].concat(A.fixes || []).filter(f => (f.issues || []).length)   // [{area, issues}]
  const out = await parallel(fixes.map(f => () => agent(use(`${PROMPTS}/areas/fix.md`, {
    AREA: f.area, ISSUES: JSON.stringify(f.issues) }), { label: `fix:${f.area}`, phase: 'Fix', schema: FIXED })))
  return { step: STEP, results: Object.fromEntries(fixes.map((f, i) => [f.area, out[i] || { outcomes: [], summary: 'fixer failed' }])) }
}

throw new Error(`args.step must be author, render, solo, designs, review or fix, not ${STEP}`)
