from flask import Blueprint, request, session
from db import fetch_all, fetch_one
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for the dashboard (the principal's notice board)
dashboard_bp = Blueprint("dashboard", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")
VALID_ACTIONS = ("INSERT", "UPDATE", "DELETE")


# Door 1: GET /api/dashboard/summary  ->  the headline numbers (Admin / Lab Staff)
@dashboard_bp.route("/summary")
@roles_required(*STAFF_ROLES)
def summary():
    try:
        # The view is one row of counts, calculated fresh each time
        row = fetch_one("SELECT * FROM VW_DASHBOARD_SUMMARY")
        return ok(row)
    except Exception as e:
        return fail(f"Could not load the summary: {e}", 500)


# Door 2: GET /api/dashboard/alerts  ->  things that need attention (Admin / Lab Staff)
#         optional: ?days=30  (how far ahead to look for expiring chemicals)
@dashboard_bp.route("/alerts")
@roles_required(*STAFF_ROLES)
def alerts():
    days = request.args.get("days", 30, type=int)
    if days < 0 or days > 3650:
        return fail("days must be between 0 and 3650", 400)

    try:
        low_stock_chemicals = fetch_all(
            "SELECT * FROM VW_LOW_STOCK_CHEMICALS ORDER BY quantity"
        )

        # Expired chemicals AND chemicals that will expire within the next `days` days
        expiring_chemicals = fetch_all(
            "SELECT c.chemical_id, c.chemical_name, l.lab_name, c.quantity, c.unit, "
            "c.expiry_date, (c.expiry_date < CURDATE()) AS already_expired "
            "FROM CHEMICALS c JOIN LABS l ON c.lab_id = l.lab_id "
            "WHERE c.expiry_date IS NOT NULL "
            "AND c.expiry_date <= DATE_ADD(CURDATE(), INTERVAL %s DAY) "
            "ORDER BY c.expiry_date",
            (days,),
        )

        low_stock_consumables = fetch_all(
            "SELECT c.consumable_id, c.item_name, l.lab_name, c.stock_qty, c.unit, "
            "c.reorder_level "
            "FROM CONSUMABLES c JOIN LABS l ON c.lab_id = l.lab_id "
            "WHERE c.stock_qty <= c.reorder_level ORDER BY c.stock_qty"
        )

        equipment_under_maintenance = fetch_all(
            "SELECT e.equipment_id, e.equipment_name, l.lab_name "
            "FROM EQUIPMENT e JOIN LABS l ON e.lab_id = l.lab_id "
            "WHERE e.status = 'Under Maintenance' ORDER BY e.equipment_name"
        )

        return ok(
            {
                "days": days,
                "low_stock_chemicals": low_stock_chemicals,
                "expiring_chemicals": expiring_chemicals,
                "low_stock_consumables": low_stock_consumables,
                "equipment_under_maintenance": equipment_under_maintenance,
            }
        )
    except Exception as e:
        return fail(f"Could not load the alerts: {e}", 500)


# Door 3: GET /api/dashboard/active-bookings  ->  running now or coming up
#         optional: ?equipment_id=1
@dashboard_bp.route("/active-bookings")
@login_required
def active_bookings():
    equipment_id = request.args.get("equipment_id", type=int)
    try:
        if equipment_id is None:
            rows = fetch_all("SELECT * FROM VW_ACTIVE_BOOKINGS ORDER BY start_time")
        else:
            rows = fetch_all(
                "SELECT * FROM VW_ACTIVE_BOOKINGS WHERE equipment_id = %s ORDER BY start_time",
                (equipment_id,),
            )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load active bookings: {e}", 500)


# Door 4: GET /api/dashboard/me  ->  MY personal board
@dashboard_bp.route("/me")
@login_required
def my_dashboard():
    user_id = session["user_id"]
    try:
        upcoming_bookings = fetch_all(
            "SELECT * FROM VW_ACTIVE_BOOKINGS WHERE user_id = %s ORDER BY start_time",
            (user_id,),
        )
        counts = fetch_one(
            "SELECT "
            "(SELECT COUNT(*) FROM CONSUMABLE_REQUESTS "
            " WHERE requested_by = %s AND status = 'Pending') AS pending_requests, "
            "(SELECT COUNT(*) FROM EXPERIMENT_LOGS WHERE user_id = %s) AS experiments_logged, "
            "(SELECT COUNT(*) FROM CHEMICAL_ISSUES WHERE user_id = %s) AS chemicals_issued",
            (user_id, user_id, user_id),
        )
        return ok(
            {
                "upcoming_bookings": upcoming_bookings,
                "pending_requests": counts["pending_requests"],
                "experiments_logged": counts["experiments_logged"],
                "chemicals_issued": counts["chemicals_issued"],
            }
        )
    except Exception as e:
        return fail(f"Could not load your dashboard: {e}", 500)


# Door 5: GET /api/dashboard/audit-logs  ->  the "who did what" notebook (Admin only)
#         optional: ?table_name=CHEMICAL_ISSUES  ?action=INSERT  ?user_id=3
#                   ?limit=50 (1 to 200)  ?offset=0
@dashboard_bp.route("/audit-logs")
@roles_required("Admin")
def audit_logs():
    limit = request.args.get("limit", 50, type=int)
    offset = request.args.get("offset", 0, type=int)
    if limit < 1 or limit > 200:
        return fail("limit must be between 1 and 200", 400)
    if offset < 0:
        return fail("offset can't be negative", 400)

    conditions = []
    params = []

    table_name = request.args.get("table_name")
    if table_name:
        conditions.append("a.table_name = %s")
        params.append(table_name.strip())

    action = request.args.get("action")
    if action:
        action = action.strip().upper()
        if action not in VALID_ACTIONS:
            return fail("action must be one of: " + ", ".join(VALID_ACTIONS), 400)
        conditions.append("a.action = %s")
        params.append(action)

    user_id = request.args.get("user_id", type=int)
    if user_id is not None:
        conditions.append("a.changed_by = %s")
        params.append(user_id)

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions) + " "

    try:
        total = fetch_one("SELECT COUNT(*) AS n FROM AUDIT_LOGS a " + where, tuple(params))["n"]

        # LEFT JOIN: changed_by can be empty (for example, if that user was removed)
        rows = fetch_all(
            "SELECT a.*, u.full_name AS changed_by_name "
            "FROM AUDIT_LOGS a LEFT JOIN USERS u ON a.changed_by = u.user_id "
            + where
            + "ORDER BY a.audit_id DESC LIMIT %s OFFSET %s",
            tuple(params) + (limit, offset),
        )
        return ok({"total": total, "limit": limit, "offset": offset, "logs": rows})
    except Exception as e:
        return fail(f"Could not load the audit log: {e}", 500)