from datetime import datetime

from flask import Blueprint, request, session
from pymysql.err import IntegrityError, OperationalError
from db import fetch_all, fetch_one, execute
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about equipment bookings
bookings_bp = Blueprint("bookings", __name__)

# One SELECT used by several doors. The JOINs bring the equipment's NAME
# and the person's NAME instead of just their numbers.
BASE_SELECT = (
    "SELECT b.*, e.equipment_name, u.full_name AS booked_by "
    "FROM EQ_BOOKINGS b "
    "JOIN EQUIPMENT e ON b.equipment_id = e.equipment_id "
    "JOIN USERS u ON b.user_id = u.user_id "
)

# People with these roles may manage other people's bookings
STAFF_ROLES = ("Admin", "Lab Staff")


def parse_time(text):
    """
    Turns text like '2026-11-10 10:00' (or '2026-11-10T10:00') into a datetime.
    Returns None if the text doesn't look right.
    """
    if not isinstance(text, str):
        return None
    text = text.strip().replace("T", " ")
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


def booking_db_fail(e, action):
    """
    Turns MySQL refusals into friendly messages.
    The trigger inside MySQL refuses with error number 1644 and its own message.
    """
    code = e.args[0]
    if code == 1644:  # our trigger said no (clash, unavailable equipment, ...)
        message = e.args[1] if len(e.args) > 1 else "Booking refused"
        if "not found" in message:
            return fail(message, 404)
        return fail(message, 409)
    if code == 1452:  # equipment or user doesn't exist
        return fail("The equipment you gave does not exist.", 400)
    if code == 3819:  # the end_time > start_time rule
        return fail("end_time must be after start_time", 400)
    return fail(f"Could not {action} booking: {e}", 500)


# Door 1: GET /api/bookings/  ->  list bookings (optional ?equipment_id=1)
@bookings_bp.route("/")
@login_required
def list_bookings():
    equipment_id = request.args.get("equipment_id", type=int)
    try:
        if equipment_id is None:
            rows = fetch_all(BASE_SELECT + "ORDER BY b.start_time DESC")
        else:
            rows = fetch_all(
                BASE_SELECT + "WHERE b.equipment_id = %s ORDER BY b.start_time DESC",
                (equipment_id,),
            )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load bookings: {e}", 500)


# Door 2: GET /api/bookings/mine  ->  only MY bookings
@bookings_bp.route("/mine")
@login_required
def my_bookings():
    try:
        rows = fetch_all(
            BASE_SELECT + "WHERE b.user_id = %s ORDER BY b.start_time DESC",
            (session["user_id"],),
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load your bookings: {e}", 500)


# Door 3: GET /api/bookings/2  ->  show ONE booking
@bookings_bp.route("/<int:booking_id>")
@login_required
def get_booking(booking_id):
    try:
        row = fetch_one(BASE_SELECT + "WHERE b.booking_id = %s", (booking_id,))
        if row is None:
            return fail("Booking not found", 404)
        return ok(row)
    except Exception as e:
        return fail(f"Could not load booking: {e}", 500)


# Door 4: POST /api/bookings/  ->  book a machine (in MY name)
@bookings_bp.route("/", methods=["POST"])
@login_required
def create_booking():
    data = request.get_json(silent=True) or {}

    # Check the package has the important things inside
    missing = [f for f in ("equipment_id", "start_time", "end_time") if not data.get(f)]
    if missing:
        return fail("Missing fields: " + ", ".join(missing), 400)

    start = parse_time(data["start_time"])
    end = parse_time(data["end_time"])
    if start is None or end is None:
        return fail("Times must look like 2026-11-10 14:30", 400)
    if end <= start:
        return fail("end_time must be after start_time", 400)
    if start < datetime.now():
        return fail("You can't book a time that has already passed", 400)

    purpose = data.get("purpose")
    if purpose is not None and len(purpose) > 255:
        return fail("purpose is too long (255 letters at most)", 400)

    try:
        # The clash check happens INSIDE MySQL (trigger), not here
        new_id = execute(
            "INSERT INTO EQ_BOOKINGS (equipment_id, user_id, start_time, end_time, purpose) "
            "VALUES (%s, %s, %s, %s, %s)",
            (data["equipment_id"], session["user_id"], start, end, purpose),
        )
        return ok({"booking_id": new_id, "message": "Booking confirmed"})
    except (IntegrityError, OperationalError) as e:
        return booking_db_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create booking: {e}", 500)


# Door 5: POST /api/bookings/2/cancel  ->  cancel (owner, or Admin / Lab Staff)
@bookings_bp.route("/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    try:
        row = fetch_one(
            "SELECT booking_id, user_id, status FROM EQ_BOOKINGS WHERE booking_id = %s",
            (booking_id,),
        )
        if row is None:
            return fail("Booking not found", 404)

        # Only the owner or staff may cancel
        is_owner = row["user_id"] == session["user_id"]
        if not is_owner and session.get("role") not in STAFF_ROLES:
            return fail("You can only cancel your own bookings", 403)

        if row["status"] not in ("Pending", "Confirmed"):
            return fail(f"A {row['status']} booking can't be cancelled", 409)

        execute(
            "UPDATE EQ_BOOKINGS SET status = 'Cancelled' WHERE booking_id = %s",
            (booking_id,),
        )
        return ok({"booking_id": booking_id, "message": "Booking cancelled"})
    except Exception as e:
        return fail(f"Could not cancel booking: {e}", 500)


# Door 6: POST /api/bookings/2/complete  ->  mark as done (Admin / Lab Staff)
@bookings_bp.route("/<int:booking_id>/complete", methods=["POST"])
@roles_required("Admin", "Lab Staff")
def complete_booking(booking_id):
    try:
        row = fetch_one(
            "SELECT booking_id, status FROM EQ_BOOKINGS WHERE booking_id = %s",
            (booking_id,),
        )
        if row is None:
            return fail("Booking not found", 404)

        if row["status"] != "Confirmed":
            return fail("Only a Confirmed booking can be marked as completed", 409)

        execute(
            "UPDATE EQ_BOOKINGS SET status = 'Completed' WHERE booking_id = %s",
            (booking_id,),
        )
        return ok({"booking_id": booking_id, "message": "Booking completed"})
    except Exception as e:
        return fail(f"Could not complete booking: {e}", 500)