import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from query_visualizer.demo import Demo  # noqa: E402
from query_visualizer.errors import Problem  # noqa: E402
from query_visualizer.workspace import Workspace  # noqa: E402


@pytest.fixture
def space():
    one = Workspace(Demo())
    yield one
    one.link.close()


def rows(space, answer):
    return space.results[answer["result"]["id"]].part(0, 100)


def changed(space, answer):
    """[(kind, before, after)] of the first table."""
    return [tuple(one) for one in space.results[answer["changes"][0]["id"]].part(0, 100)]


def test_looking_around(space):
    assert space.about()["databases"] == ["school", "shop", "space"]
    assert rows(space, space.run("SHOW DATABASES")) == [["school"], ["shop"], ["space"]]
    assert space.run("SHOW TABLES")["error"]["original"].startswith("1046")
    answer = space.run("USE school; SHOW TABLES")
    assert rows(space, answer) == [["marks"], ["students"], ["subjects"]] and answer["database"] == "school" and answer["steps"] == 2
    told = rows(space, space.run("describe students"))
    assert told[0] == ["id", "int", "NO", "PRI", None, "auto_increment"] and told[1][:2] == ["name", "varchar(40)"]
    schema = space.link.schema("shop")
    assert {(one["table"], one["column"], one["to"]) for one in schema["links"]} == {("orders", "customer_id", "customers"), ("orders", "product_id", "products")}


def test_reading(space):
    answer = space.run("SELECT s.name, m.mark FROM students s JOIN marks m ON m.student_id = s.id WHERE m.subject = 'cs' ORDER BY m.mark DESC", "school")
    assert answer["result"]["names"] == ["name", "mark"] and answer["result"]["kinds"] == ["text", "number"] and rows(space, answer)[0] == ["Student A", "94"]
    assert rows(space, space.run("select 5 / 2, concat('a', 1), if(1 > 2, 'x', \"it's\"), left('abc', 2), year('2024-05-06')")) == [["2.5", "a1", "it's", "ab", "2024"]]
    assert rows(space, space.run("select price from shop.products where id = 1")) == [["129.90"]]
    assert rows(space, space.run("select product_id, count(*) n from shop.orders group by product_id having n > 1")) == [["1", "2"]]
    assert space.run("select * from space.readings")["result"]["all"] == 100000


def test_an_update_shows_old_and_new(space):
    answer = space.run("UPDATE students SET grade = 12, city = 'Jeddah' WHERE grade = 11", "school")
    assert answer["affected"] == 3 and answer["changes"][0]["of"] == {"changed": 3} and not answer["why"]
    assert changed(space, answer)[0] == ("changed", ["1", "Student A", "11", "A", "Jeddah"], ["1", "Student A", "12", "A", "Jeddah"])
    assert answer["changes"][0]["touched"] == [2, 4]
    # A row that already has the value is not a changed row.
    assert space.run("UPDATE students SET grade = 12", "school", sure=True)["affected"] == 2


def test_insert_and_delete(space):
    answer = space.run("INSERT INTO students (name, grade) VALUES ('New', 9), ('Other', 9)", "school")
    assert answer["affected"] == 2 and [one[0] for one in changed(space, answer)] == ["added", "added"] and changed(space, answer)[0][2] == ["9", "New", "9", None, None]
    answer = space.run("DELETE FROM students WHERE id = 1", "school")
    assert [(one["table"], one["along"], one["of"]) for one in answer["changes"]] == [("students", False, {"removed": 1}), ("marks", True, {"removed": 2})] and answer["affected"] == 1
    assert space.run("INSERT INTO shop.products SELECT id + 10, product, price, stock FROM shop.products")["affected"] == 5


def test_a_changed_key(space):
    answer = space.run("UPDATE products SET id = 40 WHERE id = 4", "shop")
    assert [one[0] for one in changed(space, answer)] == ["changed"] and changed(space, answer)[0][1][0] == "4" and changed(space, answer)[0][2][0] == "40"
    assert space.run("UPDATE products SET id = 10 WHERE id = 1", "shop")["error"]["title"] == "Other rows still point to this one."
    assert space.run("UPDATE orders SET product_id = 99 WHERE id = 1", "shop")["error"]["title"] == "This points to a row that does not exist."
    space.run("CREATE TABLE school.a (id INT PRIMARY KEY, name VARCHAR(5))")
    space.run("INSERT INTO school.a VALUES (1, 'x'), (2, 'y')")
    assert [one[1:] for one in changed(space, space.run("UPDATE school.a SET id = id + 10 WHERE 1"))] == [(["1", "x"], ["11", "x"]), (["2", "y"], ["12", "y"])]
    space.run("UPDATE school.a SET name = 'z' WHERE 1")
    assert "key" in space.run("UPDATE school.a SET id = id + 10 WHERE 1")["why"]


def test_it_never_guesses(space):
    space.run("CREATE TABLE school.loose (a INT, b INT)")
    answer = space.run("INSERT INTO school.loose VALUES (1, 1), (1, 1), (2, 1)")
    assert [one[0] for one in changed(space, answer)] == ["added"] * 3
    answer = space.run("UPDATE school.loose SET b = 2 WHERE a = 1")
    assert "no key" in answer["why"] and answer["affected"] == 2 and not answer["changes"]
    assert [one[0] for one in changed(space, space.run("DELETE FROM school.loose WHERE a = 1"))] == ["removed", "removed"]


def test_decimals(space):
    space.run("CREATE TABLE shop.a (id INT PRIMARY KEY, x DECIMAL(6, 3), y NUMERIC(5,1) DEFAULT 1.5)")
    assert changed(space, space.run("INSERT INTO shop.a (id, x) VALUES (1, 2.5)"))[0][2] == ["1", "2.500", "1.5"]
    assert rows(space, space.run("DESCRIBE shop.a"))[1][1] == "decimal(6, 3)"
    assert "DECIMAL(6, 3)" in rows(space, space.run("SHOW CREATE TABLE shop.a"))[0][1]


def test_large_tables_are_followed_by_their_condition(space):
    answer = space.run("UPDATE readings SET light = 1 WHERE id BETWEEN 5 AND 7", "space")
    assert answer["affected"] == 3 and changed(space, answer)[0][2][3] == "1" and not answer["why"]
    answer = space.run("DELETE FROM readings WHERE id = 100000", "space")
    assert answer["affected"] == 1 and answer["changes"][0]["of"] == {"removed": 1}
    answer = space.run("INSERT INTO readings (planet_id, day, light) VALUES (1, 1, 1)", "space")
    assert answer["affected"] == 1 and "too many" in answer["why"]


def test_an_error_changes_nothing(space):
    answer = space.run("INSERT INTO students (id, name) VALUES (20, 'x'), (1, 'y')", "school")
    assert answer["error"]["title"] and "1062" in answer["error"]["original"]
    assert rows(space, space.run("SELECT COUNT(*) FROM students")) == [["8"]]


@pytest.mark.parametrize("query, number, title, part", [
    ("SELECT * FROM student", 1146, "There is no table called student.", "student"), ("SELECT nme FROM students", 1054, "There is no column called nme.", "nme"),
    ("SELCT * FROM students", 1064, "The server does not understand SELCT.", "SELCT"), ("SELECT * FORM students", 1064, "The server does not understand FORM.", "FORM"),
    ("SELECT * FROM students WHERE", 1064, "The query ends too early.", ""), ("SELECT name, FROM students", 1064, "The server does not understand the query from FROM on.", "FROM"),
    ("SELECT id FROM students, subjects s, marks m, students b", 1052, "More than one table has a column called id.", "id"), ("SELECT * FROM nowhere.students", 1049, "There is no database called nowhere.", "nowhere"),
    ("INSERT INTO students VALUES (1)", 1136, "There are not as many values as columns.", None), ("INSERT INTO students (name) VALUES (NULL)", 1048, "name must not be empty.", "name"),
    ("INSERT INTO marks VALUES (99, 'CS', 1)", 1452, "This points to a row that does not exist.", None), ("INSERT INTO subjects VALUES ('CS', 'Again', 1)", 1062, "There already is a row with CS in it.", "'CS'"),
    ("SELECT FOO(1)", 1305, "There is no function called FOO.", "FOO"), ("DELETE FROM subjects WHERE code = 'CS'", 1451, "Other rows still point to this one.", None),
])
def test_errors_in_plain_words(space, query, number, title, part):
    error = space.run(query, "school")["error"]
    assert error["original"].startswith(f"{number}:") and error["title"] == title, error
    assert (query[slice(*error["at"])] if error["at"] else None) == part


def test_names_that_come_close(space):
    assert space.run("SELECT * FROM student", "school")["error"]["help"] == "Did you mean students?"
    assert space.run("SELECT nme FROM students", "school")["error"]["help"] == "Did you mean name?"
    assert space.run("SELCT 1", "school")["error"]["help"] == "Did you mean SELECT?"


def test_asks_before_something_is_lost(space):
    said = space.run("DELETE FROM students", "school")["ask"]
    assert said["title"] == "Delete all 8 rows of students?"
    assert rows(space, space.run("SELECT COUNT(*) FROM students")) == [["8"]]
    assert "grade gets a new value" in space.run("UPDATE students SET grade = 1", "school")["ask"]["text"][0]
    assert space.run("DROP TABLE marks", "school")["ask"]["title"] == "Drop marks?"
    assert "students, subjects" in space.run("DROP DATABASE school")["ask"]["text"][0]
    assert space.run("DROP TABLE students", "school")["ask"]["text"][1].startswith("Other tables point to it: marks")
    assert space.run("TRUNCATE marks", "school")["ask"]["title"] == "Empty marks?"
    assert "ask" not in space.run("DELETE FROM students WHERE id = 5", "school")
    assert space.run("DELETE FROM marks", "school", sure=True)["affected"] == 10  # two went with student 5
    # Something that is not there cannot be lost.
    assert "error" in space.run("DROP TABLE nothing", "school")


def test_several_queries_stop_at_the_first_problem(space):
    answer = space.run("SELECT 1; SELECT x FROM nowhere; SELECT 2", "school")
    assert answer["error"] and answer["steps"] == 2 and answer["waiting"] == 1


def test_transactions(space):
    assert space.run("START TRANSACTION", "school")["open"]
    answer = space.run("DELETE FROM marks WHERE student_id = 1", "school")
    assert answer["open"] and answer["affected"] == 2
    assert not space.run("ROLLBACK", "school")["open"]
    assert rows(space, space.run("SELECT COUNT(*) FROM marks", "school")) == [["12"]]


def test_sorting_and_finding(space):
    answer = space.run("SELECT * FROM students", "school")
    result = space.results[answer["result"]["id"]]
    result.arrange([4, "up"], "")
    assert result.part(0, 2)[0][4] is None and result.part(1, 1)[0][4] == "Jeddah"
    assert result.arrange([2, "down"], "jeddah") == 3 and result.part(0, 1)[0][1] == "Student H"
    assert result.arrange(None, "") == 8
    assert result.text(0, 0, [1, 4]) == "name\tcity\r\nStudent A\tJeddah\r\n"


def test_history_keeps_no_passwords(space):
    space.run("SELECT 1"); space.run("CREATE USER a IDENTIFIED BY 'secret'")
    assert [one["query"] for one in space.history] == ["SELECT 1"]


def test_other_databases(space):
    space.run("CREATE DATABASE mine"); space.run("CREATE TABLE mine.a (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(10) DEFAULT 'x') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
    answer = space.run("INSERT INTO mine.a (name) VALUES ('one'), ('two')")
    assert [one[2] for one in changed(space, answer)] == [["1", "one"], ["2", "two"]]
    assert space.run("DROP DATABASE mine", sure=True)["shape"] and "mine" not in space.about()["databases"]
    assert space.run("SELECT * FROM students")["error"]["original"].startswith("1046")


def test_a_table_of_another_database(space):
    text = "SELECT p.name FROM school.planets p"
    said = space.run(text, "school")["error"]
    assert said["title"] == "There is no table called planets in school." and said["help"] == "There is one in space."
    assert text[slice(*said["at"])] == "school.planets" and said["fix"] == "space.planets"
    assert text[:said["at"][0]] + said["fix"] + text[said["at"][1]:] == "SELECT p.name FROM space.planets p"
    said = space.run("SELECT * FROM studnts", "school")["error"]
    assert said["help"] == "Did you mean students?" and said["fix"] == "students"
    said = space.run("SELECT * FROM zzz", "school")["error"]
    assert said["fix"] == "" and "on the left" in said["help"]


def test_a_misspelled_word_is_put_right(space):
    text = "SELECT * FORM planets"
    said = space.run(text, "space")["error"]
    fixed = text[:said["at"][0]] + said["fix"] + text[said["at"][1]:]
    assert fixed == "SELECT * FROM planets"


def test_dates(space):
    answer = space.run("UPDATE missions SET launched = '1977-08-21' WHERE id = 1", "space")
    changed = space.results[answer["changes"][0]["id"]].part(0, 5)
    assert changed[0][1][1] == "1977-08-20" and changed[0][2][1] == "1977-08-21"
    space.run("CREATE TABLE visits (id INT PRIMARY KEY, at DATETIME, day DATE)", "space")
    space.run("INSERT INTO visits VALUES (1, '2026-12-26 21:05:00', '2026-12-26'), (2, NULL, 'some day')", "space")
    answer = space.run("SELECT at, day FROM visits", "space")
    assert space.results[answer["result"]["id"]].part(0, 5) == [["2026-12-26 21:05:00", "2026-12-26"], [None, "some day"]]


def test_names_that_only_sqlite_reserves(space):
    answer = space.run("SELECT NULL AS nothing, id AS transaction FROM planets LIMIT 1", "space")
    assert answer["result"]["names"] == ["nothing", "transaction"]
    assert space.run("SELECT nothing here FROM planets WHERE", "space")["error"]["fix"] == ""


def test_copying_changes(space):
    answer = space.run("UPDATE planets SET moons = NULL WHERE id > 7", "space")
    one = space.results[answer["changes"][0]["id"]]
    assert one.text(columns=[1, 4]) == "name\tmoons\r\nNeptune\t16 → NULL\r\n"
    assert one.cell(0, 4) == ["16", None] and one.cell(0, 1) == "Neptune"
    gone = space.run("DELETE FROM missions WHERE id = 1", "space")
    one = space.results[gone["changes"][0]["id"]]
    assert one.text(names=False).startswith("1\t") and "→" not in one.text()


@pytest.mark.parametrize("text", ["SELECT SLEEP(9)", "SELECT COUNT(*) FROM readings a JOIN readings b ON a.light < b.light", "SELECT 1; SELECT SLEEP(9); SELECT SLEEP(9)"])
def test_closing_under_a_query(text):
    """Another connection is opened while a query runs. SQLite would crash if it were closed right away."""
    own, answers = Workspace(Demo()), []
    at_work = threading.Thread(target=lambda: answers.append(own.run(text, "space")))
    start = time.perf_counter()
    at_work.start()
    time.sleep(0.15)
    asking = threading.Thread(target=lambda: answers.append(_problem(own.link.databases)))
    asking.start()
    own.link.close()
    at_work.join(5)
    asking.join(5)
    assert not at_work.is_alive() and not asking.is_alive() and time.perf_counter() - start < 2
    assert "error" in next(one for one in answers if isinstance(one, dict))


def _problem(ask):
    try:
        return ask()
    except Problem as problem:
        return problem


def test_a_stop_does_not_hit_the_questions_on_the_side():
    link, wrong = Demo(), []

    def ask():
        for _ in range(60):
            try:
                assert link.databases() == ["school", "shop", "space"] and len(link.schema("school")["tables"]) == 3
            except Exception as error:
                wrong.append(error)

    asking = threading.Thread(target=ask)
    asking.start()
    while asking.is_alive():
        link.stop()
        time.sleep(0.002)
    assert not wrong
