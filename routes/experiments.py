import math
from datetime import date, datetime

from flask import Blueprint, request, session
from pymysql.err import IntegrityError
from db import fetch_all, fetch_one, execute, transaction
from responses import ok, fail
from routes.auth import login_required, roles_required

# The "room" for everything about experiment logs (the lab notebook)
experiments_bp = Blueprint("experiments", __name__)

STAFF_ROLES = ("Admin", "Lab Staff")
MAX_TEXT = 10000   # letters allowed in each of the long note fields
MAX_ITEMS = 50     # chemicals (or machines) allowed in one experiment

# For lists: the short summary of each experiment, plus how many chemicals
# and machines it used. (The long notes are left out to keep the list light.)
LIST_SELECT = (
    "SELECT x.log_id, x.lab_id, x.user_id, x.title, x.experiment_date, x.created_at, "
    "l.lab_name, u.full_name AS scientist, "
    "(SELECT COUNT(*) FROM EXP_CHEMICALS WHERE log_id = x.log_id) AS chemical_count, "
    "(SELECT COUNT(*) FROM EXP_EQUIPMENT WHERE log_id = x.log_id) AS equipment_count "
    "FROM EXPERIMENT_LOGS x "
    "JOIN LABS l ON x.lab_id = l.lab_id "
    "JOIN USERS u ON x.user_id = u.user_id "
)

# For ONE experiment: everything, including the long notes
FULL_SELECT = (
    "SELECT x.*, l.lab_name, u.full_name AS scientist "
    "FROM EXPERIMENT_LOGS x "
    "JOIN LABS l ON x.lab_id = l.lab_id "
    "JOIN USERS u ON x.user_id = u.user_id "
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


def to_amount(value):
    """Turns a number (or number-like text) into a float with 2 decimals, or None."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, 2)


def parse_date(text):
    """Turns text like '2026-10-01' into a date. Returns None if it doesn't look right."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def optional_text(data, field):
    """
    Reads one optional long note.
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
    if len(raw) > MAX_TEXT:
        return None, f"{field} is too long ({MAX_TEXT} letters at most)"
    return raw, None


def read_experiment(data):
    """
    Checks the main part of the package (not the chemicals and machines).
    Returns (values, error_message). If all is fine, error_message is None.
    """
    missing = [f for f in ("lab_id", "title", "experiment_date") if not data.get(f)]
    if missing:
        return None, "Missing fields: " + ", ".join(missing)

    lab_id = to_int(data["lab_id"])
    if lab_id is None or lab_id < 1:
        return None, "lab_id must be a valid number"

    title = data["title"]
    if not isinstance(title, str) or not title.strip():
        return None, "Missing fields: title"
    title = title.strip()
    if len(title) > 150:
        return None, "title is too long (150 letters at most)"

    day = parse_date(data["experiment_date"])
    if day is None:
        return None, "experiment_date must look like 2026-10-01"
    if day > date.today():
        return None, "experiment_date can't be in the future"

    values = {"lab_id": lab_id, "title": title, "experiment_date": day}
    for field in ("objective", "procedure_notes", "observations", "result_summary"):
        value, problem = optional_text(data, field)
        if problem:
            return None, problem
        values[field] = value
    return values, None


def read_chemicals(raw):
    """
    Checks the list of chemicals used.
    Returns (list_of_(chemical_id, quantity), error_message).
    If the list wasn't sent at all, returns (None, None).
    """
    if raw is None:
        return None, None
    if not isinstance(raw, list):
        return None, "chemicals must be a list"
    if len(raw) > MAX_ITEMS:
        return None, f"chemicals can have {MAX_ITEMS} items at most"

    seen = set()
    result = []
    for item in raw:
        if not isinstance(item, dict):
            return None, "each chemical needs a chemical_id and a quantity_used"
        chemical_id = to_int(item.get("chemical_id"))
        if chemical_id is None or chemical_id < 1:
            return None, "each chemical needs a valid chemical_id"
        quantity = to_amount(item.get("quantity_used"))
        if quantity is None or quantity <= 0:
            return None, f"quantity_used must be a number above 0 (chemical {chemical_id})"
        if quantity > 99999999:
            return None, f"quantity_used is too large (chemical {chemical_id})"
        if chemical_id in seen:
            return None, f"chemical {chemical_id} is listed twice"
        seen.add(chemical_id)
        result.append((chemical_id, quantity))
    return result, None


def read_equipment(raw):
    """
    Checks the list of machines used.
    Returns (list_of_(equipment_id, hours), error_message).
    If the list wasn't sent at all, returns (None, None).
    """
    if raw is None:
        return None, None
    if not isinstance(raw, list):
        return None, "equipment must be a list"
    if len(raw) > MAX_ITEMS:
        return None, f"equipment can have {MAX_ITEMS} items at most"

    seen = set()
    result = []
    for item in raw:
        if not isinstance(item, dict):
            return None, "each equipment needs an equipment_id (and optional usage_hours)"
        equipment_id = to_int(item.get("equipment_id"))
        if equipment_id is None or equipment_id < 1:
            return None, "each equipment needs a valid equipment_id"
        raw_hours = item.get("usage_hours")
        hours = 0.0 if raw_hours is None or raw_hours == "" else to_amount(raw_hours)
        if hours is None or hours < 0:
            return None, f"usage_hours must be a number, 0 or more (equipment {equipment_id})"
        if hours > 999.99:
            return None, f"usage_hours is too large (equipment {equipment_id}, 999.99 at most)"
        if equipment_id in seen:
            return None, f"equipment {equipment_id} is listed twice"
        seen.add(equipment_id)
        result.append((equipment_id, hours))
    return result, None


def check_things_exist(cur, lab_id, chemicals, equipment):
    """
    Looks BEFORE we write anything: does the lab exist? Do all the chemicals
    and machines exist? Returns an error answer, or None if all is well.
    """
    cur.execute("SELECT lab_id FROM LABS WHERE lab_id = %s", (lab_id,))
    if cur.fetchone() is None:
        return fail("Lab not found", 404)

    for chemical_id, _ in chemicals or []:
        cur.execute("SELECT chemical_id FROM CHEMICALS WHERE chemical_id = %s", (chemical_id,))
        if cur.fetchone() is None:
            return fail(f"Chemical {chemical_id} not found", 404)

    for equipment_id, _ in equipment or []:
        cur.execute("SELECT equipment_id FROM EQUIPMENT WHERE equipment_id = %s", (equipment_id,))
        if cur.fetchone() is None:
            return fail(f"Equipment {equipment_id} not found", 404)

    return None


def write_lists(cur, log_id, chemicals, equipment):
    """
    Writes the chemicals and machines of an experiment.
    A list that is None is left alone. A list that is given REPLACES the old one.
    """
    if chemicals is not None:
        cur.execute("DELETE FROM EXP_CHEMICALS WHERE log_id = %s", (log_id,))
        for chemical_id, quantity in chemicals:
            cur.execute(
                "INSERT INTO EXP_CHEMICALS (log_id, chemical_id, quantity_used) "
                "VALUES (%s, %s, %s)",
                (log_id, chemical_id, quantity),
            )

    if equipment is not None:
        cur.execute("DELETE FROM EXP_EQUIPMENT WHERE log_id = %s", (log_id,))
        for equipment_id, hours in equipment:
            cur.execute(
                "INSERT INTO EXP_EQUIPMENT (log_id, equipment_id, usage_hours) "
                "VALUES (%s, %s, %s)",
                (log_id, equipment_id, hours),
            )


def load_details(log_id):
    """Loads the chemicals and machines of one experiment, with their names."""
    chemicals = fetch_all(
        "SELECT ec.chemical_id, c.chemical_name, c.unit, ec.quantity_used "
        "FROM EXP_CHEMICALS ec JOIN CHEMICALS c ON ec.chemical_id = c.chemical_id "
        "WHERE ec.log_id = %s ORDER BY c.chemical_name",
        (log_id,),
    )
    equipment = fetch_all(
        "SELECT ee.equipment_id, e.equipment_name, ee.usage_hours "
        "FROM EXP_EQUIPMENT ee JOIN EQUIPMENT e ON ee.equipment_id = e.equipment_id "
        "WHERE ee.log_id = %s ORDER BY e.equipment_name",
        (log_id,),
    )
    return chemicals, equipment


def experiment_db_fail(e, action):
    """Turns scary MySQL rule-breaking errors into friendly messages."""
    code = e.args[0]
    if code == 1452:
        return fail("The lab, chemical or equipment you gave does not exist.", 400)
    if code == 1062:
        return fail("The same chemical or equipment is listed twice.", 400)
    if code == 3819:
        return fail("One of the numbers breaks a database rule (check the amounts and hours).", 400)
    return fail(f"Could not {action} experiment: {e}", 500)


# Door 1: GET /api/experiments/  ->  list all (Admin / Lab Staff)
#         optional: ?lab_id=1  ?user_id=3  ?from=2026-09-01  ?to=2026-09-30
@experiments_bp.route("/")
@roles_required(*STAFF_ROLES)
def list_experiments():
    conditions = []
    params = []

    lab_id = request.args.get("lab_id", type=int)
    if lab_id is not None:
        conditions.append("x.lab_id = %s")
        params.append(lab_id)

    user_id = request.args.get("user_id", type=int)
    if user_id is not None:
        conditions.append("x.user_id = %s")
        params.append(user_id)

    for name, operator in (("from", ">="), ("to", "<=")):
        text = request.args.get(name)
        if text:
            day = parse_date(text)
            if day is None:
                return fail(f"{name} must look like 2026-10-01", 400)
            conditions.append(f"x.experiment_date {operator} %s")
            params.append(day)

    sql = LIST_SELECT
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY x.experiment_date DESC, x.log_id DESC"

    try:
        return ok(fetch_all(sql, tuple(params)))
    except Exception as e:
        return fail(f"Could not load experiments: {e}", 500)


# Door 2: GET /api/experiments/mine  ->  only MY experiments
@experiments_bp.route("/mine")
@login_required
def my_experiments():
    try:
        rows = fetch_all(
            LIST_SELECT
            + "WHERE x.user_id = %s ORDER BY x.experiment_date DESC, x.log_id DESC",
            (session["user_id"],),
        )
        return ok(rows)
    except Exception as e:
        return fail(f"Could not load your experiments: {e}", 500)


# Door 3: GET /api/experiments/2  ->  ONE experiment with its chemicals and machines
#         (the owner, or Admin / Lab Staff)
@experiments_bp.route("/<int:log_id>")
@login_required
def get_experiment(log_id):
    try:
        row = fetch_one(FULL_SELECT + "WHERE x.log_id = %s", (log_id,))
        if row is None:
            return fail("Experiment not found", 404)
        if row["user_id"] != session["user_id"] and session.get("role") not in STAFF_ROLES:
            return fail("You can only see your own experiments", 403)

        chemicals, equipment = load_details(log_id)
        row["chemicals"] = chemicals
        row["equipment"] = equipment
        return ok(row)
    except Exception as e:
        return fail(f"Could not load experiment: {e}", 500)


# Door 4: POST /api/experiments/  ->  log a NEW experiment (in MY name)
@experiments_bp.route("/", methods=["POST"])
@login_required
def create_experiment():
    data = request.get_json(silent=True) or {}

    values, problem = read_experiment(data)
    if problem:
        return fail(problem, 400)
    chemicals, problem = read_chemicals(data.get("chemicals"))
    if problem:
        return fail(problem, 400)
    equipment, problem = read_equipment(data.get("equipment"))
    if problem:
        return fail(problem, 400)

    try:
        # All-or-nothing: the main card and its sticky notes are saved together
        with transaction() as cur:
            error = check_things_exist(cur, values["lab_id"], chemicals, equipment)
            if error is not None:
                return error

            cur.execute(
                "INSERT INTO EXPERIMENT_LOGS (lab_id, user_id, title, objective, "
                "procedure_notes, observations, result_summary, experiment_date) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    values["lab_id"],
                    session["user_id"],
                    values["title"],
                    values["objective"],
                    values["procedure_notes"],
                    values["observations"],
                    values["result_summary"],
                    values["experiment_date"],
                ),
            )
            new_id = cur.lastrowid
            write_lists(cur, new_id, chemicals, equipment)

        return ok(
            {
                "log_id": new_id,
                "message": "Experiment logged",
                "chemicals_saved": len(chemicals or []),
                "equipment_saved": len(equipment or []),
            }
        )
    except IntegrityError as e:
        return experiment_db_fail(e, "create")
    except Exception as e:
        return fail(f"Could not create experiment: {e}", 500)


# Door 5: PUT /api/experiments/2  ->  CHANGE an experiment (the owner, or Admin / Lab Staff)
# The main fields are replaced. For "chemicals" and "equipment":
#   - left out  -> the old list stays
#   - sent      -> the old list is REPLACED by the new one (an empty list clears it)
@experiments_bp.route("/<int:log_id>", methods=["PUT"])
@login_required
def update_experiment(log_id):
    data = request.get_json(silent=True) or {}

    values, problem = read_experiment(data)
    if problem:
        return fail(problem, 400)
    chemicals, problem = read_chemicals(data.get("chemicals"))
    if problem:
        return fail(problem, 400)
    equipment, problem = read_equipment(data.get("equipment"))
    if problem:
        return fail(problem, 400)

    try:
        with transaction() as cur:
            # Lock this experiment while we change it
            cur.execute(
                "SELECT log_id, user_id FROM EXPERIMENT_LOGS WHERE log_id = %s FOR UPDATE",
                (log_id,),
            )
            row = cur.fetchone()
            if row is None:
                return fail("Experiment not found", 404)
            if row["user_id"] != session["user_id"] and session.get("role") not in STAFF_ROLES:
                return fail("You can only change your own experiments", 403)

            error = check_things_exist(cur, values["lab_id"], chemicals, equipment)
            if error is not None:
                return error

            cur.execute(
                "UPDATE EXPERIMENT_LOGS SET lab_id = %s, title = %s, objective = %s, "
                "procedure_notes = %s, observations = %s, result_summary = %s, "
                "experiment_date = %s WHERE log_id = %s",
                (
                    values["lab_id"],
                    values["title"],
                    values["objective"],
                    values["procedure_notes"],
                    values["observations"],
                    values["result_summary"],
                    values["experiment_date"],
                    log_id,
                ),
            )
            write_lists(cur, log_id, chemicals, equipment)

        return ok({"log_id": log_id, "message": "Experiment updated"})
    except IntegrityError as e:
        return experiment_db_fail(e, "update")
    except Exception as e:
        return fail(f"Could not update experiment: {e}", 500)


# Door 6: DELETE /api/experiments/2  ->  REMOVE an experiment (the owner, or Admin)
# Its chemical and machine rows go with it (the database does that by itself).
@experiments_bp.route("/<int:log_id>", methods=["DELETE"])
@login_required
def delete_experiment(log_id):
    try:
        row = fetch_one(
            "SELECT log_id, user_id FROM EXPERIMENT_LOGS WHERE log_id = %s", (log_id,)
        )
        if row is None:
            return fail("Experiment not found", 404)
        if row["user_id"] != session["user_id"] and session.get("role") != "Admin":
            return fail("Only the owner or an Admin can delete an experiment", 403)

        execute("DELETE FROM EXPERIMENT_LOGS WHERE log_id = %s", (log_id,))
        return ok({"log_id": log_id, "message": "Experiment deleted"})
    except IntegrityError as e:
        return experiment_db_fail(e, "delete")
    except Exception as e:
        return fail(f"Could not delete experiment: {e}", 500)