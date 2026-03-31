# /migrate status — Plan & MVP Status Display

1. If no active project: `codeloom_list_projects` → ask user to select.
2. `codeloom_get_project_intel(project_id)` → get plan list.
3. `codeloom_list_mvps(plan_id)` → phase status per MVP.
4. Display:

```
Project: <name> | Plan: <plan_id> | Output: <output_dir>

| #  | MVP Name               | Status      | Transform | Test  |
|----|------------------------|-------------|-----------|-------|
|  0 | Foundation & Setup     | migrated    | ✅        | ⏳    |
|  1 | Core Services          | in_progress | 🔄        | ⏳    |

Next: /migrate run --mvp "<next pending>"
```

If accuracy_score available:
```
Accuracy: XX/100 → YY/100 after fixes  (N fixed, M manual)
```
