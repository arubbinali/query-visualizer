CREATE DATABASE IF NOT EXISTS school;
USE school;
CREATE TABLE students (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(50), grade VARCHAR(5), section VARCHAR(3));
INSERT INTO students (name, grade, section) VALUES ('Arub', 'A', '9B'), ('Shariq', 'B', '9A'), ('Ahmad', 'A+', '9C'), ('Zara', 'B+', '9A');
CREATE TABLE employees (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(50), salary INT, department VARCHAR(30));
INSERT INTO employees (name, salary, department) VALUES ('Ali', 5000, 'IT'), ('Sara', 6200, 'HR'), ('Omar', 4800, 'IT');
FLUSH PRIVILEGES;
