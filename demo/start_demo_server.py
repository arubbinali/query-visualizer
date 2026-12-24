"""Start a private, throwaway MySQL server with sample data.

It uses the MySQL Server already installed on this computer, but keeps its own
data folder and port, so your real MySQL databases are never touched. It only
accepts connections from this computer, which is why it has no password.

    python demo/start_demo_server.py           start (Ctrl+C stops it)
    python demo/start_demo_server.py --reset   start again from fresh sample data
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import mysql.connector

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
HOST = "127.0.0.1"


def find_mysqld():
    """Look in $MYSQLD, then PATH, then the standard Windows install folder."""
    candidates = [os.environ.get("MYSQLD"), shutil.which("mysqld")]
    root = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "MySQL"
    candidates += sorted(root.glob("MySQL Server */bin/mysqld.exe"), reverse=True)
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    sys.exit("MySQL Server was not found. Install it, or set MYSQLD to the path of mysqld.")


def wait_until_ready(server, port, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server.poll() is not None:
            sys.exit(f"MySQL stopped unexpectedly. Is port {port} already in use?")
        try:
            return mysql.connector.connect(host=HOST, port=port, user="root", password="")
        except mysql.connector.Error:
            time.sleep(0.5)
    server.terminate()
    sys.exit("MySQL did not start in time.")


def seed(connection):
    cursor = connection.cursor()
    cursor.execute("SHOW DATABASES LIKE 'school'")
    if cursor.fetchone() is None:
        for statement in (HERE / "seed.sql").read_text(encoding="utf-8").split(";"):
            if statement.strip():
                cursor.execute(statement)
        connection.commit()
    cursor.close()
    connection.close()


def main():
    parser = argparse.ArgumentParser(description="Start the Query Visualizer demo database.")
    parser.add_argument("--port", type=int, default=3307)
    parser.add_argument("--reset", action="store_true", help="recreate the sample data")
    args = parser.parse_args()

    mysqld = find_mysqld()
    if args.reset and DATA.exists():
        shutil.rmtree(DATA)
    if not DATA.exists():
        print("First run: creating the demo database...")
        subprocess.run([mysqld, "--no-defaults", "--initialize-insecure", f"--datadir={DATA}"], check=True)

    server = subprocess.Popen([
        mysqld, "--no-defaults", f"--datadir={DATA}", f"--port={args.port}",
        f"--bind-address={HOST}", "--mysqlx=OFF",
    ])
    try:
        seed(wait_until_ready(server, args.port))
        print(f"\nDemo server ready on {HOST}:{args.port} (database: school). Press Ctrl+C to stop.")
        server.wait()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=30)


if __name__ == "__main__":
    main()
