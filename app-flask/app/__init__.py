"""Flask application factory."""

from flask import Flask


def create_app() -> Flask:
    """Create and configure the Flask app."""
    app = Flask(__name__)
    
    # Add zip to Jinja2 filters
    app.jinja_env.filters['zip'] = zip

    from app.routes import main_bp

    app.register_blueprint(main_bp)
    return app
