"""Run each new file in migrations/ once, in order."""
from pathlib import Path

from db import connect

c = connect()
c.run("create table if not exists schema_history(file text primary key)")
done = {r[0] for r in c.run("select file from schema_history")}
new = [p for p in sorted((Path(__file__).parent / "migrations").glob("*.sql")) if p.name not in done]
for p in new:
    c.run("begin")
    for statement in p.read_text().split(";"):
        if statement.strip():
            c.run(statement)
    c.run("insert into schema_history values(:f)", f=p.name)
    c.run("commit")
print(f"{len(new)} database change(s) made", flush=True)
