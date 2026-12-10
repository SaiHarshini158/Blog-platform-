import os

from flask import Flask, abort, jsonify, render_template, request

from app.extensions import db, login_manager
from app.routes.api import api_bp
from app.routes.auth import auth_bp
from app.routes.blog import blog_bp
from app.seed import register_cli, seed_database_if_empty
from app.utils import estimate_reading_time, generate_csrf_token, render_markdown, validate_csrf_token
from config import Config


def create_app(config_class=Config, auto_seed: bool = True) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(blog_bp)
    app.register_blueprint(api_bp)

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not validate_csrf_token():
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Invalid or missing CSRF token"}), 403
                abort(403)

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": generate_csrf_token,
            "site_name": "Inkwell",
        }

    @app.template_filter("markdown")
    def markdown_filter(text: str):
        return render_markdown(text)

    @app.template_filter("reading_time")
    def reading_time_filter(text: str) -> int:
        return estimate_reading_time(text)

    @app.template_filter("datefmt")
    def datefmt_filter(dt) -> str:
        if not dt:
            return ""
        return dt.strftime("%b %d, %Y")

    @app.errorhandler(403)
    def forbidden(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Forbidden"}), 403
        return render_template("errors/error.html", code=403, title="Access Denied", message="You don't have permission to perform this action."), 403

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found"}), 404
        return render_template("errors/error.html", code=404, title="Page Not Found", message="The story or page you are looking for doesn't exist."), 404

    @app.errorhandler(413)
    def payload_too_large(_err):
        return render_template("errors/error.html", code=413, title="File Too Large", message="Uploaded file exceeds the 4 MB size limit."), 413

    register_cli(app)

    with app.app_context():
        db.create_all()
        if auto_seed and not app.config.get("TESTING", False):
            seed_database_if_empty()

    return app
