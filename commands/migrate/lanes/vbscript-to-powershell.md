# Lane Knowledge: VBScript / WSH → PowerShell

Framework-specific migration guidance for VBScript (`.vbs`), Windows Script Files
(`.wsf`), and encoded scripts (`.vbe`) to PowerShell (5.1 or 7+).

CodeLoom is the read-only knowledge base (AST/ASG/RAG + intel via MCP). The Python
code lane (`vbscript_to_powershell`) runs a **deterministic transpiler** that
produces a PowerShell scaffold and enforces a **real compile gate** (the `pwsh`
parser + PSScriptAnalyzer — the Roslyn/JavaParser analogue). Claude does the
**idiomatic pass** on top: COM-faithful → native cmdlets, structured error
handling, param typing, and the flagged review items.

**Why this migration matters now:** Microsoft is retiring VBScript from Windows
(Feature-on-Demand today → off-by-default ~2027 → removed thereafter). PowerShell
is Microsoft's documented replacement for automation. There is no official
converter — CodeLoom is the converter.

## Detection Triggers

- `codeloom_get_project_intel` → `file_breakdown` contains `vbscript`, and
  `detected_lanes` includes `vbscript_to_powershell` (registry-detected once the
  VBScript parser is installed). Also detect skill-side in case the registry is
  empty.
- File markers: `*.vbs`, `*.wsf`, `*.vbe`.
- Content markers: `Dim `, `Set `, `WScript.Echo`, `CreateObject(`,
  `On Error Resume Next`, `Sub`/`Function` + `End Sub`/`End Function`,
  `Option Explicit`.
- Confidence: any `vbscript` share → load this lane (PowerShell is the only
  sanctioned automation replacement).

## PowerShell Version Gate (init — MANDATORY)

Ask, then record `ps_version` in `MIGRATION_BRIEF.md` **and** in `target_stack`
via `codeloom_save_plan(target_stack_json=...)` so the Python lane reads it back.

- **7** (default) — cross-platform, actively developed, `pwsh`. COM interop is
  still Windows-only even here.
- **5.1** — Windows in-box (`powershell.exe`), best COM parity, no install needed.

## Output Style Gate (init)

Record `output_style`.

- **idiomatic** (default) — native cmdlets (`Get-Content`, `Get-ChildItem`,
  `[regex]`, `Get-CimInstance`, `Invoke-Sqlcmd`). Modern, testable.
- **com_faithful** — keep `New-Object -ComObject` for exact behavioural parity;
  lowest risk. The deterministic scaffold is COM-faithful either way — this gate
  decides how aggressively the idiomatic pass rewrites it.

## Module Packaging Gate (init)

Record `module_packaging`.

- **script** (default) — one `.ps1` per `.vbs`.
- **module** — `.psm1` + `.psd1` manifest, functions exported (reusable library).

## CodeLoom Knowledge Base Integration

| MCP Tool | Phase | Returns |
|----------|-------|---------|
| `codeloom_get_project_intel` | init | `file_breakdown`, `detected_lanes`, `source_type_inventory` |
| `codeloom_get_lane_info(source_framework="vbscript", target_stack_json=…)` | init | transform rules, quality gates, source-type context |
| `codeloom_get_source_unit` | run | full unit source + intel (`com_progids`, `host_calls`, `has_on_error`, `embedded_sql`, `shell_runs`, `includes`) |
| `codeloom_get_import_graph` | init | `.vbs`/`.wsf` include + shell-run graph → MVP clustering |
| `codeloom_search_knowledge` | run | PowerShell / cmdlet reference |

## Core Transform Table — Variables & Declarations

| VBScript | PowerShell | Notes |
|----------|------------|-------|
| `Dim x` | `$x = $null` | implicit typing |
| `Dim a, b, c` | `$a = $null; $b = $null; $c = $null` | |
| `Set obj = CreateObject("X")` | `$obj = New-Object -ComObject "X"` | drop `Set`; COM-faithful default |
| `x = 5` | `$x = 5` | |
| `Const MAX = 10` | `Set-Variable -Name MAX -Value 10 -Option Constant` | |
| `Dim arr(4)` | `$arr = New-Object 'object[]' 5` | **1-based decl → 0-based; size n+1** |
| `ReDim Preserve arr(n)` | `$arr = $arr[0..n]` | |
| `Erase arr` | `$arr = $null` | |

## Core Transform Table — Operators

| VBScript | PowerShell |
|----------|------------|
| `&` (string concat) | `+` or `-f` — **never `&`, the CALL operator** |
| `<>` | `-ne` |
| `=` (comparison) | `-eq` |
| `>` `<` `>=` `<=` | `-gt` `-lt` `-ge` `-le` |
| `And` `Or` `Not` | `-and` `-or` `-not` |
| `Mod` | `%` |
| `\` (integer division) | `[math]::Floor($a / $b)` |
| `^` (power) | `[math]::Pow($a, $b)` |
| `Is Nothing` | `-eq $null` |

## Core Transform Table — Control Flow

| VBScript | PowerShell |
|----------|------------|
| `If … Then / ElseIf / Else / End If` | `if () { } elseif () { } else { }` |
| `For i = a To b Step s` | `for ($i = a; $i -le b; $i += s) { }` |
| `For Each x In coll` | `foreach ($x in $coll) { }` |
| `Do While c … Loop` | `while (c) { }` |
| `Do Until c … Loop` | `while (-not (c)) { }` |
| `Do … Loop While c` | `do { } while (c)` |
| `While c … Wend` | `while (c) { }` |
| `Select Case x / Case v / Case Else / End Select` | `switch ($x) { v { } default { } }` |
| `Exit Sub` / `Exit Function` | `return` |
| `Exit For` / `Exit Do` | `break` |

## Core Transform Table — CreateObject / COM

| VBScript ProgID | Idiomatic PowerShell | COM-faithful fallback |
|-----------------|----------------------|-----------------------|
| `Scripting.FileSystemObject` | `Get-Content`/`Set-Content`/`Test-Path`/`Copy-Item`/`Remove-Item` | `New-Object -ComObject Scripting.FileSystemObject` |
| `Scripting.Dictionary` | `@{}` / `[hashtable]` | `New-Object -ComObject Scripting.Dictionary` |
| `WScript.Shell` | `Start-Process` / `$env:` / `Get-ItemProperty` (registry) | `New-Object -ComObject WScript.Shell` |
| `WScript.Network` | `New-PSDrive` / `$env:USERNAME` / `$env:COMPUTERNAME` | `New-Object -ComObject WScript.Network` |
| `VBScript.RegExp` | `[regex]` / `-match` / `-replace` | `New-Object -ComObject VBScript.RegExp` |
| `MSXML2.XMLHTTP` / `ServerXMLHTTP` | `Invoke-WebRequest` / `Invoke-RestMethod` | keep COM |
| `ADODB.Connection` / `Recordset` | `Invoke-Sqlcmd` / `System.Data.SqlClient` | keep COM 🔍 Review |
| `WbemScripting.SWbemLocator` (WMI) | `Get-CimInstance` | keep COM |

**Rule:** the deterministic lane always emits the COM-faithful form (behaviour is
exact — it's the same component). Refine to idiomatic only where the semantics are
clearly equivalent; keep COM where result-set/ordering semantics matter (ADODB).

## Core Transform Table — FileSystemObject

| VBScript | PowerShell |
|----------|------------|
| `fso.OpenTextFile(f).ReadAll` | `Get-Content -Raw f` |
| `fso.CreateTextFile(f)` … `.WriteLine s` | `Set-Content f` / `Add-Content f s` |
| `fso.FileExists(f)` | `Test-Path f` |
| `fso.FolderExists(d)` | `Test-Path -PathType Container d` |
| `fso.CreateFolder(d)` | `New-Item -ItemType Directory d` |
| `fso.DeleteFile(f)` | `Remove-Item f` |
| `fso.CopyFile a, b` | `Copy-Item a b` |
| `fso.GetFolder(d).Files` | `Get-ChildItem -File d` |

## Core Transform Table — WScript / WSH Host

| VBScript | PowerShell |
|----------|------------|
| `WScript.Echo x` | `Write-Output (x)` |
| `WScript.Quit n` | `exit n` |
| `WScript.Sleep ms` | `Start-Sleep -Milliseconds ms` |
| `WScript.Arguments(i)` | `$args[i]` |
| `WScript.Arguments.Count` | `$args.Count` |
| `sh.Run cmd, style, wait` | `Start-Process … -Wait` 🔍 |
| `sh.Exec(cmd)` | `& cmd` / `Start-Process` |
| `sh.RegRead(k)` / `RegWrite` | `Get-ItemProperty` / `Set-ItemProperty` |

## Core Transform Table — Error Handling

| VBScript | PowerShell | Notes |
|----------|------------|-------|
| `On Error Resume Next … On Error GoTo 0` | `try { … } catch { }` or `$ErrorActionPreference='SilentlyContinue'` | 🔍 **no exact equivalent — review each span** |
| `Err.Number` | `$_.Exception` / `$Error[0]` | |
| `Err.Raise n, src, desc` | `throw` | |
| `Err.Description` | `$_.Exception.Message` | |

## Core Transform Table — Functions / Subs / Classes

| VBScript | PowerShell |
|----------|------------|
| `Sub X(a, b) … End Sub` | `function X { param($a, $b) … }` |
| `Function X(...) … X = v … End Function` | `function X { param(...) … return $v }` |
| `ByRef p` (default) | `[ref]$p` when mutated 🔍 |
| `ByVal p` | `$p` |
| `Class C … End Class` | `class C { }` (v5+) or `[pscustomobject]` factory (v2-safe) |
| `Property Get/Let/Set` | class property / accessor method |

## Core Transform Table — Regex / ADODB / MsgBox

| VBScript | PowerShell |
|----------|------------|
| `re.Pattern`/`.Global`/`.Test`/`.Replace` | `[regex]` / `-match` / `-replace` |
| ADODB recordset loop | `Invoke-Sqlcmd` / `SqlDataReader` — **preserve the SQL string verbatim** (gate-enforced) 🔍 |
| `MsgBox "..."` | `Write-Host` / `[System.Windows.Forms.MessageBox]` (interactive) 🔍 |
| `InputBox("prompt")` | `Read-Host "prompt"` 🔍 |

## MVP Clustering Guidance

- **Foundation MVP 0**: shared helper libraries (included `.vbs`), common COM
  wrapper functions, and (if `module_packaging: module`) the `.psd1` manifest.
- **Domain MVPs**: cluster by the include + shell-run graph
  (`codeloom_get_import_graph`).
- **Needs-redesign MVP**: isolate interactive scripts (MsgBox/InputBox) and
  `Execute`/`Eval` dynamic-code scripts — these need human design, not translation.

## Per-Phase Guidance

- **init**: run the three architecture gates BEFORE proposing targets; write a
  Migration Manifest row per source type (`vbscript_script`, `vbscript_sub`,
  `vbscript_function`, `vbscript_class`, `wsf_job`, `vbe`).
- **run**: GATE — read `ps_version` / `output_style` / `module_packaging` from
  `MIGRATION_BRIEF.md` before generating. The deterministic transforms are
  **authoritative** — do NOT regenerate them; refine COM-faithful → idiomatic,
  convert `On Error` spans to structured `try/catch`, add `[CmdletBinding()]`,
  typed `param()` blocks, and comment-based help.
- **compare** (source-first): per file, count Subs/Functions, `CreateObject`
  ProgIDs, `WScript.*` calls, embedded SQL strings, and `On Error` spans — each
  needs a located target or an explicit Gap. Mirror the quality gates below.

## Context7 Lookup Map

- `PowerShell language` — functions, `param()` blocks, splatting, `$args`
- `PowerShell classes` — v5+ class syntax, properties, methods
- `PSScriptAnalyzer` — rule set, suppressions
- `Pester` — v5 test structure, mocking
- `.NET COM interop` — `New-Object -ComObject`, release semantics
- `PowerShell regex` — `-match`, `-replace`, `[regex]`
- `Invoke-Sqlcmd` / `System.Data.SqlClient` — ADODB replacement

## Quality Gate Checklist

Before approving the transform phase, verify:
- [ ] No VBScript tokens remain (`Dim`, `Set`, `WScript.`, `End Sub/Function`, `On Error`, `CreateObject`).
- [ ] `pwsh` parse = **0 syntax errors** (compile_check — authoritative).
- [ ] Every Sub/Function → a `function` (proc_parity).
- [ ] Every `CreateObject` ProgID → native cmdlet OR `-ComObject` (com_object_parity).
- [ ] Every embedded SQL string preserved verbatim (embedded_sql_preservation).
- [ ] `Mid`/`InStr`/array indexing adjusted for 1-based → 0-based.
- [ ] `&` string concat → `+` / `-f` (never `&`).
- [ ] `=` comparison → `-eq`; `<>` → `-ne`.
- [ ] `On Error Resume Next` blocks reviewed (try/catch semantics).
- [ ] PSScriptAnalyzer: zero Error-severity diagnostics (lint_check).

## Common Pitfalls

1. **`&` is the CALL operator** in PowerShell, not string concat — always `+`/`-f`.
2. **1-based vs 0-based**: `Mid(s,1,n)` → `s.Substring(0,n)`; `arr(n)` declares n+1 elements.
3. **`=` never compares** in PowerShell — use `-eq`; `==` does not exist.
4. **COM is Windows-only** even under pwsh 7 — flag COM-heavy scripts targeting Linux.
5. **`On Error Resume Next` has no exact equivalent** — `try/catch` changes control flow; review each span.
6. **Default properties**: VBScript `obj` may mean `obj.Value` — make the member explicit.
7. **ByRef is the default** in VBScript; PowerShell passes by value — use `[ref]` or return values.
8. **`Execute`/`Eval`** → `Invoke-Expression` is a security smell — flag, don't auto-ship.
9. **Encoded `.vbe`** must be decoded to source before migration — the unit is otherwise opaque.
10. **`Empty`/`Null`/`Nothing`** all map to `$null` differently — verify falsy logic.
