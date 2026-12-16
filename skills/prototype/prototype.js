export const meta = {
  name: 'prototype',
  description: 'Prototype stage: one builder per screen group, blind walkers per role, one fixer per group',
  whenToUse: 'Started by the /prototype skill, never by hand: step "build", "walk", "fix" or "update" (the lead works between them).',
  phases: [
    { title: 'Build', detail: 'one builder per screen group, in parallel', model: 'sonnet' },
    { title: 'Walk', detail: 'one blind walker per role' },
    { title: 'Fix', detail: 'one fixer per group: add what is missing, remove what no requirement asks for, log each', model: 'sonnet' },
    { title: 'Update', detail: 'one fixer per group: apply its items of the change list, record each result', model: 'sonnet' },
  ],
}

// args: { step: 'build'|'walk'|'fix', root, skillDir, proto (prototype folder),
//         groups (build: .prototype/plan.json groups), roles (walk: [{id, name, what, situations}]),
//         work (fix: [{group, work}]), n and items (update: the update number and [{group, items}]), done (resume: ids already finished), hands (model, default sonnet),
//         tests (true: a test writer follows each builder; off by default: a prototype is a mock, its business rules
//         are proven later on real code, and the walkthrough is what judges it) }
const A = (typeof args === 'string' ? JSON.parse(args) : args) || {}
if (!A.root || !A.skillDir || !A.proto) throw new Error('args.root, args.skillDir and args.proto are required')
const DONE = new Set(A.done || [])
const step = (file, vars) => `Read and follow ${A.skillDir}/prompts/${file}. In it, read each {{NAME}} as this value: ` +
  JSON.stringify({ SKILL: A.skillDir, ROOT: A.root, PROTO: A.proto, ...(vars || {}) })
const ANY = { type: 'object', properties: {}, additionalProperties: true }
// One mind judges, many hands write: the lead (the session, Opus) designs and decides; the builders, test writers and
// fixers carry out an exact plan, which is build work, on Sonnet (Bharath, 12 Dec). The blind walkers judge the
// prototype as a person would, so they stay on the session's model.
const HANDS = A.hands || 'sonnet'

if (A.step === 'build') {
  const groups = [].concat(A.groups || [])
  if (!groups.length) throw new Error('args.groups is required (plan.json groups)')
  log(`${groups.length} screen groups, ${groups.reduce((n, g) => n + (g.screens || []).length, 0)} screens`)
  const build = g => DONE.has('build:' + g.id) ? { reused: true } :
    agent(step('screens.md', { GROUP_ID: g.id, GROUP: JSON.stringify(g) }), { label: `build:${g.id}`, phase: 'Build', schema: ANY, model: HANDS })
  // with tests on, each group's test writer starts as soon as its screens exist, without waiting for the other groups
  const out = !A.tests ? await parallel(groups.map(g => () => build(g))) : await pipeline(groups, build,
    (built, g) => DONE.has('tests:' + g.id) ? { built, reused: true } :
      agent(step('tests.md', { GROUP_ID: g.id, GROUP: JSON.stringify(g) }), { label: `tests:${g.id}`, phase: 'Build', schema: ANY, model: HANDS })
        .then(tests => ({ built, tests })))
  const failed = groups.filter((g, i) => !out[i]).map(g => g.id)
  if (failed.length) log(`groups that failed: ${failed.join(', ')}`)
  return { groups: out, failed }
}

if (A.step === 'walk') {
  const roles = [].concat(A.roles || [])
  const out = await parallel(roles.map(r => () => agent(step('walk.md', {
    ROLE_ID: r.id, ROLE_NAME: r.name, ROLE_WHAT: r.what || '', SITUATIONS: JSON.stringify(r.situations || []),
    ROLE_DEVICE: r.device || 'desktop', ROLE_WIDTH: ({ phone: 390, tablet: 820 })[r.device] || 1360 }),
    { label: `walk:${r.id}`, phase: 'Walk', schema: ANY })))
  return { walks: roles.map((r, i) => ({ role: r.id, result: out[i] })) }
}

if (A.step === 'fix') {
  const work = [].concat(A.work || []).filter(w => !DONE.has('fix:' + w.group))
  const out = await parallel(work.map(w => () => agent(step('fix.md', { GROUP_ID: w.group, WORK: JSON.stringify(w.work) }),
    { label: `fix:${w.group}`, phase: 'Fix', schema: ANY, model: HANDS })))
  return { fixes: work.map((w, i) => ({ group: w.group, result: out[i] })) }
}

if (A.step === 'update') {
  // a prototype update (Elixa PROTOTYPE-UPDATE-DESIGN-2026-12-16): each group's items of change list n, in order
  if (!A.n) throw new Error('args.n (the update number) is required')
  const work = [].concat(A.items || []).filter(w => w.items && w.items.length && !DONE.has('update:' + w.group))
  const out = await parallel(work.map(w => () => agent(step('update.md', { GROUP_ID: w.group, N: A.n, ITEMS: JSON.stringify(w.items) }),
    { label: `update:${w.group}`, phase: 'Update', schema: ANY, model: HANDS })))
  return { updates: work.map((w, i) => ({ group: w.group, result: out[i] })) }
}

throw new Error(`args.step must be build, walk, fix or update, not ${A.step}`)
