"""What the migration check must stop, and what it must let through. Reads real files, and a real git history."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit" / "release"))
import migrations as m  # noqa: E402

STOPS = {
    "ALTER TABLE leads DROP COLUMN phone;": "drops column leads.phone",
    "alter table only crm.leads drop phone": "drops column crm.leads.phone",
    "ALTER TABLE leads ADD a int, DROP COLUMN IF EXISTS b CASCADE;": "drops column leads.b",
    "DROP TABLE IF EXISTS leads;": "drops table leads",
    "ALTER TABLE leads RENAME COLUMN a TO b;": "renames column leads.a",
    "ALTER TABLE leads RENAME a TO b;": "renames column leads.a",
    "ALTER TABLE leads RENAME TO people;": "renames table leads to people",
    "ALTER TABLE leads ALTER COLUMN a TYPE bigint;": "changes the type of column leads.a",
    "ALTER TABLE leads ALTER a SET DATA TYPE bigint;": "changes the type of column leads.a",
    "ALTER TABLE leads ALTER COLUMN a SET NOT NULL;": "makes column leads.a mandatory",
    "ALTER TABLE leads ADD COLUMN a int NOT NULL;": "adds mandatory column leads.a",
    "TRUNCATE leads;": "empties table leads",
    "INSERT INTO t VALUES ('it''s -- not a comment'); ALTER TABLE leads DROP COLUMN x;": "drops column leads.x",
    "-- don't\nALTER TABLE leads DROP COLUMN x;": "drops column leads.x",
    "DO $$ BEGIN EXECUTE 'DROP TABLE leads'; END $$;": "cannot read",
    "DELETE FROM users;": "deletes rows of table users",
    "UPDATE users SET email = NULL;": "empties values in table users",
    "CREATE UNIQUE INDEX i ON users(email);": "forbids doubles in table users",
    "ALTER TABLE users ADD CONSTRAINT u UNIQUE (email);": "adds a unique rule to table users",
    "ALTER TABLE leads ADD CONSTRAINT c CHECK (a IS NOT NULL);": "adds a check rule to table leads",
    "ALTER TABLE users SET SCHEMA old;": "moves table users",
    r"INSERT INTO t VALUES (E'it\'s'); DROP TABLE users;": "drops table users",
    "INSERT INTO t VALUES ('/*'); DROP TABLE users; SELECT '*/';": "drops table users",
    "DO $$ BEGIN DROP TABLE users; END $$;": "drops table users",
    "SELECT $x$ don't $x$; DROP TABLE users;": "drops table users",
    "INSERT INTO t VALUES ('oops); DROP TABLE users;": "never ends",
    "ALTER TYPE status RENAME VALUE 'a' TO 'b';": "renames something in type status",
}
PASSES = [
    "CREATE TABLE leads(id int, a numeric(10,2) NOT NULL);",
    "ALTER TABLE leads ADD COLUMN a numeric(10,2) NOT NULL DEFAULT 0, ADD COLUMN b text;",
    "CREATE TABLE a(id int); CREATE UNIQUE INDEX i ON a(id); ALTER TABLE public.a ADD CONSTRAINT c UNIQUE (id); DELETE FROM a;",
    "UPDATE leads SET full_name = first || last WHERE full_name IS NULL;",
    r"INSERT INTO t VALUES ('C:\');",
    "ALTER TABLE leads DROP CONSTRAINT c; DROP INDEX i;",
    "ALTER TABLE leads ALTER COLUMN a DROP NOT NULL;",
    "-- later: DROP TABLE leads\n/* ALTER TABLE leads DROP COLUMN a; */ CREATE INDEX i ON leads(a);",
    "INSERT INTO notes VALUES ('drop table leads; alter table x drop column y');",
    "CREATE TRIGGER t BEFORE INSERT ON leads FOR EACH ROW EXECUTE FUNCTION f();",
]


@pytest.mark.parametrize("sql,words", STOPS.items())
def test_stops(sql, words):
    assert any(words in f for f in m.sql_findings(sql)), m.sql_findings(sql)


@pytest.mark.parametrize("sql", PASSES)
def test_passes(sql):
    assert m.sql_findings(sql) == []


def test_alembic_reads_upgrade_only():
    text = ("def upgrade():\n    op.add_column('leads', sa.Column('a', sa.Integer(), nullable=False))\n"
            "    op.drop_column('leads', 'b')\n    op.execute(sa.text('DROP TABLE old'))\n    op.execute(built)\n"
            "def downgrade():\n    op.drop_table('leads')\n")
    got = " | ".join(m.alembic_findings(text))
    assert "mandatory column leads" in got and "drops column leads.b" in got and "drops table old" in got and "cannot read" in got
    assert "drops table leads" not in got


def test_alembic_helpers_and_rules():
    text = ("def gone():\n    op.drop_table('leads')\n"
            "def upgrade():\n    gone()\n    op.create_unique_constraint('u', 'users', ['mail'])\n    op.create_table('new')\n"
            "    op.create_index(op.f('i'), 'new', ['a'], unique=True)\n"
            "def downgrade():\n    op.drop_table('other')\n")
    got = " | ".join(m.alembic_findings(text))
    assert "drops table leads" in got and "u.users" in got and "other" not in got and "new" not in got


def test_liquibase():
    must = '<addColumn tableName="t"><column name="a"{}><constraints nullable="false"/></column></addColumn>'
    assert m.liquibase_findings(must.format("")) and not m.liquibase_findings(must.format(' defaultValue="x"'))
    assert m.liquibase_findings("- addColumn:\n    columns:\n      - column:\n          constraints:\n            nullable: false\n")
    assert m.liquibase_findings('<changeSet><dropColumn tableName="leads" columnName="a"/></changeSet>')
    assert m.liquibase_findings("- changeSet:\n    changes:\n      - renameTable:\n          oldTableName: a\n")
    assert m.liquibase_findings("<changeSet><sql>ALTER TABLE leads DROP COLUMN a</sql></changeSet>")
    assert not m.liquibase_findings('<changeSet><addColumn tableName="leads"/><rollback><dropColumn/></rollback></changeSet>')


def test_a_pull_request(tmp_path):
    """The person's view: a repository, a released migration, a pull request."""
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *a], cwd=tmp_path,  # noqa: E731
                                    check=True, capture_output=True, text=True).stdout.strip()
    d = tmp_path / "db"
    d.mkdir()
    git("init", "-q")
    (d / "V1__old.sql").write_text("CREATE TABLE leads(id int, phone text); ALTER TABLE leads DROP COLUMN old_one;")
    git("add", "."), git("commit", "-qm", "1")
    base = git("rev-parse", "HEAD")
    (d / "V2__add.sql").write_text("ALTER TABLE leads ADD COLUMN mail text;")
    git("add", "."), git("commit", "-qm", "2")
    run = lambda: subprocess.run([sys.executable, m.__file__, str(d), "--base", base], capture_output=True, text=True)  # noqa: E731
    assert run().returncode == 0                                    # V1 is already released: not this request's business
    (d / "V3__drop.sql").write_text("ALTER TABLE leads DROP COLUMN phone;")
    git("add", "."), git("commit", "-qm", "3")
    r = run()
    assert r.returncode == 1 and "drops column leads.phone" in r.stdout and "V3__drop.sql" in r.stdout
    (d / "V3__drop.sql").write_text("-- release-allow: unused since version 41\nALTER TABLE leads DROP COLUMN phone;")
    git("add", "."), git("commit", "-qm", "4")
    r = run()
    assert r.returncode == 0 and "ALLOWED" in r.stdout and "cannot simply be undone" in r.stdout
    (d / "V1__old.sql").write_text("CREATE TABLE leads(id int);")
    (d / "V4__x.groovy").write_text("x")
    git("add", "."), git("commit", "-qm", "5")
    r = run()
    assert r.returncode == 1 and "changed after it was released" in r.stdout and "cannot read" in r.stdout
