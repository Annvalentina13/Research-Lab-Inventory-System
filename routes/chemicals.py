from datetime import datetime

from flask import Blueprint, request
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about chemicals
chemicals_bp = Blueprint("chemicals", __name__)

# The same SELECT is used by several doors, so we keep it in one place.
# JOIN brings the lab's NAME instead of just the lab number.
BASE_SELECT = (
    "SELECT c.*, l.lab_name "
    "FROM CHEMICALS c JOIN LABS l ON c.lab_id = l.lab_id "
)


def integrity_fail(e, action):
    """Turns scary MySQL rule-breaking errors into friendly messages."""
    code = e.args[0]
    if code == 1062:  # duplicate value in a UNIQUE column
        return fail("This chemical already exists (same CAS number).", 409)
    if code == 1452:  # foreign key points to something that doesn't exist
        return fail("The lab or supplier you gave does not exist.", 400)
    if code == 1451:  # other records still depend on this row
        return fail(
            "This chemical can't be deleted because issue records "
            "are still linked to it.",
            409,
        )
    if code == 3819:  # a CHECK rule was broken
        return fail("One of the values breaks a database rule (check the numbers).", 400)
    return fail(f"Could not {action} chemical: {e}", 500)


def check_numbers_and_date(data):
    """
    Checks quantity, reorder_level and expiry_date.
    Returns (quantity, reorder_level, error_message).
    If everything is fine, error_message is None.
    """
    values = []
    for field, default in (("quantity", 0), ("reorder_level", 10)):
        raw = data.get(field)
        if raw is None or raw == "":
            values.append(default)
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            return None, None, f"{field} must be a number"
        if number < 0:
            return None, None, f"{field} cannot be negative"
        values.append(number)

    expiry = data.get("expiry_date")
    if expiry:
        try:
            datetime.strptime(expiry, "%Y-%m-%d")
        except (TypeError, ValueError):
            return None, None, "expiry_date must look like 2027-12-31"

    return values[0], values[1], None


# Door 1: GET /api/chemicals/  ->  list all chemicals  (any logged-in person)
@chemicals_bp.route("/")
@login_required
def list_chemicals():
    try:
        rows = fetch_all(BASE_SELECT + "ORDER BY c.chemical_id")
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load chemicals: {e}", 500)


# Door 2: GET /api/chemicals/low-stock  ->  running out  (any logged-in person)
@chemicals_bp.route("/low-stock")
@login_required
def low_stock():
    try:
        rows = fetch_all(
            BASE_SELECT
            + "WHERE c.quantity <= c.reorder_level ORDER BY c.quantity"
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load low-stock chemicals: {e}", 500)


# Door 3: GET /api/chemicals/expiring?days=30  ->  expired or expiring soon
#         (any logged-in person)
@chemicals_bp.route("/expiring")
@login_required
def expiring():
    days = request.args.get("days", 30, type=int)
    try:
        rows = fetch_all(
            BASE_SELECT
            + "WHERE c.expiry_date IS NOT NULL "
            "AND c.expiry_date <= DATE_ADD(CURDATE(), INTERVAL %s DAY) "
            "ORDER BY c.expiry_date",
            (days,),
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load expiring chemicals: {e}", 500)


# Door 4: GET /api/chemicals/2  ->  show ONE chemical  (any logged-in person)
@chemicals_bp.route("/<int:chemical_id>")
@login_required
def get_chemical(chemical_id):
    try:
        row = fetch_one(BASE_SELECT + "WHERE c.chemical_id = %s", (chemical_id,))
        if row is None:
            return fail("Chemical not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load chemical: {e}", 500)


# Door 5: POST /api/chemicals/  ->  add a NEW chemical  (Admin or Lab Staff)
@chemicals_bp.route("/", methods=["POST"])
@roles_required("Admin", "Lab Staff")
def create_chemical():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    missing = [f for f in ("lab_id", "chemical_name", "cas_number") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    quantity, reorder_level, problem = check_numbers_and_date(data)
    if problem:
        return fail(problem, 400)

    try:
        new_id = execute(
            "INSERT INTO CHEMICALS (lab_id, supplier_id, chemical_name, cas_number, "
            "formula, hazard_class, quantity, unit, reorder_level, expiry_date, "
            "storage_location) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                data["lab_id"],
                data.get("supplier_id"),
                data["chemical_name"],
                data["cas_number"],
                data.get("formula"),
                data.get("hazard_class") or "None",
                quantity,
                data.get("unit") or "g",
                reorder_level,
                data.get("expiry_date") or None,
                data.get("storage_location"),
            ),
        )
        return ok({"chemical_id": new_id})
    except IntegrityError as e:
        return integrity_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create chemical: {e}", 500)


# Door 6: PUT /api/chemicals/3  ->  CHANGE ONE chemical  (Admin or Lab Staff)
@chemicals_bp.route("/<int:chemical_id>", methods=["PUT"])
@roles_required("Admin", "Lab Staff")
def update_chemical(chemical_id):
    data = request.get_json(silent=True) or {}

    # 1. Check the package has the important things inside
    missing = [f for f in ("lab_id", "chemical_name", "cas_number") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    quantity, reorder_level, problem = check_numbers_and_date(data)
    if problem:
        return fail(problem, 400)

    try:
        # 2. Does this chemical even exist?
        existing = fetch_one(
            "SELECT chemical_id FROM CHEMICALS WHERE chemical_id = %s",
            (chemical_id,),
        )
        if existing is None:
            return fail("Chemical not found", 404)

        # 3. Change it
        execute(
            "UPDATE CHEMICALS SET lab_id = %s, supplier_id = %s, chemical_name = %s, "
            "cas_number = %s, formula = %s, hazard_class = %s, quantity = %s, "
            "unit = %s, reorder_level = %s, expiry_date = %s, storage_location = %s "
            "WHERE chemical_id = %s",
            (
                data["lab_id"],
                data.get("supplier_id"),
                data["chemical_name"],
                data["cas_number"],
                data.get("formula"),
                data.get("hazard_class") or "None",
                quantity,
                data.get("unit") or "g",
                reorder_level,
                data.get("expiry_date") or None,
                data.get("storage_location"),
                chemical_id,
            ),
        )
        return ok({"chemical_id": chemical_id, "message": "Chemical updated"})
    except IntegrityError as e:
        return integrity_fail(e, "update")
    except Exception as e:
        return fail(f"Could not update chemical: {e}", 500)


# Door 7: DELETE /api/chemicals/3  ->  REMOVE one chemical  (Admin only)
@chemicals_bp.route("/<int:chemical_id>", methods=["DELETE"])
@roles_required("Admin")
def delete_chemical(chemical_id):
    try:
        # 1. Does this chemical even exist?
        existing = fetch_one(
            "SELECT chemical_id FROM CHEMICALS WHERE chemical_id = %s",
            (chemical_id,),
        )
        if existing is None:
            return fail("Chemical not found", 404)

        # 2. Remove it
        execute("DELETE FROM CHEMICALS WHERE chemical_id = %s", (chemical_id,))
        return ok({"chemical_id": chemical_id, "message": "Chemical deleted"})
    except IntegrityError as e:
        return integrity_fail(e, "delete")
    except Exception as e:
        return fail(f"Could not delete chemical: {e}", 500)