from datetime import date, datetime

from flask import Blueprint, request
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute, transaction
from responses import ok, fail
from routes.auth import roles_required

# The "room" for everything about equipment repairs and servicing
maintenance_bp = Blueprint("maintenance", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")
VALID_TYPES = ("Preventive", "Corrective", "Calibration")

# One SELECT used by several doors. The JOIN brings the equipment's NAME.
# LEFT JOIN for the person, because performed_by can be empty.
BASE_SELECT = (
    "SELECT m.*, e.equipment_name, u.full_name AS performed_by_name "
    "FROM EQ_MAINTENANCE m "
    "JOIN EQUIPMENT e ON m.equipment_id = e.equipment_id "
    "LEFT JOIN USERS u ON m.performed_by = u.user_id "
)


def parse_date(text):
    """Turns text like '2026-11-05' into a date. Returns None if it doesn't look right."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def check_cost(raw):
    """
    Returns (cost, error_message). An empty cost gives (None, None).
    """
    if raw is None or raw == "":
        return None, None
    try:
        cost = float(raw)
    except (TypeError, ValueError):
        return None, "cost must be a number"
    if cost < 0:
        return None, "cost cannot be negative"
    return cost, None


def maintenance_db_fail(e, action):
    """Turns scary MySQL rule-breaking errors into friendly messages."""
    code = e.args[0]
    if code == 1452:  # equipment or person doesn't exist
        return fail("The equipment or the person you gave does not exist.", 400)
    if code == 3819:  # a CHECK rule was broken
        return fail("One of the values breaks a database rule (check the cost and dates).", 400)
    return fail(f"Could not {action} maintenance: {e}", 500)


# Door 1: GET /api/maintenance/  ->  list jobs (optional ?equipment_id=3&status=In Progress)
@maintenance_bp.route("/")
@roles_required(*STAFF_ROLES)
def list_maintenance():
    conditions = []
    params = []

    equipment_id = request.args.get("equipment_id", type=int)
    if equipment_id is not None:
        conditions.append("m.equipment_id = %s")
        params.append(equipment_id)

    status = request.args.get("status")
    if status:
        conditions.append("m.status = %s")
        params.append(status)

    sql = BASE_SELECT
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY m.start_date DESC, m.maintenance_id DESC"

    try:
        return ok(fetch_all(sql, tuple(params)))
    except Exception as e:
        return fail(f"Could not load maintenance jobs: {e}", 500)


# Door 2: GET /api/maintenance/2  ->  show ONE job
@maintenance_bp.route("/<int:maintenance_id>")
@roles_required(*STAFF_ROLES)
def get_maintenance(maintenance_id):
    try:
        row = fetch_one(BASE_SELECT + "WHERE m.maintenance_id = %s", (maintenance_id,))
        if row is None:
            return fail("Maintenance job not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load maintenance job: {e}", 500)


# Door 3: POST /api/maintenance/  ->  schedule a job (or start it right away)
@maintenance_bp.route("/", methods=["POST"])
@roles_required(*STAFF_ROLES)
def create_maintenance():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    missing = [f for f in ("equipment_id", "maint_type", "start_date") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    if data["maint_type"] not in VALID_TYPES:
        return fail("maint_type must be one of: " + ", ".join(VALID_TYPES), 400)

    start = parse_date(data["start_date"])
    if start is None:
        return fail("start_date must look like 2026-11-05", 400)

    # A new job is either only planned, or already started
    status = data.get("status") or "Scheduled"
    if status not in ("Scheduled", "In Progress"):
        return fail("status must be Scheduled or In Progress when creating a job", 400)

    cost, problem = check_cost(data.get("cost"))
    if problem:
        return fail(problem, 400)

    description = data.get("description")
    if description is not None and len(description) > 255:
        return fail("description is too long (255 letters at most)", 400)

    try:
        # All-or-nothing: the job card and the machine's status go together
        with transaction() as cur:
            # Lock the equipment's row while we decide
            cur.execute(
                "SELECT status FROM EQUIPMENT WHERE equipment_id = %s FOR UPDATE",
                (data["equipment_id"],),
            )
            equipment = cur.fetchone()
            if equipment is None:
                return fail("Equipment not found", 404)
            if equipment["status"] == "Retired":
                return fail("Retired equipment can't be maintained", 409)

            if status == "In Progress":
                cur.execute(
                    "SELECT COUNT(*) AS n FROM EQ_MAINTENANCE "
                    "WHERE equipment_id = %s AND status = 'In Progress'",
                    (data["equipment_id"],),
                )
                if cur.fetchone()["n"] > 0:
                    return fail("This equipment already has a maintenance in progress", 409)
                cur.execute(
                    "UPDATE EQUIPMENT SET status = 'Under Maintenance' WHERE equipment_id = %s",
                    (data["equipment_id"],),
                )

            cur.execute(
                "INSERT INTO EQ_MAINTENANCE (equipment_id, performed_by, maint_type, "
                "description, start_date, cost, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    data["equipment_id"],
                    data.get("performed_by"),
                    data["maint_type"],
                    description,
                    start,
                    cost or 0,
                    status,
                ),
            )
            new_id = cur.lastrowid
        return ok({"maintenance_id": new_id, "message": f"Maintenance {status.lower()}"})
    except IntegrityError as e:
        return maintenance_db_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create maintenance: {e}", 500)


# Door 4: POST /api/maintenance/2/start  ->  the machine goes into the repair shop
@maintenance_bp.route("/<int:maintenance_id>/start", methods=["POST"])
@roles_required(*STAFF_ROLES)
def start_maintenance(maintenance_id):
    try:
        with transaction() as cur:
            cur.execute(
                "SELECT maintenance_id, equipment_id, status FROM EQ_MAINTENANCE "
                "WHERE maintenance_id = %s FOR UPDATE",
                (maintenance_id,),
            )
            job = cur.fetchone()
            if job is None:
                return fail("Maintenance job not found", 404)
            if job["status"] != "Scheduled":
                return fail(f"A {job['status']} job can't be started", 409)

            cur.execute(
                "SELECT status FROM EQUIPMENT WHERE equipment_id = %s FOR UPDATE",
                (job["equipment_id"],),
            )
            equipment = cur.fetchone()
            if equipment["status"] == "Retired":
                return fail("Retired equipment can't be maintained", 409)

            cur.execute(
                "SELECT COUNT(*) AS n FROM EQ_MAINTENANCE "
                "WHERE equipment_id = %s AND status = 'In Progress'",
                (job["equipment_id"],),
            )
            if cur.fetchone()["n"] > 0:
                return fail("This equipment already has a maintenance in progress", 409)

            # The two changes that must go together
            cur.execute(
                "UPDATE EQ_MAINTENANCE SET status = 'In Progress' WHERE maintenance_id = %s",
                (maintenance_id,),
            )
            cur.execute(
                "UPDATE EQUIPMENT SET status = 'Under Maintenance' WHERE equipment_id = %s",
                (job["equipment_id"],),
            )
        return ok({"maintenance_id": maintenance_id, "message": "Maintenance started"})
    except Exception as e:
        return fail(f"Could not start maintenance: {e}", 500)


# Door 5: POST /api/maintenance/2/complete  ->  the machine is repaired
# Optional body: {"end_date": "2026-11-06", "cost": 1800}
@maintenance_bp.route("/<int:maintenance_id>/complete", methods=["POST"])
@roles_required(*STAFF_ROLES)
def complete_maintenance(maintenance_id):
    data = request.get_json(silent=True) or {}

    if data.get("end_date"):
        end = parse_date(data["end_date"])
        if end is None:
            return fail("end_date must look like 2026-11-06", 400)
    else:
        end = date.today()

    cost, problem = check_cost(data.get("cost"))
    if problem:
        return fail(problem, 400)

    try:
        with transaction() as cur:
            cur.execute(
                "SELECT maintenance_id, status, start_date FROM EQ_MAINTENANCE "
                "WHERE maintenance_id = %s FOR UPDATE",
                (maintenance_id,),
            )
            job = cur.fetchone()
            if job is None:
                return fail("Maintenance job not found", 404)
            if job["status"] != "In Progress":
                return fail("Only an In Progress job can be completed", 409)
            if end < job["start_date"]:
                return fail("end_date can't be before the start_date", 400)

            # COALESCE keeps the old cost when no new cost was sent.
            # MySQL's trigger then puts the equipment back to Available by itself.
            cur.execute(
                "UPDATE EQ_MAINTENANCE SET status = 'Completed', end_date = %s, "
                "cost = COALESCE(%s, cost) WHERE maintenance_id = %s",
                (end, cost, maintenance_id),
            )
        return ok({"maintenance_id": maintenance_id, "message": "Maintenance completed"})
    except IntegrityError as e:
        return maintenance_db_fail(e, "complete")
    except Exception as e:
        return fail(f"Could not complete maintenance: {e}", 500)


# Door 6: DELETE /api/maintenance/2  ->  remove a job that is only Scheduled (Admin only)
@maintenance_bp.route("/<int:maintenance_id>", methods=["DELETE"])
@roles_required("Admin")
def delete_maintenance(maintenance_id):
    try:
        row = fetch_one(
            "SELECT status FROM EQ_MAINTENANCE WHERE maintenance_id = %s",
            (maintenance_id,),
        )
        if row is None:
            return fail("Maintenance job not found", 404)
        if row["status"] != "Scheduled":
            return fail("Only a Scheduled job can be deleted. Started or finished jobs are kept as history.", 409)

        execute("DELETE FROM EQ_MAINTENANCE WHERE maintenance_id = %s", (maintenance_id,))
        return ok({"maintenance_id": maintenance_id, "message": "Maintenance job deleted"})
    except Exception as e:
        return fail(f"Could not delete maintenance job: {e}", 500)