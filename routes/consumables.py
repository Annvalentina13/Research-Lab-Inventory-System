import math

from flask import Blueprint, request, session
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute, transaction
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about consumables (gloves, tubes, filter paper...)
consumables_bp = Blueprint("consumables", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")

# SELECT for items. The JOIN brings the lab's NAME.
# low_stock is 1 when the stock is at or below the reorder level.
ITEM_SELECT = (
    "SELECT c.*, l.lab_name, (c.stock_qty <= c.reorder_level) AS low_stock "
    "FROM CONSUMABLES c JOIN LABS l ON c.lab_id = l.lab_id "
)

# SELECT for requests. LEFT JOIN for the reviewer, because a Pending
# request has no reviewer yet.
REQUEST_SELECT = (
    "SELECT r.*, c.item_name, c.unit, "
    "u.full_name AS requested_by_name, v.full_name AS reviewed_by_name "
    "FROM CONSUMABLE_REQUESTS r "
    "JOIN CONSUMABLES c ON r.consumable_id = c.consumable_id "
    "JOIN USERS u ON r.requested_by = u.user_id "
    "LEFT JOIN USERS v ON r.reviewed_by = v.user_id "
)


def check_whole_number(raw, field, minimum=0, default=None):
    """
    Checks that raw is a whole number (like 5, not 2.5 or "abc").
    Returns (value, error_message). If raw is empty and a default is given,
    the default is used.
    """
    if raw is None or raw == "":
        if default is not None:
            return default, None
        return None, f"Missing fields: {field}"
    if isinstance(raw, bool):
        return None, f"{field} must be a whole number"
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return None, f"{field} must be a whole number"
    if not math.isfinite(number) or number != int(number):
        return None, f"{field} must be a whole number"
    value = int(number)
    if value < minimum:
        if minimum == 0:
            return None, f"{field} cannot be negative"
        return None, f"{field} must be at least {minimum}"
    if value > 1000000:
        return None, f"{field} is too large"
    return value, None


def item_db_fail(e, action):
    """Turns scary MySQL rule-breaking errors into friendly messages."""
    code = e.args[0]
    if code == 1062:  # same item name in the same lab
        return fail("This item already exists in this lab.", 409)
    if code == 1452:  # lab or supplier doesn't exist
        return fail("The lab or supplier you gave does not exist.", 400)
    if code == 1451:  # requests still point to this item
        return fail(
            "This item can't be deleted because requests are still linked to it.", 409
        )
    if code == 3819:  # a CHECK rule was broken
        return fail("One of the values breaks a database rule (check the numbers).", 400)
    return fail(f"Could not {action} item: {e}", 500)


# ======================= ITEMS (the shelf) =======================

# Door 1: GET /api/consumables/  ->  list items (optional ?lab_id=1)
@consumables_bp.route("/")
@login_required
def list_items():
    lab_id = request.args.get("lab_id", type=int)
    try:
        if lab_id is None:
            rows = fetch_all(ITEM_SELECT + "ORDER BY c.consumable_id")
        else:
            rows = fetch_all(
                ITEM_SELECT + "WHERE c.lab_id = %s ORDER BY c.consumable_id", (lab_id,)
            )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load items: {e}", 500)


# Door 2: GET /api/consumables/low-stock  ->  running out
@consumables_bp.route("/low-stock")
@login_required
def low_stock_items():
    try:
        rows = fetch_all(
            ITEM_SELECT + "WHERE c.stock_qty <= c.reorder_level ORDER BY c.stock_qty"
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load low-stock items: {e}", 500)


# Door 3: GET /api/consumables/2  ->  show ONE item
@consumables_bp.route("/<int:consumable_id>")
@login_required
def get_item(consumable_id):
    try:
        row = fetch_one(ITEM_SELECT + "WHERE c.consumable_id = %s", (consumable_id,))
        if row is None:
            return fail("Item not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load item: {e}", 500)


# Door 4: POST /api/consumables/  ->  add a NEW item (Admin / Lab Staff)
@consumables_bp.route("/", methods=["POST"])
@roles_required(*STAFF_ROLES)
def create_item():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    missing = [f for f in ("lab_id", "item_name") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    if len(data["item_name"]) > 100:
        return fail("item_name is too long (100 letters at most)", 400)
    unit = data.get("unit") or "pcs"
    if len(unit) > 15:
        return fail("unit is too long (15 letters at most)", 400)

    stock_qty, problem = check_whole_number(data.get("stock_qty"), "stock_qty", 0, default=0)
    if problem:
        return fail(problem, 400)
    reorder_level, problem = check_whole_number(
        data.get("reorder_level"), "reorder_level", 0, default=5
    )
    if problem:
        return fail(problem, 400)

    try:
        new_id = execute(
            "INSERT INTO CONSUMABLES (lab_id, supplier_id, item_name, unit, stock_qty, "
            "reorder_level) VALUES (%s, %s, %s, %s, %s, %s)",
            (
                data["lab_id"],
                data.get("supplier_id"),
                data["item_name"],
                unit,
                stock_qty,
                reorder_level,
            ),
        )
        return ok({"consumable_id": new_id})
    except IntegrityError as e:
        return item_db_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create item: {e}", 500)


# Door 5: PUT /api/consumables/2  ->  CHANGE the details of ONE item
#         (Admin / Lab Staff). The stock is NOT changed here: use /restock.
@consumables_bp.route("/<int:consumable_id>", methods=["PUT"])
@roles_required(*STAFF_ROLES)
def update_item(consumable_id):
    data = request.get_json(silent=True) or {}

    missing = [f for f in ("lab_id", "item_name") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    if len(data["item_name"]) > 100:
        return fail("item_name is too long (100 letters at most)", 400)
    unit = data.get("unit") or "pcs"
    if len(unit) > 15:
        return fail("unit is too long (15 letters at most)", 400)

    reorder_level, problem = check_whole_number(
        data.get("reorder_level"), "reorder_level", 0, default=5
    )
    if problem:
        return fail(problem, 400)

    try:
        existing = fetch_one(
            "SELECT consumable_id FROM CONSUMABLES WHERE consumable_id = %s",
            (consumable_id,),
        )
        if existing is None:
            return fail("Item not found", 404)

        execute(
            "UPDATE CONSUMABLES SET lab_id = %s, supplier_id = %s, item_name = %s, "
            "unit = %s, reorder_level = %s WHERE consumable_id = %s",
            (
                data["lab_id"],
                data.get("supplier_id"),
                data["item_name"],
                unit,
                reorder_level,
                consumable_id,
            ),
        )
        return ok({"consumable_id": consumable_id, "message": "Item updated"})
    except IntegrityError as e:
        return item_db_fail(e, "update")
    except Exception as e:
        return fail(f"Could not update item: {e}", 500)


# Door 6: POST /api/consumables/2/restock  ->  ADD stock (Admin / Lab Staff)
# Body: {"quantity": 20}
@consumables_bp.route("/<int:consumable_id>/restock", methods=["POST"])
@roles_required(*STAFF_ROLES)
def restock_item(consumable_id):
    data = request.get_json(silent=True) or {}

    quantity, problem = check_whole_number(data.get("quantity"), "quantity", 1)
    if problem:
        return fail(problem, 400)

    try:
        existing = fetch_one(
            "SELECT consumable_id FROM CONSUMABLES WHERE consumable_id = %s",
            (consumable_id,),
        )
        if existing is None:
            return fail("Item not found", 404)

        # "stock_qty + quantity" is done by MySQL itself, so it can't erase
        # an approval that happened a moment earlier
        execute(
            "UPDATE CONSUMABLES SET stock_qty = stock_qty + %s WHERE consumable_id = %s",
            (quantity, consumable_id),
        )
        now = fetch_one(
            "SELECT stock_qty, unit FROM CONSUMABLES WHERE consumable_id = %s",
            (consumable_id,),
        )
        return ok(
            {
                "consumable_id": consumable_id,
                "message": "Stock added",
                "stock_qty": now["stock_qty"],
                "unit": now["unit"],
            }
        )
    except Exception as e:
        return fail(f"Could not add stock: {e}", 500)


# Door 7: DELETE /api/consumables/2  ->  REMOVE one item (Admin only)
@consumables_bp.route("/<int:consumable_id>", methods=["DELETE"])
@roles_required("Admin")
def delete_item(consumable_id):
    try:
        existing = fetch_one(
            "SELECT consumable_id FROM CONSUMABLES WHERE consumable_id = %s",
            (consumable_id,),
        )
        if existing is None:
            return fail("Item not found", 404)

        execute("DELETE FROM CONSUMABLES WHERE consumable_id = %s", (consumable_id,))
        return ok({"consumable_id": consumable_id, "message": "Item deleted"})
    except IntegrityError as e:
        return item_db_fail(e, "delete")
    except Exception as e:
        return fail(f"Could not delete item: {e}", 500)


# ======================= REQUESTS (the slips) =======================

# Door 8: POST /api/consumables/requests  ->  ask for items (in MY name)
@consumables_bp.route("/requests", methods=["POST"])
@login_required
def create_request():
    data = request.get_json(silent=True) or {}

    if not data.get("consumable_id"):
        return fail("Missing fields: consumable_id", 400)

    quantity, problem = check_whole_number(data.get("quantity"), "quantity", 1)
    if problem:
        return fail(problem, 400)

    try:
        item = fetch_one(
            "SELECT consumable_id FROM CONSUMABLES WHERE consumable_id = %s",
            (data["consumable_id"],),
        )
        if item is None:
            return fail("Item not found", 404)

        # Stock does NOT change now. It changes only when the request is approved.
        new_id = execute(
            "INSERT INTO CONSUMABLE_REQUESTS (consumable_id, requested_by, quantity) "
            "VALUES (%s, %s, %s)",
            (data["consumable_id"], session["user_id"], quantity),
        )
        return ok({"request_id": new_id, "message": "Request sent for approval"})
    except IntegrityError as e:
        return item_db_fail(e, "create request for")
    except Exception as e:
        return fail(f"Could not create request: {e}", 500)


# Door 9: GET /api/consumables/requests  ->  all requests (Admin / Lab Staff)
#         optional: ?status=Pending  and/or  ?consumable_id=2
@consumables_bp.route("/requests")
@roles_required(*STAFF_ROLES)
def list_requests():
    conditions = []
    params = []

    status = request.args.get("status")
    if status:
        conditions.append("r.status = %s")
        params.append(status)

    consumable_id = request.args.get("consumable_id", type=int)
    if consumable_id is not None:
        conditions.append("r.consumable_id = %s")
        params.append(consumable_id)

    sql = REQUEST_SELECT
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY r.request_date DESC, r.request_id DESC"

    try:
        return ok(fetch_all(sql, tuple(params)))
    except Exception as e:
        return fail(f"Could not load requests: {e}", 500)


# Door 10: GET /api/consumables/requests/mine  ->  only MY requests
@consumables_bp.route("/requests/mine")
@login_required
def my_requests():
    try:
        rows = fetch_all(
            REQUEST_SELECT
            + "WHERE r.requested_by = %s ORDER BY r.request_date DESC, r.request_id DESC",
            (session["user_id"],),
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load your requests: {e}", 500)


# Door 11: GET /api/consumables/requests/2  ->  ONE request (owner, or Admin / Lab Staff)
@consumables_bp.route("/requests/<int:request_id>")
@login_required
def get_request(request_id):
    try:
        row = fetch_one(REQUEST_SELECT + "WHERE r.request_id = %s", (request_id,))
        if row is None:
            return fail("Request not found", 404)
        if row["requested_by"] != session["user_id"] and session.get("role") not in STAFF_ROLES:
            return fail("You can only see your own requests", 403)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load request: {e}", 500)


def review_request(request_id, decision):
    """
    The shared work of approving or rejecting a request.
    decision is 'Approved' or 'Rejected'.
    """
    data = request.get_json(silent=True) or {}
    remarks = data.get("remarks")
    if remarks is not None and len(remarks) > 255:
        return fail("remarks is too long (255 letters at most)", 400)

    result = {"request_id": request_id}
    try:
        # All-or-nothing: the stock going down and the slip being marked go together
        with transaction() as cur:
            # Lock the request while we decide
            cur.execute(
                "SELECT request_id, consumable_id, requested_by, quantity, status "
                "FROM CONSUMABLE_REQUESTS WHERE request_id = %s FOR UPDATE",
                (request_id,),
            )
            req = cur.fetchone()
            if req is None:
                return fail("Request not found", 404)

            if req["requested_by"] == session["user_id"]:
                return fail("You can't review your own request", 403)

            if req["status"] != "Pending":
                return fail(f"A {req['status']} request can't be reviewed again", 409)

            if decision == "Approved":
                # Lock the item too, so two approvals can't both take the last ones
                cur.execute(
                    "SELECT item_name, unit, stock_qty, reorder_level "
                    "FROM CONSUMABLES WHERE consumable_id = %s FOR UPDATE",
                    (req["consumable_id"],),
                )
                item = cur.fetchone()
                if req["quantity"] > item["stock_qty"]:
                    return fail(
                        f"Not enough stock: only {item['stock_qty']} {item['unit']} "
                        f"of {item['item_name']} left.",
                        409,
                    )

                cur.execute(
                    "UPDATE CONSUMABLES SET stock_qty = stock_qty - %s "
                    "WHERE consumable_id = %s",
                    (req["quantity"], req["consumable_id"]),
                )
                remaining = item["stock_qty"] - req["quantity"]
                result["remaining"] = remaining
                result["unit"] = item["unit"]
                result["low_stock"] = remaining <= item["reorder_level"]
                if result["low_stock"]:
                    result["warning"] = "Stock is at or below the reorder level. Please reorder."

            cur.execute(
                "UPDATE CONSUMABLE_REQUESTS SET status = %s, reviewed_by = %s, "
                "reviewed_date = NOW(), remarks = %s WHERE request_id = %s",
                (decision, session["user_id"], remarks, request_id),
            )

        result["message"] = f"Request {decision.lower()}"
        return ok(result)
    except IntegrityError as e:
        if e.args[0] == 3819:  # the stock can never go below 0
            return fail("The stock can't go below 0.", 409)
        return fail(f"Could not review request: {e}", 500)
    except Exception as e:
        return fail(f"Could not review request: {e}", 500)


# Door 12: POST /api/consumables/requests/2/approve  ->  approve, stock goes down
@consumables_bp.route("/requests/<int:request_id>/approve", methods=["POST"])
@roles_required(*STAFF_ROLES)
def approve_request(request_id):
    return review_request(request_id, "Approved")


# Door 13: POST /api/consumables/requests/2/reject  ->  reject, stock unchanged
@consumables_bp.route("/requests/<int:request_id>/reject", methods=["POST"])
@roles_required(*STAFF_ROLES)
def reject_request(request_id):
    return review_request(request_id, "Rejected")