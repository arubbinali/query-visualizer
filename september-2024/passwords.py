"""MySQL connection settings.

Nothing secret lives in this file. The defaults match the bundled demo server
(python demo/start_demo_server.py). To use your own server, set these
environment variables before starting the app:

    MYSQL_HOST, MYSQL_PORT, MYSQL_PASSWORD
"""
import os


def password():
    return os.environ.get("MYSQL_PASSWORD", "")


def host():
    return os.environ.get("MYSQL_HOST", "127.0.0.1")


def port():
    return int(os.environ.get("MYSQL_PORT", "3307"))
