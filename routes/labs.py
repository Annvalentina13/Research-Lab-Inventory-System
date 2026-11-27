from flask import Blueprint, request
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about labs
labs_bp = Blueprint("labs", __name__)


def check_capacity(data):
    """
    capacity must be a whole number bigger than 0.
    Returns (capacity, error_message). If all is fine, error_message is None.
    """
    raw = data.get("capacity")
    if raw is None or raw == "":
        return None, "Missing fields: capacity"
    try:
        capacity = int(raw)
    except (TypeError, ValueError):
        return None, "capacity must be a whole number"
    if capacity < 1:
        return None, "capacity must be at least 1"
    return capacity, None


# Door 1: GET /api/labs/  ->  list all labs  (any logged-in person)
@labs_bp.route("/")
@login_required
def list_labs():
    try:
        rows = fetch_all("SELECT * FROM LABS")
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load labs: {e}", 500)


# Door 2: GET /api/labs/2  ->  show ONE lab  (any logged-in person)
@labs_bp.route("/<int:lab_id>")
@login_required
def get_lab(lab_id):
    try:
        row = fetch_one("SELECT * FROM LABS WHERE lab_id = %s", (lab_id,))
        if row is None:
            return fail("Lab not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load lab: {e}", 500)


# Door 3: POST /api/labs/  ->  add a NEW lab  (Admin only)
@labs_bp.route("/", methods=["POST"])
@roles_required("Admin")
def create_lab():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    missing = [f for f in ("lab_name", "room_no", "building") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    capacity, problem = check_capacity(data)
    if problem:
        return fail(problem, 400)

    try:
        new_id = execute(
            "INSERT INTO LABS (lab_name, room_no, building, capacity, incharge_id) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                data["lab_name"],
                data["room_no"],
                data["building"],
                capacity,
                data.get("incharge_id"),
            ),
        )
        return ok({"lab_id": new_id})
    except IntegrityError as e:
        if e.args[0] == 1452:  # incharge_id points to a user that doesn't exist
            return fail("The in-charge person you gave does not exist.", 400)
        return fail(f"Could not create lab: {e}", 500)
    except Exception as e:
        return fail(f"Could not create lab: {e}", 500)


# Door 4: PUT /api/labs/3  ->  CHANGE the details of ONE lab  (Admin only)
@labs_bp.route("/<int:lab_id>", methods=["PUT"])
@roles_required("Admin")
def update_lab(lab_id):
    data = request.get_json(silent=True) or {}

    # 1. Check the package has the important things inside
    missing = [f for f in ("lab_name", "room_no", "building") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    capacity, problem = check_capacity(data)
    if problem:
        return fail(problem, 400)

    try:
        # 2. Does this lab even exist?
        existing = fetch_one("SELECT lab_id FROM LABS WHERE lab_id = %s", (lab_id,))
        if existing is None:
            return fail("Lab not found", 404)

        # 3. Change it
        execute(
            "UPDATE LABS SET lab_name = %s, room_no = %s, building = %s, "
            "capacity = %s, incharge_id = %s WHERE lab_id = %s",
            (
                data["lab_name"],
                data["room_no"],
                data["building"],
                capacity,
                data.get("incharge_id"),
                lab_id,
            ),
        )
        return ok({"lab_id": lab_id, "message": "Lab updated"})
    except IntegrityError as e:
        if e.args[0] == 1452:  # incharge_id points to a user that doesn't exist
            return fail("The in-charge person you gave does not exist.", 400)
        return fail(f"Could not update lab: {e}", 500)
    except Exception as e:
        return fail(f"Could not update lab: {e}", 500)


# Door 5: DELETE /api/labs/3  ->  REMOVE one lab  (Admin only)
@labs_bp.route("/<int:lab_id>", methods=["DELETE"])
@roles_required("Admin")
def delete_lab(lab_id):
    try:
        # 1. Does this lab even exist?
        existing = fetch_one("SELECT lab_id FROM LABS WHERE lab_id = %s", (lab_id,))
        if existing is None:
            return fail("Lab not found", 404)

        # 2. Remove it
        execute("DELETE FROM LABS WHERE lab_id = %s", (lab_id,))
        return ok({"lab_id": lab_id, "message": "Lab deleted"})
    except IntegrityError as e:
        # 1451 = "other records still depend on this lab"
        if e.args[0] == 1451:
            return fail(
                "This lab can't be deleted because it still has equipment, "
                "chemicals or other records linked to it. Remove those first.",
                409,
            )
        return fail(f"Could not delete lab: {e}", 500)
    except Exception as e:
        return fail(f"Could not delete lab: {e}", 500)