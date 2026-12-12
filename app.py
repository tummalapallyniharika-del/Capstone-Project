from datetime import date

from flask import Flask, redirect, render_template, url_for
from flask_login import LoginManager, current_user

from config import Config
from models import User, add_default_categories, db

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to see this page."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)

    db.init_app(app)
    login_manager.init_app(app)

    from auth import bp as auth_bp
    from transactions import bp as transactions_bp
    blueprints = [auth_bp, transactions_bp]
    from budgets import bp as budgets_bp
    blueprints.append(budgets_bp)
    from dashboard import bp as dashboard_bp
    blueprints.append(dashboard_bp)
    for bp in blueprints:
        app.register_blueprint(bp)

    with app.app_context():
        db.create_all()
        add_default_categories()

    @app.context_processor
    def helpers():
        return {"has_page": lambda endpoint: endpoint in app.view_functions, "today": date.today()}

    @app.template_filter("money")
    def money(value):
        v = float(value or 0)
        return f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"

    @app.route("/")
    def home():
        if current_user.is_authenticated and "dashboard.index" in app.view_functions:
            return redirect(url_for("dashboard.index"))
        return render_template("index.html")

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, message="This page does not exist."), 404

    @app.errorhandler(413)
    def too_large(e):
        return render_template("error.html", code=413, message="The file is too large (maximum 2 MB)."), 413

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
