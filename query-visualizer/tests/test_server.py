"""Against a real MySQL server. Needs one that may be written to, and is left out without it:

    QUERY_VISUALIZER_TEST="127.0.0.1 3399 tester"  QUERY_VISUALIZER_TEST_PASSWORD=...
"""
import os
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from query_visualizer.errors import Problem  # noqa: E402
from query_visualizer.server import Server  # noqa: E402
from query_visualizer.workspace import Workspace  # noqa: E402

WHERE = os.environ.get("QUERY_VISUALIZER_TEST", "").split()
SECRET = os.environ.get("QUERY_VISUALIZER_TEST_PASSWORD", "")
pytestmark = pytest.mark.skipif(len(WHERE) != 3, reason="no server to test with")

SEED = """
DROP DATABASE IF EXISTS qv_test; CREATE DATABASE qv_test CHARACTER SET utf8mb4; USE qv_test;
CREATE TABLE students (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(40) NOT NULL, grade INT, born DATE, note TEXT) ENGINE=InnoDB;
INSERT INTO students (name, grade, born) VALUES ('Student A', 11, '2008-05-01'), ('Student B', 11, NULL), ('Student C', 12, '2007-01-31');
CREATE TABLE marks (student_id INT, subject VARCHAR(8), mark DECIMAL(5,2), PRIMARY KEY (student_id, subject), FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE ON UPDATE CASCADE) ENGINE=InnoDB;
INSERT INTO marks VALUES (1, 'CS', 94.5), (1, 'MA', 88), (2, 'CS', 71);
CREATE TABLE loose (a INT, b INT) ENGINE=InnoDB; INSERT INTO loose VALUES (1, 1), (1, 1), (2, 1);
CREATE TABLE plain (id INT PRIMARY KEY, b INT) ENGINE=MyISAM; INSERT INTO plain VALUES (1, 1), (2, 2);
CREATE TABLE large (id INT PRIMARY KEY, x INT) ENGINE=InnoDB;
INSERT INTO large SELECT a.n + 200 * b.n, 1 FROM (WITH RECURSIVE s(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM s WHERE n < 200) SELECT n FROM s) a, (WITH RECURSIVE s(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM s WHERE n < 200) SELECT n FROM s) b;
ANALYZE TABLE large, students;
"""


def link():
    return Server(WHERE[0], int(WHERE[1]), WHERE[2], SECRET)


@pytest.fixture(scope="module")
def seeded():
    one = Workspace(link())
    said = one.run(SEED, sure=True)
    assert "error" not in said, said
    one.link.close()


@pytest.fixture
def space(seeded):
    one = Workspace(link())
    one.link.database = "qv_test"
    yield one
    one.link.close()


def rows(space, answer):
    assert "error" not in answer, answer["error"]
    return space.results[answer["result"]["id"]].part(0, 100)


def changed(space, answer, which=0):
    assert "error" not in answer, answer["error"]
    return [tuple(one) for one in space.results[answer["changes"][which]["id"]].part(0, 100)]


def test_looking_around(space):
    assert "qv_test" in space.about()["databases"]
    schema = space.link.schema("qv_test")
    assert [one["name"] for one in schema["tables"]] == ["large", "loose", "marks", "plain", "students"]
    assert schema["links"][0]["to"] == "students" and schema["links"][0]["onDelete"] == "CASCADE"
    student = next(one for one in schema["tables"] if one["name"] == "students")
    assert student["columns"][0] == {"name": "id", "type": "int", "key": "PRI", "null": False, "default": None, "extra": "auto_increment", "points": False}
    assert rows(space, space.run("DESCRIBE students", "qv_test"))[0][:4] == ["id", "int", "NO", "PRI"]
    assert ["students"] in rows(space, space.run("SHOW TABLES", "qv_test"))


def test_reading(space):
    answer = space.run("SELECT *, 1 / 3 third, TIMEDIFF('10:00:00', '12:30:00') t, 0x00FF b, JSON_OBJECT('a', 1) j FROM students WHERE id = 1", "qv_test")
    assert rows(space, answer) == [["1", "Student A", "11", "2008-05-01", None, "0.3333", "-02:30:00", "0x00FF", '{"a": 1}']]
    assert answer["result"]["kinds"][:4] == ["number", "text", "number", "date"]
    assert rows(space, space.run("SELECT 'نص', '数', 'é'")) == [["نص", "数", "é"]]
    assert rows(space, space.run("SELECT '%s %d' a")) == [["%s %d"]]


def test_changes(space):
    answer = space.run("UPDATE students SET grade = grade + 1, note = 'x' WHERE id < 3", "qv_test")
    assert answer["affected"] == 2 and changed(space, answer)[0] == ("changed", ["1", "Student A", "11", "2008-05-01", None], ["1", "Student A", "12", "2008-05-01", "x"])
    answer = space.run("INSERT INTO students (name) VALUES ('New')", "qv_test")
    assert answer["affected"] == 1 and changed(space, answer)[0][0] == "added"
    answer = space.run("DELETE FROM students WHERE id = 1", "qv_test")
    assert [(one["table"], one["along"], one["of"]) for one in answer["changes"]] == [("students", False, {"removed": 1}), ("marks", True, {"removed": 2})] and answer["affected"] == 1
    answer = space.run("UPDATE students SET id = 20 WHERE id = 2", "qv_test")
    assert changed(space, answer)[0][0] == "changed" and changed(space, answer)[0][2][0] == "20"
    assert [one["table"] for one in answer["changes"]] == ["students", "marks"]
    assert rows(space, space.run("SELECT COUNT(*) FROM students", "qv_test")) == [["3"]]  # and it is kept
    other = link(); other.database = "qv_test"; other.ready()
    assert other._rows("SELECT COUNT(*) FROM students") == [(3,)]
    other.close()


def test_it_never_guesses(space):
    answer = space.run("UPDATE loose SET b = 2 WHERE a = 1", "qv_test")
    assert "no key" in answer["why"] and answer["affected"] == 2 and not answer["changes"]
    answer = space.run("UPDATE plain SET b = 5 WHERE id = 1", "qv_test")
    assert "MyISAM" in answer["why"] and answer["affected"] == 1
    assert [one[0] for one in changed(space, space.run("DELETE FROM loose WHERE a = 1", "qv_test"))] == ["removed", "removed"]


def test_large_tables(space):
    answer = space.run("UPDATE large SET x = 7 WHERE id BETWEEN 300 AND 302", "qv_test")
    assert answer["affected"] == 3 and changed(space, answer)[0] == ("changed", ["300", "1"], ["300", "7"])
    answer = space.run("UPDATE large SET x = 7 WHERE id BETWEEN 300 AND 303", "qv_test")
    assert answer["affected"] == 1 and len(changed(space, answer)) == 1  # three had it already
    answer = space.run("INSERT INTO large VALUES (1, 1)", "qv_test")
    assert "too many" in answer["why"] and answer["affected"] == 1


def test_a_trigger_is_mentioned(space):
    space.run("CREATE TABLE seen (id INT AUTO_INCREMENT PRIMARY KEY, what VARCHAR(20))", "qv_test")
    answer = space.run("CREATE TRIGGER watch AFTER INSERT ON students FOR EACH ROW BEGIN INSERT INTO seen (what) VALUES ('new'); END", "qv_test")
    if "error" in answer:
        pytest.skip(answer["error"]["original"])
    answer = space.run("INSERT INTO students (name) VALUES ('Seen')", "qv_test")
    assert answer["affected"] == 1 and "triggers" in answer["note"] and changed(space, answer)[0][0] == "added"
    space.run("DROP TRIGGER watch; DROP TABLE seen", "qv_test", sure=True)


def test_own_transactions_are_left_alone(space):
    assert space.run("START TRANSACTION", "qv_test")["open"]
    answer = space.run("DELETE FROM marks", "qv_test", sure=True)
    assert answer["open"] and answer["affected"] >= 1 and changed(space, answer)
    assert not space.run("ROLLBACK", "qv_test")["open"]
    assert rows(space, space.run("SELECT COUNT(*) FROM marks", "qv_test")) != [["0"]]


@pytest.mark.parametrize("query, number, title, part", [
    ("SELECT * FROM student", 1146, "There is no table called student.", "student"), ("SELECT nme FROM students", 1054, "There is no column called nme.", "nme"),
    ("SELCT * FROM students", 1064, "The server does not understand SELCT.", "SELCT"), ("SELECT *\nFROM students\nWHER id = 1", 1064, None, None),
    ("SELECT * FROM students WHERE", 1064, "The query ends too early.", ""), ("INSERT INTO students (id, name) VALUES (3, 'x')", 1062, "There already is a row with 3 in it.", "3"),
    ("INSERT INTO marks VALUES (99, 'CS', 1)", 1452, "This points to a row that does not exist.", None), ("INSERT INTO students (name, born) VALUES ('x', 'soon')", 1292, "This value does not fit born.", "'soon'"),
    ("INSERT INTO students (name) VALUES (NULL)", 1048, "name must not be empty.", "name"), ("INSERT INTO marks VALUES (3, 'far too long', 1)", 1406, "The text is too long for subject.", None),
    ("INSERT INTO marks VALUES (3, 'X', 123456)", 1264, "The number is too large or too small for mark.", None), ("SELECT id FROM students a, students b", 1052, "More than one table has a column called id.", "id"),
    ("SELECT name, COUNT(*) FROM students", 1140, "A column is neither grouped nor summed up.", None), ("SELECT FOO(1)", 1305, "There is no function called FOO.", "FOO"),
])
def test_errors(space, query, number, title, part):
    error = space.run(query, "qv_test")["error"]
    assert error["original"].startswith(f"{number}:"), error
    if title:
        assert error["title"] == title and (query[slice(*error["at"])] if error["at"] else None) == part, error


def test_stopping_a_query(space):
    class Job:
        stopped, ends = False, []

        def check(self):
            if self.stopped:
                raise InterruptedError

        def on_stop(self, end):
            self.ends.append(end)

    job = Job()
    def stop():
        job.stopped = True
        job.ends[-1]()
    threading.Timer(0.4, stop).start()
    start = time.perf_counter()
    with pytest.raises(InterruptedError):
        space.run("SELECT SLEEP(20)", "qv_test", job=job)
    assert time.perf_counter() - start < 3
    assert rows(space, space.run("SELECT 1")) == [["1"]]


def test_a_lost_connection_comes_back(space):
    number = space.link.number
    space.link._ask(f"KILL {number}")
    time.sleep(0.1)
    assert rows(space, space.run("SELECT DATABASE()", "qv_test")) == [["qv_test"]]


def test_who_may_not_come_in():
    with pytest.raises(Problem) as wrong:
        Server(WHERE[0], int(WHERE[1]), WHERE[2], "not it")
    assert wrong.value.number == 1045 and "not it" not in wrong.value.message
    with pytest.raises(Problem) as nobody:
        Server("127.0.0.1", 3398, "x", "y")
    assert nobody.value.number in (2003, 2055)


def test_an_endless_answer(space):
    """200,000 rows are taken out of 1.6 billion, and the connection can be used again at once. (Not
    three tables: the server would write billions of rows into a temporary file for that.)"""
    start = time.perf_counter()
    answer = space.run("SELECT a.id, b.x FROM large a, large b", "qv_test")
    assert answer["result"]["all"] == 200_000 and answer["result"]["more"]
    number = space.link.number
    assert rows(space, space.run("SELECT 1 + 1", "qv_test")) == [["2"]]
    assert space.link.number == number and time.perf_counter() - start < 25


def test_a_table_of_another_database(space):
    said = space.run("SELECT * FROM students", "mysql")["error"]
    assert "qv_test" in said["help"] and said["original"].startswith("1146")


def test_closing_under_a_query(space):
    own, answers = Workspace(link()), []
    at_work = threading.Thread(target=lambda: answers.append(own.run("SELECT SLEEP(9)")))
    start = time.perf_counter()
    at_work.start()
    time.sleep(0.3)
    own.link.close()
    at_work.join(5)
    assert not at_work.is_alive() and time.perf_counter() - start < 3
    with pytest.raises(Problem):
        own.link.databases()
