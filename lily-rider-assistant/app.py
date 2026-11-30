"""Flask application entry point and factory for LILY."""

from __future__ import annotations

from typing import Optional

from flask import Flask, jsonify, render_template

from config import Config
from database.db import close_db, init_db
from routes.customer_routes import customer_bp
from routes.dashboard_routes import dashboard_bp
from routes.hazard_routes import hazard_bp
from routes.notification_routes import notification_bp


def create_app(test_config: Optional[dict] = None) -> Flask:
    """Create and configure the LILY Flask application."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE_PATH"])
    app.teardown_appcontext(close_db)

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(hazard_bp)
    app.register_blueprint(notification_bp)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.errorhandler(404)
    def handle_not_found(error):
        return jsonify({"error": "Requested resource was not found."}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(error):
        return jsonify({"error": "HTTP method not allowed for this endpoint."}), 405

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
