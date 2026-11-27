import math
from datetime import date

from flask import Blueprint, request, session
from pymysql.err import IntegrityError, OperationalError
from db import fetch_all, fetch_one, transaction
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about taking chemicals out of the store
chemical_issues_bp = Blueprint("chemical_issues", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")

# One SELECT used by several doors. The JOINs bring the chemical's NAME and UNIT
# and the person's NAME instead of just their numbers.
BASE_SELECT = (
    "SELECT i.*, c.chemical_name, c.unit, u.full_name AS issued_to "
    "FROM CHEMICAL_ISSUES i "
    "JOIN CHEMICALS c ON i.chemical_id = c.chemical_id "
    "JOIN USERS u ON i.user_id = u.user_id "
)


def check_quantity(raw):
    """
    Returns (quantity, error_message).
    The quantity must be a number above 0.
    """
    if raw is None or raw == "":
        return None, "Missing fields: quantity_issued"
    try:
        quantity = float(raw)
    except (TypeError, ValueError):
        return None, "quantity_issued must be a number"
    if not math.isfinite(quantity):
        return None, "quantity_issued must be a proper number"
    quantity = round(quantity, 2)
    if quantity <= 0:
        return None, "quantity_issued must be more than 0"
    if quantity > 99999999:
        return None, "quantity_issued is too large"
    return quantity, None


def issue_db_fail(e):
    """Turns MySQL refusals (including our triggers' refusals) into friendly messages."""
    code = e.args[0]
    if code == 1644:  # one of our triggers said no
        message = e.args[1] if len(e.args) > 1 else "Issue refused"
        if "not found" in message:
            return fail(message, 404)
        return fail(message, 409)
    if code == 3819:  # the quantity > 0 rule
        return fail("quantity_issued must be more than 0", 400)
    return fail(f"Could not issue chemical: {e}", 500)


# Door 1: GET /api/chemical-issues/  ->  list all issues (Admin / Lab Staff)
#         optional: ?chemical_id=3  and/or  ?user_id=2
@chemical_issues_bp.route("/")
@roles_required(*STAFF_ROLES)
def list_issues():
    conditions = []
    params = []

    chemical_id = request.args.get("chemical_id", type=int)
    if chemical_id is not None:
        conditions.append("i.chemical_id = %s")
        params.append(chemical_id)

    user_id = request.args.get("user_id", type=int)
    if user_id is not None:
        conditions.append("i.user_id = %s")
        params.append(user_id)

    sql = BASE_SELECT
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY i.issue_date DESC, i.issue_id DESC"

    try:
        return ok(fetch_all(sql, tuple(params)))
    except Exception as e:
        return fail(f"Could not load issues: {e}", 500)


# Door 2: GET /api/chemical-issues/mine  ->  only MY issues
@chemical_issues_bp.route("/mine")
@login_required
def my_issues():
    try:
        rows = fetch_all(
            BASE_SELECT
            + "WHERE i.user_id = %s ORDER BY i.issue_date DESC, i.issue_id DESC",
            (session["user_id"],),
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load your issues: {e}", 500)


# Door 3: GET /api/chemical-issues/2  ->  show ONE issue (owner, or Admin / Lab Staff)
@chemical_issues_bp.route("/<int:issue_id>")
@login_required
def get_issue(issue_id):
    try:
        row = fetch_one(BASE_SELECT + "WHERE i.issue_id = %s", (issue_id,))
        if row is None:
            return fail("Issue not found", 404)
        if row["user_id"] != session["user_id"] and session.get("role") not in STAFF_ROLES:
            return fail("You can only see your own issues", 403)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load issue: {e}", 500)


# Door 4: POST /api/chemical-issues/  ->  take a chemical (in MY name)
@chemical_issues_bp.route("/", methods=["POST"])
@login_required
def create_issue():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    if not data.get("chemical_id"):
        return fail("Missing fields: chemical_id", 400)

    quantity, problem = check_quantity(data.get("quantity_issued"))
    if problem:
        return fail(problem, 400)

    purpose = data.get("purpose")
    if purpose is not None and len(purpose) > 255:
        return fail("purpose is too long (255 letters at most)", 400)

    try:
        # All-or-nothing: the notebook line and the jar getting lighter go together
        with transaction() as cur:
            # Lock this chemical's row, so two people can't both read the same old amount
            cur.execute(
                "SELECT chemical_name, quantity, unit, reorder_level, expiry_date "
                "FROM CHEMICALS WHERE chemical_id = %s FOR UPDATE",
                (data["chemical_id"],),
            )
            chemical = cur.fetchone()
            if chemical is None:
                return fail("Chemical not found", 404)

            # Safety rule: an expired bottle must not leave the store
            expiry = chemical["expiry_date"]
            if expiry is not None and expiry < date.today():
                return fail(
                    f"{chemical['chemical_name']} expired on {expiry} and can't be issued.",
                    409,
                )

            # Enough in the jar?
            if quantity > float(chemical["quantity"]):
                return fail(
                    f"Not enough stock: only {chemical['quantity']} {chemical['unit']} left.",
                    409,
                )

            # Write the notebook line. The MySQL triggers subtract the amount
            # and write the audit log by themselves.
            cur.execute(
                "INSERT INTO CHEMICAL_ISSUES (chemical_id, user_id, quantity_issued, purpose) "
                "VALUES (%s, %s, %s, %s)",
                (data["chemical_id"], session["user_id"], quantity, purpose),
            )
            new_id = cur.lastrowid

            # How much is left now?
            cur.execute(
                "SELECT quantity, reorder_level FROM CHEMICALS WHERE chemical_id = %s",
                (data["chemical_id"],),
            )
            after = cur.fetchone()

        remaining = float(after["quantity"])
        low_stock = remaining <= float(after["reorder_level"])
        result = {
            "issue_id": new_id,
            "message": "Chemical issued",
            "remaining": remaining,
            "unit": chemical["unit"],
            "low_stock": low_stock,
        }
        if low_stock:
            result["warning"] = "Stock is at or below the reorder level. Please reorder."
        return ok(result)
    except (IntegrityError, OperationalError) as e:
        return issue_db_fail(e)
    except Exception as e:
        return fail(f"Could not issue chemical: {e}", 500)