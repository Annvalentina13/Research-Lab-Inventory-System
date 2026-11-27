import re

from flask import Blueprint, request
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about suppliers (the shop's contacts page)
suppliers_bp = Blueprint("suppliers", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")

# A simple shape check: something@something.something, no spaces
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Phone: digits, plus, minus, brackets and spaces, 5 to 15 characters
PHONE_PATTERN = re.compile(r"^[0-9+\-() ]{5,15}$")

# CHANGED: the tables that point at a supplier, as (table name, friendly word).
# Before deleting a supplier we count the rows in each of these.
# (information_schema confirmed these are all three.)
LINKED_TABLES = (
    ("EQUIPMENT", "equipment"),
    ("CHEMICALS", "chemicals"),
    ("CONSUMABLES", "consumables"),
)


def text_field(data, field, max_len):
    """
    Reads one optional text field.
    Returns (value, error_message). An empty or missing field gives (None, None).
    """
    raw = data.get(field)
    if raw is None:
        return None, None
    if not isinstance(raw, str):
        return None, f"{field} must be text"
    raw = raw.strip()
    if raw == "":
        return None, None
    if len(raw) > max_len:
        return None, f"{field} is too long ({max_len} letters at most)"
    return raw, None


def read_supplier(data):
    """
    Checks everything in the package.
    Returns (values, error_message). If all is fine, error_message is None.
    """
    name, problem = text_field(data, "supplier_name", 100)
    if problem:
        return None, problem
    if name is None:
        return None, "Missing fields: supplier_name"

    contact, problem = text_field(data, "contact_person", 100)
    if problem:
        return None, problem

    email, problem = text_field(data, "email", 120)
    if problem:
        return None, problem
    if email is not None:
        email = email.lower()
        if not EMAIL_PATTERN.match(email):
            return None, "Please give a proper email address"

    phone, problem = text_field(data, "phone", 15)
    if problem:
        return None, problem
    if phone is not None and not PHONE_PATTERN.match(phone):
        return None, "phone must have 5 to 15 characters: digits, +, -, ( ) and spaces"

    address, problem = text_field(data, "address", 255)
    if problem:
        return None, problem

    return (name, contact, email, phone, address), None


def supplier_db_fail(e, action):
    """Turns scary MySQL rule-breaking errors into friendly messages."""
    code = e.args[0]
    if code == 1062:  # same supplier name again
        return fail("A supplier with this name already exists.", 409)
    if code == 1451:  # other records still point to this supplier
        return fail(
            "This supplier can't be deleted because equipment, chemicals or "
            "other records are still linked to it.",
            409,
        )
    return fail(f"Could not {action} supplier: {e}", 500)


# Door 1: GET /api/suppliers/  ->  list suppliers (optional ?q=sci to search by name)
@suppliers_bp.route("/")
@login_required
def list_suppliers():
    q = request.args.get("q", "").strip()
    try:
        if q:
            rows = fetch_all(
                "SELECT * FROM SUPPLIERS WHERE supplier_name LIKE %s ORDER BY supplier_name",
                ("%" + q + "%",),
            )
        else:
            rows = fetch_all("SELECT * FROM SUPPLIERS ORDER BY supplier_name")
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load suppliers: {e}", 500)


# Door 2: GET /api/suppliers/2  ->  show ONE supplier
@suppliers_bp.route("/<int:supplier_id>")
@login_required
def get_supplier(supplier_id):
    try:
        row = fetch_one("SELECT * FROM SUPPLIERS WHERE supplier_id = %s", (supplier_id,))
        if row is None:
            return fail("Supplier not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load supplier: {e}", 500)


# Door 3: POST /api/suppliers/  ->  add a NEW supplier (Admin / Lab Staff)
@suppliers_bp.route("/", methods=["POST"])
@roles_required(*STAFF_ROLES)
def create_supplier():
    data = request.get_json(silent=True) or {}

    values, problem = read_supplier(data)
    if problem:
        return fail(problem, 400)

    try:
        new_id = execute(
            "INSERT INTO SUPPLIERS (supplier_name, contact_person, email, phone, address) "
            "VALUES (%s, %s, %s, %s, %s)",
            values,
        )
        return ok({"supplier_id": new_id})
    except IntegrityError as e:
        return supplier_db_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create supplier: {e}", 500)


# Door 4: PUT /api/suppliers/2  ->  CHANGE the details of ONE supplier (Admin / Lab Staff)
@suppliers_bp.route("/<int:supplier_id>", methods=["PUT"])
@roles_required(*STAFF_ROLES)
def update_supplier(supplier_id):
    data = request.get_json(silent=True) or {}

    values, problem = read_supplier(data)
    if problem:
        return fail(problem, 400)

    try:
        existing = fetch_one(
            "SELECT supplier_id FROM SUPPLIERS WHERE supplier_id = %s", (supplier_id,)
        )
        if existing is None:
            return fail("Supplier not found", 404)

        execute(
            "UPDATE SUPPLIERS SET supplier_name = %s, contact_person = %s, email = %s, "
            "phone = %s, address = %s WHERE supplier_id = %s",
            values + (supplier_id,),
        )
        return ok({"supplier_id": supplier_id, "message": "Supplier updated"})
    except IntegrityError as e:
        return supplier_db_fail(e, "update")
    except Exception as e:
        return fail(f"Could not update supplier: {e}", 500)


# Door 5: DELETE /api/suppliers/2  ->  REMOVE one supplier (Admin only)
@suppliers_bp.route("/<int:supplier_id>", methods=["DELETE"])
@roles_required("Admin")
def delete_supplier(supplier_id):
    try:
        existing = fetch_one(
            "SELECT supplier_id FROM SUPPLIERS WHERE supplier_id = %s", (supplier_id,)
        )
        if existing is None:
            return fail("Supplier not found", 404)

        # Count what still uses this supplier. If anything does, say no.
        still_used = []
        for table, word in LINKED_TABLES:
            row = fetch_one(
                f"SELECT COUNT(*) AS n FROM {table} WHERE supplier_id = %s",
                (supplier_id,),
            )
            if row["n"] > 0:
                still_used.append(f"{row['n']} {word}")

        if still_used:
            return fail(
                "This supplier can't be deleted because it is still linked to "
                + " and ".join(still_used)
                + ". Move those to another supplier first.",
                409,
            )

        execute("DELETE FROM SUPPLIERS WHERE supplier_id = %s", (supplier_id,))
        return ok({"supplier_id": supplier_id, "message": "Supplier deleted"})
    except IntegrityError as e:
        return supplier_db_fail(e, "delete")
    except Exception as e:
        return fail(f"Could not delete supplier: {e}", 500)