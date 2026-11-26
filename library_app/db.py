from __future__ import annotations

import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from .catalog import fold_search_text, normalize_isbn


_DEMO_BOOKS = (
    ("软件项目管理导论（课程演示）", "课程项目组", "978-7-300-00001-5"),
    ("数据库系统基础（课程演示）", "课程项目组", "978-7-300-00002-2"),
    ("Python Web 开发（课程演示）", "示例作者 A", "978-7-300-00003-9"),
    ("信息系统分析（课程演示）", "示例作者 B", "978-7-300-00004-6"),
    ("Library Algorithms (Demo)", "Demo Author", "978-7-300-00005-3"),
    ("Operating Systems Lab (Demo)", "Demo Author", "978-7-300-00006-0"),
    ("Software Testing Practice (Demo)", "Example Team", "978-7-300-00007-7"),
    ("Web Application Security (Demo)", "Example Team", "978-7-300-00008-4"),
)

_DEMO_COPIES = (
    ("9787300000015", "DEMO-001-A", 1),
    ("9787300000015", "DEMO-001-B", 1),
    ("9787300000015", "DEMO-001-C", 0),
    ("9787300000022", "DEMO-002-A", 1),
    ("9787300000022", "DEMO-002-B", 1),
    ("9787300000039", "DEMO-003-A", 1),
)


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
        ("student2", generate_password_hash("student2123"), "student"),
        ("student3", generate_password_hash("student3123"), "student"),
    )
    connection.executemany(
        """
        INSERT OR IGNORE INTO users (username, password_hash, role)
        VALUES (?, ?, ?)
        """,
        demo_users,
    )
    connection.executemany(
        """
        INSERT INTO books (
            title, author, isbn, normalized_isbn, search_title, search_author
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(normalized_isbn) DO NOTHING
        """,
        (
            (
                title,
                author,
                isbn,
                normalize_isbn(isbn),
                fold_search_text(title),
                fold_search_text(author),
            )
            for title, author, isbn in _DEMO_BOOKS
        ),
    )
    connection.executemany(
        """
        INSERT INTO copies (book_id, barcode, is_active)
        SELECT id, ?, ?
        FROM books
        WHERE normalized_isbn = ?
        ON CONFLICT(barcode) DO NOTHING
        """,
        (
            (barcode, is_active, normalized_isbn)
            for normalized_isbn, barcode, is_active in _DEMO_COPIES
        ),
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
