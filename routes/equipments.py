from flask import Blueprint, request
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about equipment
equipment_bp = Blueprint("equipment", __name__)

# The only 3 words the status column accepts
VALID_STATUS = ("Available", "Under Maintenance", "Retired")


def integrity_fail(e, action):
    """
    One helper that turns scary MySQL rule-breaking errors into
    friendly messages. Every door below uses it.
    """
    code = e.args[0]
    if code == 1062:  # duplicate value in a UNIQUE column
        return fail("This serial number is already used by another equipment.", 409)
    if code == 1452:  # foreign key points to something that doesn't exist
        return fail("The lab or supplier you gave does not exist.", 400)
    if code == 1451:  # other records still depend on this row
        return fail(
            "This equipment can't be deleted because bookings, maintenance "
            "or experiment records are still linked to it.",
            409,
        )
    return fail(f"Could not {action} equipment: {e}", 500)


# Door 1: GET /api/equipment/  ->  list all equipment  (any logged-in person)
@equipment_bp.route("/")
@login_required
def list_equipment():
    try:
        rows = fetch_all(
            "SELECT e.*, l.lab_name "
            "FROM EQUIPMENT e JOIN LABS l ON e.lab_id = l.lab_id "
            "ORDER BY e.equipment_id"
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load equipment: {e}", 500)


# Door 2: GET /api/equipment/2  ->  show ONE equipment  (any logged-in person)
@equipment_bp.route("/<int:equipment_id>")
@login_required
def get_equipment(equipment_id):
    try:
        row = fetch_one(
            "SELECT e.*, l.lab_name "
            "FROM EQUIPMENT e JOIN LABS l ON e.lab_id = l.lab_id "
            "WHERE e.equipment_id = %s",
            (equipment_id,),
        )
        if row is None:
            return fail("Equipment not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load equipment: {e}", 500)


# Door 3: POST /api/equipment/  ->  add NEW equipment  (Admin or Lab Staff)
@equipment_bp.route("/", methods=["POST"])
@roles_required("Admin", "Lab Staff")
def create_equipment():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    missing = [f for f in ("lab_id", "equipment_name", "serial_no") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    # status is optional, but if given it must be one of the 3 allowed words
    status = data.get("status") or "Available"
    if status not in VALID_STATUS:
        return fail("status must be one of: " + ", ".join(VALID_STATUS), 400)

    try:
        new_id = execute(
            "INSERT INTO EQUIPMENT (lab_id, supplier_id, equipment_name, model, "
            "serial_no, category, purchase_date, purchase_cost, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                data["lab_id"],
                data.get("supplier_id"),
                data["equipment_name"],
                data.get("model"),
                data["serial_no"],
                data.get("category"),
                data.get("purchase_date"),
                data.get("purchase_cost") or 0,
                status,
            ),
        )
        return ok({"equipment_id": new_id})
    except IntegrityError as e:
        return integrity_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create equipment: {e}", 500)


# Door 4: PUT /api/equipment/3  ->  CHANGE ONE equipment  (Admin or Lab Staff)
@equipment_bp.route("/<int:equipment_id>", methods=["PUT"])
@roles_required("Admin", "Lab Staff")
def update_equipment(equipment_id):
    data = request.get_json(silent=True) or {}

    # 1. Check the package has the important things inside
    missing = [f for f in ("lab_id", "equipment_name", "serial_no") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    status = data.get("status") or "Available"
    if status not in VALID_STATUS:
        return fail("status must be one of: " + ", ".join(VALID_STATUS), 400)

    try:
        # 2. Does this equipment even exist?
        existing = fetch_one(
            "SELECT equipment_id FROM EQUIPMENT WHERE equipment_id = %s",
            (equipment_id,),
        )
        if existing is None:
            return fail("Equipment not found", 404)

        # 3. Change it
        execute(
            "UPDATE EQUIPMENT SET lab_id = %s, supplier_id = %s, equipment_name = %s, "
            "model = %s, serial_no = %s, category = %s, purchase_date = %s, "
            "purchase_cost = %s, status = %s WHERE equipment_id = %s",
            (
                data["lab_id"],
                data.get("supplier_id"),
                data["equipment_name"],
                data.get("model"),
                data["serial_no"],
                data.get("category"),
                data.get("purchase_date"),
                data.get("purchase_cost") or 0,
                status,
                equipment_id,
            ),
        )
        return ok({"equipment_id": equipment_id, "message": "Equipment updated"})
    except IntegrityError as e:
        return integrity_fail(e, "update")
    except Exception as e:
        return fail(f"Could not update equipment: {e}", 500)


# Door 5: DELETE /api/equipment/3  ->  REMOVE one equipment  (Admin only)
@equipment_bp.route("/<int:equipment_id>", methods=["DELETE"])
@roles_required("Admin")
def delete_equipment(equipment_id):
    try:
        # 1. Does this equipment even exist?
        existing = fetch_one(
            "SELECT equipment_id FROM EQUIPMENT WHERE equipment_id = %s",
            (equipment_id,),
        )
        if existing is None:
            return fail("Equipment not found", 404)

        # 2. Remove it
        execute("DELETE FROM EQUIPMENT WHERE equipment_id = %s", (equipment_id,))
        return ok({"equipment_id": equipment_id, "message": "Equipment deleted"})
    except IntegrityError as e:
        return integrity_fail(e, "delete")
    except Exception as e:
        return fail(f"Could not delete equipment: {e}", 500)