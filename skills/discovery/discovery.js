export const meta = {
  name: 'discovery',
  description: 'Discovery: customer sources to a BRD, technical requirements and design.md, feature by feature',
  whenToUse: 'Started by the /discovery skill, never by hand: mode "run" (everything) or "update" (new and changed sources only).',
  phases: [
    { title: 'Digest', detail: 'one agent per batch of sources: what each part is about' },
    { title: 'Skeleton', detail: 'the features, top down, each with its sections' },
    { title: 'Features', detail: 'one agent per feature, in parallel, reading only its sections' },
    { title: 'Merge', detail: 'decisions and questions, technical requirements, design.md, in parallel' },
    { title: 'Review', detail: 'one independent review that checks citations and unread sections, and fixes' },
  ],
}

// args: { mode: 'run'|'update', root (planning folder), skillDir, batches (from .discovery/sources.json),
//         done (resume only: `sources.py progress`, the digests, skeleton and features a stopped run already wrote) }
// args may arrive as a JSON string; read either form (as planner.js does).
const A = (typeof args === 'string' ? JSON.parse(args) : args) || {}
if (!A.root || !A.skillDir) throw new Error('args.root and args.skillDir are required')
const ROOT = A.root
const SKILL = A.skillDir
const UPDATE = A.mode === 'update'
const MODEL = 'sonnet'
const DONE = A.done || { digests: [], skeleton: null, features: [] }
// The agent reads its prompt file and reads each {{NAME}} in it as the value given here.
const step = (file, vars) => `Read and follow ${SKILL}/prompts/${file}. In it, read each {{NAME}} as this value: ` +
  JSON.stringify({ SKILL, ROOT, ...(vars || {}) })
const ag = (prompt, opts) => agent(prompt, { model: MODEL, ...opts })

const COUNT = { type: 'object', properties: {}, additionalProperties: true }
const FEATURE = {
  type: 'object', required: ['id', 'title', 'sections'],
  properties: { id: { type: 'string' }, title: { type: 'string' }, group: { type: 'string' }, about: { type: 'string' },
    sections: { type: 'array', items: { type: 'string' } }, screens: { type: 'array', items: { type: 'string' } } },
}
const SKELETON = { type: 'object', required: ['features'], properties: {
  features: { type: 'array', items: FEATURE }, affected: { type: 'array', items: { type: 'string' } } } }

// 1. Digest: every batch at once (the skeleton needs all of them)
phase('Digest')
const batches = [].concat(A.batches || []).filter(b => !(DONE.digests || []).includes(b.id))
log(`${batches.length} digest batches to read` + ((DONE.digests || []).length ? ` (${DONE.digests.length} already read)` : ''))
const digests = await parallel(batches.map(b => () => ag(
  step('digest.md', { ID: b.id, BATCH: JSON.stringify(b) }),
  { label: `digest:${b.id}`, phase: 'Digest', schema: COUNT, effort: 'low' })))
const missed = batches.filter((b, i) => !digests[i]).map(b => b.id)
if (missed.length) log(`digest batches that failed: ${missed.join(', ')}`)

// 2. Skeleton
phase('Skeleton')
const sk = DONE.skeleton ? { features: DONE.skeleton } : await ag(step('skeleton.md', { UPDATE: UPDATE
  ? 'UPDATE MODE: .discovery/skeleton.json exists. Keep every feature and its id. Read only the new digests (the batches of this run) and add their sections to the right features, or add a feature when nothing fits. Return all features, and `affected`: the ids of features that gained sections.'
  : '' }), { label: 'skeleton', phase: 'Skeleton', schema: SKELETON })
if (!sk || !sk.features || !sk.features.length) throw new Error('the skeleton agent returned no features')
const todo = (UPDATE ? sk.features.filter(f => (sk.affected || []).includes(f.id)) : sk.features)
  .filter(f => !(DONE.features || []).includes(f.id))
log(`${sk.features.length} features; ${todo.length} to write`)

// 3. Features, in parallel; merge starts when all are written (it needs every feature's conflicts and questions)
phase('Features')
const done = await parallel(todo.map(f => () => ag(
  step('feature.md', { CODE: f.id, FEATURE: JSON.stringify(f),
    KEEP_IDS: UPDATE ? 'This feature was written before (its JSON exists): keep every existing id, change only what the new sections change, and add new ids after the last one.' : '' }),
  { label: `feature:${f.id}`, phase: 'Features', schema: COUNT })))
const failed = todo.filter((f, i) => !done[i]).map(f => f.id)
if (failed.length) log(`features that failed: ${failed.join(', ')}`)

// 4. Merge: three independent writers
phase('Merge')
const [dec, tech, des] = await parallel([
  () => ag(step('decisions.md', {}), { label: 'decisions', phase: 'Merge', schema: COUNT }),
  () => ag(step('technical.md', {}), { label: 'technical', phase: 'Merge', schema: COUNT }),
  () => ag(step('design.md', {}), { label: 'design', phase: 'Merge', schema: COUNT }),
])

// 5. Review: assemble, check, fix, assemble again (assemble.py is the script that builds brd.md and the check)
phase('Review')
const ASSEMBLE = `python3 ${SKILL}/scripts/assemble.py --root ${ROOT}`
const rev = await ag(`First run \`${ASSEMBLE}\`. Then ` + step('review.md', {}) +
  ` When done, run \`${ASSEMBLE}\` again and include its last output line as "assembled" in your return value.`,
  { label: 'review', phase: 'Review', schema: COUNT })

return { features: sk.features.length, written: todo.length - failed.length, failed, missedBatches: missed,
  decisions: dec, technical: tech, design: des, review: rev }
