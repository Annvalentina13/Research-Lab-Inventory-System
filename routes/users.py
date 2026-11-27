import math
import re

from flask import Blueprint, request, session
from pymysql.err import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from db import fetch_all, fetch_one, execute
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for managing people (the school office)
users_bp = Blueprint("users", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")
VALID_ROLES = ("Admin", "Lab Staff", "Researcher")

# A simple shape check: something@something.something, no spaces
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Phone: digits, plus, minus, brackets and spaces, 5 to 15 characters
PHONE_PATTERN = re.compile(r"^[0-9+\-() ]{5,15}$")

# One SELECT used by several doors. NEVER includes the password hash.
# LEFT JOIN, because a person may not belong to any lab.
BASE_SELECT = (
    "SELECT u.user_id, u.full_name, u.email, u.role, u.phone, u.department, "
    "u.lab_id, l.lab_name, u.is_active, u.created_at "
    "FROM USERS u LEFT JOIN LABS l ON u.lab_id = l.lab_id "
)


# ---------- Small helpers that check what people send ----------

def to_int(value):
    """Turns 5, 5.0 or "5" into 5. Returns None for anything else (like 2.5 or "abc")."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number != int(number):
        return None
    return int(number)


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


def check_password(password, field="password"):
    """Returns an error message, or None if the password is fine."""
    if not isinstance(password, str) or password == "":
        return f"Missing fields: {field}"
    if len(password) < 8:
        return f"{field} must be at least 8 characters"
    if len(password) > 128:
        return f"{field} is too long (128 letters at most)"
    return None


def read_user(data, role_required):
    """
    Checks the details of a person.
    Returns (values, error_message). If all is fine, error_message is None.
    When creating, a missing role means Researcher. When changing, the role
    MUST be stated, so a forgotten field can never silently demote someone.
    """
    name, problem = text_field(data, "full_name", 100)
    if problem:
        return None, problem
    if name is None:
        return None, "Missing fields: full_name"

    email, problem = text_field(data, "email", 120)
    if problem:
        return None, problem
    if email is None:
        return None, "Missing fields: email"
    email = email.lower()
    if not EMAIL_PATTERN.match(email):
        return None, "Please give a proper email address"

    role = data.get("role")
    if role is None or role == "":
        if role_required:
            return None, "Missing fields: role"
        role = "Researcher"
    if role not in VALID_ROLES:
        return None, "role must be one of: " + ", ".join(VALID_ROLES)

    phone, problem = text_field(data, "phone", 15)
    if problem:
        return None, problem
    if phone is not None and not PHONE_PATTERN.match(phone):
        return None, "phone must have 5 to 15 characters: digits, +, -, ( ) and spaces"

    department, problem = text_field(data, "department", 80)
    if problem:
        return None, problem

    lab_id = None
    raw_lab = data.get("lab_id")
    if raw_lab is not None and raw_lab != "":
        lab_id = to_int(raw_lab)
        if lab_id is None or lab_id < 1:
            return None, "lab_id must be a valid number"

    return (name, email, role, phone, department, lab_id), None


def user_db_fail(e, action):
    """Turns scary MySQL rule-breaking errors into friendly messages."""
    code = e.args[0]
    if code == 1062:  # same email again
        return fail("This email is already used by another user.", 409)
    if code == 1452:  # lab doesn't exist
        return fail("The lab you gave does not exist.", 400)
    if code == 3819:  # a CHECK rule was broken
        return fail("One of the values breaks a database rule.", 400)
    return fail(f"Could not {action} user: {e}", 500)


# Door 1: GET /api/users/  ->  list users (Admin / Lab Staff)
#         optional: ?role=Admin  ?active=1  ?lab_id=1  ?q=arun
@users_bp.route("/")
@roles_required(*STAFF_ROLES)
def list_users():
    conditions = []
    params = []

    role = request.args.get("role")
    if role:
        if role not in VALID_ROLES:
            return fail("role must be one of: " + ", ".join(VALID_ROLES), 400)
        conditions.append("u.role = %s")
        params.append(role)

    active = request.args.get("active")
    if active:
        if active.lower() in ("1", "true"):
            conditions.append("u.is_active = 1")
        elif active.lower() in ("0", "false"):
            conditions.append("u.is_active = 0")
        else:
            return fail("active must be 1 or 0", 400)

    lab_id = request.args.get("lab_id", type=int)
    if lab_id is not None:
        conditions.append("u.lab_id = %s")
        params.append(lab_id)

    q = request.args.get("q", "").strip()
    if q:
        conditions.append("(u.full_name LIKE %s OR u.email LIKE %s)")
        params.extend(["%" + q + "%", "%" + q + "%"])

    sql = BASE_SELECT
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY u.full_name"

    try:
        return ok(fetch_all(sql, tuple(params)))
    except Exception as e:
        return fail(f"Could not load users: {e}", 500)


# Door 2: GET /api/users/2  ->  ONE user (Admin / Lab Staff, or the person themselves)
@users_bp.route("/<int:user_id>")
@login_required
def get_user(user_id):
    if user_id != session["user_id"] and session.get("role") not in STAFF_ROLES:
        return fail("You can only see your own details", 403)
    try:
        row = fetch_one(BASE_SELECT + "WHERE u.user_id = %s", (user_id,))
        if row is None:
            return fail("User not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load user: {e}", 500)


# Door 3: POST /api/users/  ->  create a user WITH a chosen role (Admin only)
@users_bp.route("/", methods=["POST"])
@roles_required("Admin")
def create_user():
    data = request.get_json(silent=True) or {}

    values, problem = read_user(data, role_required=False)
    if problem:
        return fail(problem, 400)
    problem = check_password(data.get("password"))
    if problem:
        return fail(problem, 400)

    name, email, role, phone, department, lab_id = values
    try:
        new_id = execute(
            "INSERT INTO USERS (full_name, email, password_hash, role, phone, "
            "department, lab_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (name, email, generate_password_hash(data["password"]), role, phone,
             department, lab_id),
        )
        return ok({"user_id": new_id, "message": "User created"})
    except IntegrityError as e:
        return user_db_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create user: {e}", 500)


# Door 4: PUT /api/users/2  ->  CHANGE a user's details and role (Admin only)
# (The password and the on/off switch have their own doors.)
@users_bp.route("/<int:user_id>", methods=["PUT"])
@roles_required("Admin")
def update_user(user_id):
    data = request.get_json(silent=True) or {}

    values, problem = read_user(data, role_required=True)
    if problem:
        return fail(problem, 400)
    name, email, role, phone, department, lab_id = values

    try:
        existing = fetch_one("SELECT user_id, role FROM USERS WHERE user_id = %s", (user_id,))
        if existing is None:
            return fail("User not found", 404)

        # An Admin can't change their own role (so there is always an Admin left)
        if user_id == session["user_id"] and role != existing["role"]:
            return fail("You can't change your own role. Ask another Admin.", 403)

        execute(
            "UPDATE USERS SET full_name = %s, email = %s, role = %s, phone = %s, "
            "department = %s, lab_id = %s WHERE user_id = %s",
            (name, email, role, phone, department, lab_id, user_id),
        )
        return ok({"user_id": user_id, "message": "User updated"})
    except IntegrityError as e:
        return user_db_fail(e, "update")
    except Exception as e:
        return fail(f"Could not update user: {e}", 500)


def switch_account(user_id, turn_on):
    """The shared work of switching an account on or off (Admin only)."""
    try:
        existing = fetch_one("SELECT user_id, is_active FROM USERS WHERE user_id = %s", (user_id,))
        if existing is None:
            return fail("User not found", 404)

        if not turn_on and user_id == session["user_id"]:
            return fail("You can't switch off your own account.", 403)

        if bool(existing["is_active"]) == turn_on:
            return fail("This account is already " + ("on" if turn_on else "off"), 409)

        execute(
            "UPDATE USERS SET is_active = %s WHERE user_id = %s",
            (1 if turn_on else 0, user_id),
        )
        return ok(
            {
                "user_id": user_id,
                "message": "Account switched " + ("on" if turn_on else "off"),
            }
        )
    except Exception as e:
        return fail(f"Could not switch the account: {e}", 500)


# Door 5: POST /api/users/2/deactivate  ->  switch an account OFF (Admin only)
@users_bp.route("/<int:user_id>/deactivate", methods=["POST"])
@roles_required("Admin")
def deactivate_user(user_id):
    return switch_account(user_id, turn_on=False)


# Door 6: POST /api/users/2/activate  ->  switch an account back ON (Admin only)
@users_bp.route("/<int:user_id>/activate", methods=["POST"])
@roles_required("Admin")
def activate_user(user_id):
    return switch_account(user_id, turn_on=True)


# Door 7: POST /api/users/2/reset-password  ->  set a new password for someone (Admin only)
# Body: {"new_password": "..."}
@users_bp.route("/<int:user_id>/reset-password", methods=["POST"])
@roles_required("Admin")
def reset_password(user_id):
    data = request.get_json(silent=True) or {}

    problem = check_password(data.get("new_password"), "new_password")
    if problem:
        return fail(problem, 400)

    try:
        existing = fetch_one("SELECT user_id FROM USERS WHERE user_id = %s", (user_id,))
        if existing is None:
            return fail("User not found", 404)

        execute(
            "UPDATE USERS SET password_hash = %s WHERE user_id = %s",
            (generate_password_hash(data["new_password"]), user_id),
        )
        return ok({"user_id": user_id, "message": "Password reset"})
    except Exception as e:
        return fail(f"Could not reset the password: {e}", 500)


# Door 8: POST /api/users/me/password  ->  change MY OWN password (any logged-in person)
# Body: {"current_password": "...", "new_password": "..."}
@users_bp.route("/me/password", methods=["POST"])
@login_required
def change_my_password():
    data = request.get_json(silent=True) or {}

    if not data.get("current_password"):
        return fail("Missing fields: current_password", 400)
    problem = check_password(data.get("new_password"), "new_password")
    if problem:
        return fail(problem, 400)
    if data["new_password"] == data["current_password"]:
        return fail("The new password must be different from the current one", 400)

    try:
        row = fetch_one(
            "SELECT password_hash FROM USERS WHERE user_id = %s", (session["user_id"],)
        )
        if row is None or not check_password_hash(row["password_hash"], data["current_password"]):
            return fail("Your current password is wrong", 400)

        execute(
            "UPDATE USERS SET password_hash = %s WHERE user_id = %s",
            (generate_password_hash(data["new_password"]), session["user_id"]),
        )
        return ok({"message": "Password changed"})
    except Exception as e:
        return fail(f"Could not change the password: {e}", 500)