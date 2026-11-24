from __future__ import annotations

import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash


def connect_database(path: str | Path) -> sqlite3.Connection:
    """创建一个配置一致的独立连接。后续并发测试也复用此入口。"""

    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(
        f"PRAGMA busy_timeout = {int(current_app.config['DATABASE_BUSY_TIMEOUT_MS'])}"
    )
    return connection


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect_database(current_app.config["DATABASE"])
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db() -> None:
    """幂等创建模式并补齐课程演示账户，不删除或覆盖已有数据。"""

    connection = get_db()
    schema_path = Path(__file__).with_name("schema.sql")
    connection.executescript(schema_path.read_text(encoding="utf-8"))

    demo_users = (
        ("student", generate_password_hash("student123"), "student"),
        ("admin", generate_password_hash("admin123"), "admin"),
    )
    connection.executemany(
        """
        INSERT OR IGNORE INTO users (username, password_hash, role)
        VALUES (?, ?, ?)
        """,
        demo_users,
    )
    connection.commit()


@click.command("init-db")
@with_appcontext
def init_db_command() -> None:
    """创建数据库模式并插入幂等演示数据。"""

    init_db()
    click.echo("数据库已初始化；已有数据保持不变。")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
