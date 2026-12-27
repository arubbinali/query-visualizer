import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from query_visualizer import sql  # noqa: E402


def one(text):
    return sql.statements(text)[0]


def named(text):
    return [f"{ref.database + '.' if ref.database else ''}{ref.name}" for ref in sql.refs(one(text))]


def test_split_leaves_semicolons_in_text_alone():
    found = sql.statements("select ';' ; -- a; b\n update t set a = \"x;y\";; delete from t /* ; */")
    assert [x.verb for x in found] == ["SELECT", "UPDATE", "DELETE"]
    text = "  select 1;\n  drop table a"
    assert [text[x.start:x.start + len(x.text)] for x in sql.statements(text)] == ["select 1", "drop table a"]
    assert len(sql.statements("create trigger a before insert on t for each row begin set new.a = 1; end")) == 1
    assert sql.statements("  -- nothing\n") == [] and sql.statements(" ; ; ") == []


@pytest.mark.parametrize("text, kind", [
    ("select 1", "read"), ("(select 1) union (select 2)", "read"), ("with a as (select 1) select * from a", "read"), ("with a as (select 1) update t set x = 1", "change"),
    ("INSERT INTO t VALUES (1)", "change"), ("replace into t values (1)", "change"), ("truncate t", "shape"), ("use school", "use"), ("start transaction", "other"), ("/*!50000 drop table t */", "shape"),
])
def test_kind(text, kind):
    assert one(text).kind == kind


@pytest.mark.parametrize("text, tables", [
    ("select * from a, b as x, `c d` y join school.e on x.id = e.id where a.id in (select id from f)", ["a", "b", "c d", "school.e", "f"]),
    ("select * from (select * from a) t, b", ["a", "b"]), ("with a as (select * from b) select * from a join c using (id)", ["b", "c"]),
    ("select extract(year from d), trim(both ' ' from n) from a", ["a"]), ("insert into a (x) select x from b on duplicate key update x = 2", ["a", "b"]),
    ("update a join b on a.id = b.id set a.x = 1 where b.y in (select 1 from c)", ["a", "b", "c"]), ("delete a from a join b on a.id = b.id", ["a", "b"]),
    ("drop table if exists a, b", ["a", "b"]), ("create table if not exists school.a (id int)", ["school.a"]), ("truncate table a", ["a"]), ("describe a", ["a"]),
    ("select a.x, b.y from a left join b on a.id = b.id order by a.x, b.y limit 3", ["a", "b"]), ("select * from a for update", ["a"]), ("select 1 from dual", []),
])
def test_tables(text, tables):
    assert named(text) == tables


@pytest.mark.parametrize("text, tables", [
    ("update a set x = (select max(y) from b)", ["a"]), ("insert into a select * from b", ["a"]), ("delete from a where id in (select id from b)", ["a"]),
    ("update a, b set a.x = b.x", ["a", "b"]), ("insert ignore a values (1)", ["a"]), ("select * from a", []),
])
def test_targets(text, tables):
    assert [ref.name for ref in sql.targets(one(text))] == tables


@pytest.mark.parametrize("text, what", [
    ("update t set a = 1", "update"), ("update t set a = 1 where b", None), ("update t set a = (select 1 from x where y)", "update"), ("delete from t", "delete"), ("delete from t limit 1", None),
    ("drop table t", "drop table"), ("drop database d", "drop database"), ("truncate t", "truncate"), ("drop view v", "drop"), ("alter table t drop column c", "drop column"), ("alter table t drop c, add d int", "drop column"),
    ("alter table t drop index i", None), ("alter table t alter c drop default", None), ("select * from t", None), ("insert into t values (1)", None), ("/*!50000 delete from t */", "delete"),
])
def test_danger(text, what):
    found = sql.danger(one(text))
    assert (found and found[0]) == what


def test_condition_and_new_values():
    query = one("UPDATE t SET a = b + 1, t.c = (SELECT d = 1 FROM x WHERE 1) WHERE id = 3 ORDER BY id LIMIT 2")
    assert query.text[sql.tail(query):] == "WHERE id = 3 ORDER BY id LIMIT 2" and sql.is_set(query) == {"a", "c"}
    assert sql.tail(one("DELETE FROM t")) is None


def test_passwords_are_recognised():
    assert one("CREATE USER a IDENTIFIED BY 'x'").secret and one("SET PASSWORD = 'x'").secret and one("ALTER USER a IDENTIFIED BY 'x'").secret
    assert not one("SELECT password FROM users").secret
