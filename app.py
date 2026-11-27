"""
app.py - the main file. Run this to start the backend.
"""
from flask import Flask, render_template

from config import Config
from db import fetch_all, fetch_one
from responses import ok, fail


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # --- The pages (the dining room) ---
    @app.route("/")
    def home():
        return render_template("login.html")

    @app.route("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html")

    @app.route("/labs")
    def labs_page():
        return render_template("labs.html")

    @app.route("/equipment")
    def equipment_page():
        return render_template("equipment.html")

    @app.route("/chemicals")
    def chemicals_page():
        return render_template("chemicals.html")

    @app.route("/bookings")
    def bookings_page():
        return render_template("bookings.html")

    @app.route("/suppliers")
    def suppliers_page():
        return render_template("suppliers.html")

    @app.route("/consumables")
    def consumables_page():
        return render_template("consumables.html")

    @app.route("/experiments")
    def experiments_page():
        return render_template("experiments.html")

    @app.route("/maintenance")
    def maintenance_page():
        return render_template("maintenance.html")

    # NEW: the chemical issues page
    @app.route("/chemical-issues")
    def chemical_issues_page():
        return render_template("chemical_issues.html")

    # --- Health check: proves Flask can talk to MySQL ---
    @app.route("/api/health")
    def health():
        try:
            row = fetch_one(
                "SELECT COUNT(*) AS n FROM information_schema.tables "
                "WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'"
            )
            return ok({"database": "connected", "tables_found": row["n"]})
        except Exception as e:
            return fail(f"Database problem: {e}", 500)

    from routes.auth import auth_bp
    from routes.labs import labs_bp
    from routes.equipments import equipment_bp
    from routes.chemicals import chemicals_bp
    from routes.bookings import bookings_bp
    from routes.maintenance import maintenance_bp
    from routes.chemical_issues import chemical_issues_bp
    from routes.consumables import consumables_bp
    from routes.suppliers import suppliers_bp
    from routes.experiments import experiments_bp
    from routes.dashboard import dashboard_bp
    from routes.users import users_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(labs_bp, url_prefix="/api/labs")
    app.register_blueprint(equipment_bp, url_prefix="/api/equipment")
    app.register_blueprint(chemicals_bp, url_prefix="/api/chemicals")
    app.register_blueprint(bookings_bp, url_prefix="/api/bookings")
    app.register_blueprint(maintenance_bp, url_prefix="/api/maintenance")
    app.register_blueprint(chemical_issues_bp, url_prefix="/api/chemical-issues")
    app.register_blueprint(consumables_bp, url_prefix="/api/consumables")
    app.register_blueprint(suppliers_bp, url_prefix="/api/suppliers")
    app.register_blueprint(experiments_bp, url_prefix="/api/experiments")
    app.register_blueprint(dashboard_bp, url_prefix="/api/dashboard")
    app.register_blueprint(users_bp, url_prefix="/api/users")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)