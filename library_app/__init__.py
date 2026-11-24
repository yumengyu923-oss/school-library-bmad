from __future__ import annotations

import os
import secrets

from flask import Flask


def create_app(test_config: dict | None = None) -> Flask:
    """创建应用；测试通过 test_config 隔离数据库和密钥。"""

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("LIBRARY_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.path.join(app.instance_path, "library.db"),
        DATABASE_BUSY_TIMEOUT_MS=5000,
    )

    if test_config is not None:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    from . import admin, auth, db, routes

    db.init_app(app)
    auth.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(routes.bp)

    return app
