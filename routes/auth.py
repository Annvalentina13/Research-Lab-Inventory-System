from functools import wraps

from flask import Blueprint, request, session
from pymysql.err import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from db import fetch_one, execute
from responses import ok, fail

# The "room" for everything about logging in
auth_bp = Blueprint("auth", __name__)


# ---------- Gate rules other modules can use ----------

def current_user():
    """
    Looks up the person on the badge IN THE DATABASE (not just in the badge).
    Returns their row, or None if there's no badge, the person is gone,
    or the account is switched off. Also refreshes the role on the badge,
    so a promotion or demotion works right away.
    """
    user_id = session.get("user_id")
    if user_id is None:
        return None

    user = fetch_one(
        "SELECT user_id, role, is_active FROM USERS WHERE user_id = %s", (user_id,)
    )
    if user is None or not user["is_active"]:
        session.clear()
        return None

    session["role"] = user["role"]
    return user


def login_required(view):
    """Only let the request in if the person is logged in (and still switched on)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        try:
            user = current_user()
        except Exception as e:
            return fail(f"Could not check your login: {e}", 500)
        if user is None:
            return fail("Please log in first", 401)
        return view(*args, **kwargs)
    return wrapper


def roles_required(*roles):
    """Only let in people whose CURRENT role is in the list, e.g. roles_required("Admin")."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            try:
                user = current_user()
            except Exception as e:
                return fail(f"Could not check your login: {e}", 500)
            if user is None:
                return fail("Please log in first", 401)
            if user["role"] not in roles:
                return fail("You are not allowed to do this", 403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


# What we are allowed to show about a user. The password hash is NEVER sent out.
USER_FIELDS = "user_id, full_name, email, role, phone, department, lab_id, is_active"


# Door 1: POST /api/auth/register  ->  make a new ID card
@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    missing = [f for f in ("full_name", "email", "password") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    email = data["email"].strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        return fail("Please give a proper email address", 400)
    if len(data["password"]) < 8:
        return fail("Password must be at least 8 characters", 400)

    try:
        new_id = execute(
            "INSERT INTO USERS (full_name, email, password_hash, role, phone, department) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                data["full_name"].strip(),
                email,
                generate_password_hash(data["password"]),  # scramble it!
                "Researcher",  # everyone who registers is a Researcher
                data.get("phone"),
                data.get("department"),
            ),
        )
        return ok({"user_id": new_id, "message": "Registered. You can log in now."})
    except IntegrityError as e:
        if e.args[0] == 1062:
            return fail("This email is already registered.", 409)
        return fail(f"Could not register: {e}", 500)
    except Exception as e:
        return fail(f"Could not register: {e}", 500)


# Door 2: POST /api/auth/login  ->  show your ID at the gate
@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    if not data.get("email") or not data.get("password"):
        return fail("Please give both email and password", 400)

    try:
        user = fetch_one(
            "SELECT " + USER_FIELDS + ", password_hash FROM USERS WHERE email = %s",
            (data["email"].strip().lower(),),
        )

        # Same message for "no such email" and "wrong password", so nobody
        # can use this door to find out which emails exist.
        if user is None or not check_password_hash(user["password_hash"], data["password"]):
            return fail("Wrong email or password", 401)

        if not user["is_active"]:
            return fail("This account is switched off. Please contact the admin.", 403)

        # Hand over the badge: remember this person in the session
        session.clear()
        session["user_id"] = user["user_id"]
        session["role"] = user["role"]
        session["full_name"] = user["full_name"]

        del user["password_hash"]  # never send the hash out
        return ok(user)
    except Exception as e:
        return fail(f"Could not log in: {e}", 500)


# Door 3: POST /api/auth/logout  ->  hand the badge back
@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return ok({"message": "Logged out"})


# Door 4: GET /api/auth/me  ->  "who am I right now?"
@auth_bp.route("/me")
@login_required
def me():
    try:
        user = fetch_one(
            "SELECT " + USER_FIELDS + " FROM USERS WHERE user_id = %s",
            (session["user_id"],),
        )
        # The account may have been deleted or switched off since login
        if user is None or not user["is_active"]:
            session.clear()
            return fail("Please log in again", 401)
        return ok(user)
    except Exception as e:
        return fail(f"Could not load your details: {e}", 500)