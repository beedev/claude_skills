export const meta = {
  name: 'prototype',
  description: 'Prototype stage: one builder per screen group with its test writer, blind walkers per role, one fixer per group',
  whenToUse: 'Started by the /prototype skill, never by hand: step "build", "walk" or "fix" (the lead works between them).',
  phases: [
    { title: 'Build', detail: 'one builder per screen group, then that group\'s test writer' },
    { title: 'Walk', detail: 'one blind walker per role' },
    { title: 'Fix', detail: 'one fixer per group: add what is missing, remove what no requirement asks for, log each' },
  ],
}

// args: { step: 'build'|'walk'|'fix', root, skillDir, proto (prototype folder),
//         groups (build: .prototype/plan.json groups), roles (walk: [{id, name, what, situations}]),
//         work (fix: [{group, work}]), done (resume: ids already finished) }
const A = (typeof args === 'string' ? JSON.parse(args) : args) || {}
if (!A.root || !A.skillDir || !A.proto) throw new Error('args.root, args.skillDir and args.proto are required')
const DONE = new Set(A.done || [])
const step = (file, vars) => `Read and follow ${A.skillDir}/prompts/${file}. In it, read each {{NAME}} as this value: ` +
  JSON.stringify({ SKILL: A.skillDir, ROOT: A.root, PROTO: A.proto, ...(vars || {}) })
const ANY = { type: 'object', properties: {}, additionalProperties: true }

if (A.step === 'build') {
  const groups = [].concat(A.groups || [])
  if (!groups.length) throw new Error('args.groups is required (plan.json groups)')
  log(`${groups.length} screen groups, ${groups.reduce((n, g) => n + (g.screens || []).length, 0)} screens`)
  // each group's tests start as soon as its screens exist, without waiting for the other groups
  const out = await pipeline(groups,
    g => DONE.has('build:' + g.id) ? { reused: true } :
      agent(step('screens.md', { GROUP_ID: g.id, GROUP: JSON.stringify(g) }), { label: `build:${g.id}`, phase: 'Build', schema: ANY }),
    (built, g) => DONE.has('tests:' + g.id) ? { built, reused: true } :
      agent(step('tests.md', { GROUP_ID: g.id, GROUP: JSON.stringify(g) }), { label: `tests:${g.id}`, phase: 'Build', schema: ANY })
        .then(tests => ({ built, tests })))
  const failed = groups.filter((g, i) => !out[i]).map(g => g.id)
  if (failed.length) log(`groups that failed: ${failed.join(', ')}`)
  return { groups: out, failed }
}

if (A.step === 'walk') {
  const roles = [].concat(A.roles || [])
  const out = await parallel(roles.map(r => () => agent(step('walk.md', {
    ROLE_ID: r.id, ROLE_NAME: r.name, ROLE_WHAT: r.what || '', SITUATIONS: JSON.stringify(r.situations || []) }),
    { label: `walk:${r.id}`, phase: 'Walk', schema: ANY })))
  return { walks: roles.map((r, i) => ({ role: r.id, result: out[i] })) }
}

if (A.step === 'fix') {
  const work = [].concat(A.work || []).filter(w => !DONE.has('fix:' + w.group))
  const out = await parallel(work.map(w => () => agent(step('fix.md', { GROUP_ID: w.group, WORK: JSON.stringify(w.work) }),
    { label: `fix:${w.group}`, phase: 'Fix', schema: ANY })))
  return { fixes: work.map((w, i) => ({ group: w.group, result: out[i] })) }
}

throw new Error(`args.step must be build, walk or fix, not ${A.step}`)
