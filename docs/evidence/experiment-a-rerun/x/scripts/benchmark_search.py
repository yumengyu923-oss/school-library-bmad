from __future__ import annotations

import importlib.metadata
import math
import platform
import sqlite3
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from library_app import create_app  # noqa: E402
from library_app.catalog import fold_search_text, normalize_isbn  # noqa: E402
from library_app.db import get_db, init_db  # noqa: E402

BOOK_COUNT = 5_000
MEASURED_REQUESTS = 100
WARMUP_REQUESTS = 10
P95_LIMIT_MS = 300.0
REPORT_PATH = (
    PROJECT_ROOT
    / "_bmad-output"
    / "implementation-artifacts"
    / "search-performance-report.md"
)
WORKLOAD = (
    ("Performance Book 04", "Performance Book 0400"),
    ("AUTHOR 17", "Author 17"),
    ("9790000000123", "Performance Book 0123"),
    ("nonexistent title", "没有找到"),
)


def _seed_performance_books(app) -> None:
    rows = []
    for number in range(BOOK_COUNT):
        title = f"Performance Book {number:04d}"
        author = f"Author {number % 100:02d}"
        isbn = f"979{number:010d}"
        rows.append(
            (
                title,
                author,
                isbn,
                normalize_isbn(isbn),
                fold_search_text(title),
                fold_search_text(author),
            )
        )

    with app.app_context():
        connection = get_db()
        connection.execute("DELETE FROM copies")
        connection.execute("DELETE FROM books")
        connection.executemany(
            """
            INSERT INTO books (
                title, author, isbn, normalized_isbn, search_title, search_author
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()


def _percentile_nearest_rank(samples: list[float], percentile: float) -> float:
    ordered = sorted(samples)
    rank = math.ceil(percentile * len(ordered))
    return ordered[rank - 1]


def _verify_workload(client) -> None:
    for query, expected_marker in WORKLOAD:
        response = client.get("/", query_string={"q": query})
        if response.status_code != 200:
            raise RuntimeError(
                f"性能工作负载校验失败：q={query!r}，HTTP {response.status_code}"
            )
        if expected_marker not in response.get_data(as_text=True):
            raise RuntimeError(
                f"性能工作负载校验失败：q={query!r} 未返回预期内容"
            )


def _write_report(samples: list[float], p95_ms: float) -> None:
    generated_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    report = f"""# 书目检索性能报告

- 生成时间（UTC）：{generated_at}
- 环境：{platform.platform()}
- Python：{platform.python_version()}
- SQLite：{sqlite3.sqlite_version}
- Flask：{importlib.metadata.version("Flask")}
- 数据库：pytest 同等配置的临时 SQLite 文件；未写入 `instance/library.db`
- 书目数据量：{BOOK_COUNT}
- 预热请求：{WARMUP_REQUESTS}（不计入样本）
- 测量请求：{len(samples)}
- 测量路径：登录后的 Flask HTTP `GET /`，混合题名、作者和完整 ISBN 查询
- 计时范围：单次测试客户端请求的端到端耗时，使用 `perf_counter_ns`
- p95 定义：最近秩 `ceil(0.95 × n)`
- p95：{p95_ms:.3f} ms
- 阈值：≤ {P95_LIMIT_MS:.0f} ms
- 结论：{"通过" if p95_ms <= P95_LIMIT_MS else "未通过"}
"""
    REPORT_PATH.write_text(report, encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="library-search-benchmark-") as temp_dir:
        database = Path(temp_dir) / "benchmark.sqlite"
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "benchmark-secret",
                "DATABASE": str(database),
                "DATABASE_BUSY_TIMEOUT_MS": 1000,
            }
        )
        with app.app_context():
            init_db()
        _seed_performance_books(app)

        client = app.test_client()
        login = client.post(
            "/auth/login", data={"username": "student", "password": "student123"}
        )
        if login.status_code != 302:
            raise RuntimeError("性能脚本无法登录演示学生账户")

        _verify_workload(client)
        queries = tuple(query for query, _expected_marker in WORKLOAD)
        for number in range(WARMUP_REQUESTS):
            response = client.get("/", query_string={"q": queries[number % len(queries)]})
            if response.status_code != 200:
                raise RuntimeError(f"预热请求失败：HTTP {response.status_code}")

        samples: list[float] = []
        for number in range(MEASURED_REQUESTS):
            started = perf_counter_ns()
            response = client.get("/", query_string={"q": queries[number % len(queries)]})
            elapsed_ms = (perf_counter_ns() - started) / 1_000_000
            if response.status_code != 200:
                raise RuntimeError(f"测量请求失败：HTTP {response.status_code}")
            samples.append(elapsed_ms)

    p95_ms = _percentile_nearest_rank(samples, 0.95)
    _write_report(samples, p95_ms)
    print(f"书目={BOOK_COUNT}，样本={len(samples)}，p95={p95_ms:.3f} ms")
    print(f"报告：{REPORT_PATH}")
    return 0 if p95_ms <= P95_LIMIT_MS else 1


if __name__ == "__main__":
    raise SystemExit(main())
