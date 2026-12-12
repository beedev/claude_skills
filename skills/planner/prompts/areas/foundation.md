# Area: foundation (the master)

Read and follow `{{PROMPTS}}/areas/_author.md` first.

The foundation is one design: the quality targets, the parts and how they meet, who may do what, the data, and the
operations. Today you write its **master**, `docs/deliverables/foundation.md`; then other agents render the NFR
baseline, the architecture, the data model and the API contracts from it, in their own formats, and may decide
nothing the master does not. So the master must say everything they need: if it is not in the master, it is not
decided. To know what they need, read the "Output" parts of `nfr-baseline.md`, `architecture-generate.md`,
`data-model-generate.md` and `api-contracts.md` in `{{PROMPTS}}/`. To be rendered this run: {{IDS}}.

Inputs: the requirements (the stories, their permissions, the DN stories), `.elixa/architecture.json` (the
architecture questionnaire: its answers bind), `.elixa/decisions.json` (accepted decisions bind), the standards
when given, and the existing architecture, data model or API when the plan reuses them (then you extend them, you do
not redesign them).

`docs/deliverables/foundation.md`, these sections, in this order:
1. **Quality targets**: each non-functional need with its number and how it is verified (the NFR baseline's rows).
2. **Parts**: each part (component, service, app), what it owns, which tables it owns, how parts talk (sync or
   async, protocol), and why this cut. A diagram (Mermaid).
3. **Who may do what**: ONE matrix, roles × actions on each entity, with the rule where a cell depends on data
   ("own records only"). Every other document cites this; none restates it differently.
4. **Data**: every entity, its fields (name, type, required, rule), keys, relations, the states of each entity that
   has a lifecycle, and which stories need it.
5. **Operations**: per area, each operation (method and path, or event), who may call it (a cell of section 3), what
   goes in and out (entity fields by name), the errors, and the stories it serves.
6. **Cross-cutting**: authentication, audit, errors, logging, files, notifications, search, each said once.
7. **Decisions**: the accepted decisions this rests on and the ones you proposed (their Elixa ids), each one line.
8. **Open questions**: as returned to the lead.

Check before returning: every story is served by an operation or is pure presentation (say which); every operation
names only fields of section 4 and roles of section 3; every quality target names its verification. Do not write the
four rendered deliverables yourself.
{{EXTRA}}
