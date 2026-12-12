export const meta = {
  name: 'discovery',
  description: 'Discovery: readers collect evidence in parallel, one writer per module group, an independent review',
  whenToUse: 'Started by the /discovery skill, never by hand: step "digest", "write" or "review" (the lead works between them).',
  phases: [
    { title: 'Digest', detail: 'one agent per batch of sources: what each part is about' },
    { title: 'Read', detail: 'one reader per module: the evidence, cited, no requirements' },
    { title: 'Write', detail: 'one writer per module group, holding the whole area; design notes' },
    { title: 'Review', detail: 'one independent reviewer, as the customer\'s architect, and one walk of the customer\'s situations' },
  ],
}

// args: { step: 'digest'|'write'|'review', root (planning folder), skillDir,
//         batches (digest: from .discovery/sources.json), groups (write: plan.json's groups),
//         done (resume: `sources.py progress`, what a stopped run already wrote) }
// args may arrive as a JSON string; read either form.
const A = (typeof args === 'string' ? JSON.parse(args) : args) || {}
if (!A.root || !A.skillDir) throw new Error('args.root and args.skillDir are required')
const ROOT = A.root
const SKILL = A.skillDir
const DONE = A.done || {}
const has = (k, id) => (DONE[k] || []).includes(id)
// The agent reads its prompt file and reads each {{NAME}} in it as the value given here.
const step = (file, vars) => `Read and follow ${SKILL}/prompts/${file}. In it, read each {{NAME}} as this value: ` +
  JSON.stringify({ SKILL, ROOT, ...(vars || {}) })
// Every agent follows the session's model (Elixa's per-project discovery model, How Elixa runs; default Opus).
const ANY = { type: 'object', properties: {}, additionalProperties: true }

if (A.step === 'digest') {
  phase('Digest')
  const batches = [].concat(A.batches || []).filter(b => !has('digests', b.id))
  log(`${batches.length} digest batches to read`)
  const out = await parallel(batches.map(b => () => agent(step('digest.md', { ID: b.id, BATCH: JSON.stringify(b) }),
    { label: `digest:${b.id}`, phase: 'Digest', schema: ANY, effort: 'low' })))
  const missed = batches.filter((b, i) => !out[i]).map(b => b.id)
  if (missed.length) log(`digest batches that failed: ${missed.join(', ')}`)
  return { digested: batches.length - missed.length, missed }
}

if (A.step === 'write') {
  const groups = [].concat(A.groups || [])
  if (!groups.length) throw new Error('args.groups is required (plan.json groups)')
  // each group's readers; its writer starts as soon as they are done, without waiting for the other groups
  const read = groups.map(g => parallel(g.modules.filter(m => !has('evidence', m.code)).map(m => () =>
    agent(step('reader.md', { CODE: m.code, MODULE: JSON.stringify(m) }),
      { label: `read:${m.code}`, phase: 'Read', schema: ANY }))))
  const writers = groups.map((g, i) => read[i].then(() => has('groups', g.id) ? { group: g.id, reused: true } :
    agent(step('writer.md', { ID: g.id, FILE: g.file, GROUP: JSON.stringify(g),
      TECHNICAL: g.technical ? 'This is the technical group: write non-functional requirements as testable rows with a number or target (TBC with the reason when no source gives one).' : '' }),
      { label: `write:${g.id}`, phase: 'Write', schema: ANY })))
  const design = Promise.all(read).then(() => has('design', 'design') ? { reused: true } :
    agent(step('design.md', {}), { label: 'design', phase: 'Write', schema: ANY }))
  const [w, d, r] = await Promise.all([Promise.all(writers), design, Promise.all(read)])
  const failed = groups.filter((g, i) => !w[i]).map(g => g.id)
  if (failed.length) log(`groups that failed: ${failed.join(', ')}`)
  return { groups: w, design: d, readers: r.flat().filter(Boolean).length, failed }
}

if (A.step === 'review') {
  phase('Review')
  // the review reads area by area; the walk follows whole situations across areas; both at once, one fix pass after
  const [review, walk] = await parallel([
    () => agent(step('review.md', {}), { label: 'review', phase: 'Review', schema: ANY }),
    () => agent(step('walk.md', {}), { label: 'walk', phase: 'Review', schema: ANY }),
  ])
  return { review, walk }
}

throw new Error(`args.step must be digest, write or review, not ${A.step}`)
