"""Calculations and local database for the app. No Streamlit code here."""
import sqlite3
from datetime import date, datetime

import bcrypt

DB_PATH = "app.db"

ACTIVITY = {
    "Sedentary (little or no exercise)": 1.2,
    "Light (exercise 1-3 days/week)": 1.375,
    "Moderate (exercise 3-5 days/week)": 1.55,
    "Active (exercise 6-7 days/week)": 1.725,
    "Very active (hard exercise + physical job)": 1.9,
}
GOALS = {
    "Lose weight (about 0.5 kg per week)": -0.5,
    "Maintain weight": 0.0,
    "Gain weight (about 0.5 kg per week)": 0.5,
}
KCAL_PER_KG = 7700
PORTION_FACTORS = {"Small": 0.7, "Medium": 1.0, "Large": 1.4}
MEAL_TYPES = ["Breakfast", "Lunch", "Dinner", "Snack"]
GLASS_ML = 250


# ---------- health calculations ----------
def bmr_mifflin(sex, weight_kg, height_cm, age):
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if sex == "Male" else base - 161


def bmi(weight_kg, height_cm):
    m = height_cm / 100
    return weight_kg / (m * m)


def bmi_category(value):
    if value < 16:
        return "Severely underweight"
    if value < 18.5:
        return "Underweight"
    if value < 25:
        return "Normal weight"
    if value < 30:
        return "Overweight"
    if value < 35:
        return "Obese"
    return "Severely obese"


def daily_target(sex, weight_kg, height_cm, age, activity_label, goal_label):
    """Returns (maintenance_kcal, daily_target_kcal)."""
    tdee = bmr_mifflin(sex, weight_kg, height_cm, age) * ACTIVITY[activity_label]
    change = GOALS[goal_label] * KCAL_PER_KG / 7  # kcal per day
    target = tdee + change
    floor = 1500 if sex == "Male" else 1200  # safety minimum
    return round(tdee), round(max(target, floor))


def meal_nutrition(row, grams):
    f = grams / 100
    return {
        "kcal": round(row["kcal"] * f),
        "protein": round(row["protein"] * f, 1),
        "carbs": round(row["carbs"] * f, 1),
        "fat": round(row["fat"] * f, 1),
    }


def recommendation(meal, eaten_before, target):
    """Template-based advice. meal = nutrition dict, eaten_before = kcal before this meal."""
    total = eaten_before + meal["kcal"]
    share = meal["kcal"] / target * 100
    left = int(round(target - total))
    tips = [f"This meal is about {share:.0f}% of your daily target."]
    if left < 0:
        tips.append(f"With this meal you would be {-left} kcal over your daily target. "
                    "Consider a lighter next meal or a smaller portion.")
    elif left < 300:
        tips.append(f"You would have only {left} kcal left today. Choose light options like salad or fruit.")
    else:
        tips.append(f"You would still have {left} kcal left for today.")
    if meal["fat"] > 25:
        tips.append("This meal is high in fat. Balance it with vegetables and lean protein later.")
    if meal["carbs"] > 80:
        tips.append("This meal is high in carbohydrates. Go easy on sugary drinks with it.")
    if meal["protein"] < 10 and meal["kcal"] > 250:
        tips.append("Low protein for its calories. Adding eggs, chicken or tofu would help.")
    return tips


# ---------- database ----------
def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            username TEXT PRIMARY KEY, pw_hash BLOB NOT NULL,
            sex TEXT, age INTEGER, height_cm REAL, weight_kg REAL,
            activity TEXT, goal TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS meals(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL,
            day TEXT NOT NULL, ts TEXT NOT NULL, food TEXT NOT NULL, grams REAL,
            kcal REAL, protein REAL, carbs REAL, fat REAL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY, username TEXT NOT NULL, created TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS weights(
            username TEXT NOT NULL, day TEXT NOT NULL, kg REAL NOT NULL,
            PRIMARY KEY(username, day))""")
        ucols = [r["name"] for r in c.execute("PRAGMA table_info(users)")]
        if "water_goal" not in ucols:  # custom daily water goal in glasses (NULL = recommended)
            c.execute("ALTER TABLE users ADD COLUMN water_goal INTEGER")
        c.execute("""CREATE TABLE IF NOT EXISTS water(
            username TEXT NOT NULL, day TEXT NOT NULL, glasses INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(username, day))""")
        cols = [r["name"] for r in c.execute("PRAGMA table_info(meals)")]
        if "custom_target" not in ucols:  # user's own daily calorie target (NULL = calculated)
            c.execute("ALTER TABLE users ADD COLUMN custom_target INTEGER")
        if "meal_type" not in cols:  # Breakfast / Lunch / Dinner / Snack
            c.execute("ALTER TABLE meals ADD COLUMN meal_type TEXT")
        if "photo" not in cols:  # upgrade older databases
            c.execute("ALTER TABLE meals ADD COLUMN photo BLOB")
        if "source" not in cols:  # ai / corrected / manual
            c.execute("ALTER TABLE meals ADD COLUMN source TEXT DEFAULT 'ai'")
        if "predicted" not in cols:  # what the AI guessed first (for evaluation)
            c.execute("ALTER TABLE meals ADD COLUMN predicted TEXT")
        if "conf" not in cols:  # the AI's confidence in that guess (0-1)
            c.execute("ALTER TABLE meals ADD COLUMN conf REAL")


def create_user(username, password):
    """Returns (ok, message)."""
    username = username.strip().lower()
    if len(username) < 3:
        return False, "Username must be at least 3 characters."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."
    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    try:
        with _conn() as c:
            c.execute("INSERT INTO users(username, pw_hash) VALUES(?,?)", (username, pw_hash))
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    return True, "Account created."


def check_login(username, password):
    username = username.strip().lower()
    with _conn() as c:
        row = c.execute("SELECT pw_hash FROM users WHERE username=?", (username,)).fetchone()
    if row is None:
        return False
    return bcrypt.checkpw(password.encode(), row["pw_hash"])


def get_user(username):
    with _conn() as c:
        row = c.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
    return dict(row) if row else None


def save_profile(username, sex, age, height_cm, weight_kg, activity, goal):
    with _conn() as c:
        old = c.execute("SELECT weight_kg FROM users WHERE username=?", (username,)).fetchone()
        has_log = c.execute("SELECT 1 FROM weights WHERE username=? LIMIT 1", (username,)).fetchone()
        c.execute("""UPDATE users SET sex=?, age=?, height_cm=?, weight_kg=?, activity=?, goal=?
                     WHERE username=?""", (sex, age, height_cm, weight_kg, activity, goal, username))
        changed = old is None or old["weight_kg"] is None or abs(old["weight_kg"] - weight_kg) > 1e-9
        if changed or not has_log:  # keep the weight history in step with the profile
            c.execute("""INSERT INTO weights(username, day, kg) VALUES(?,?,?)
                         ON CONFLICT(username, day) DO UPDATE SET kg=excluded.kg""",
                      (username, date.today().isoformat(), weight_kg))


def add_meal(username, food, grams, nutrition, photo=None, source="ai", predicted=None, conf=None, meal_type=None,
             day=None, ts=None):
    """day (YYYY-MM-DD) and ts (HH:MM) say when it was eaten; both default to now."""
    now = datetime.now()
    with _conn() as c:
        c.execute("""INSERT INTO meals(username, day, ts, food, grams, kcal, protein, carbs, fat, photo, source, predicted, conf, meal_type)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (username, day or now.date().isoformat(), ts or now.strftime("%H:%M"), food, grams,
                   nutrition["kcal"], nutrition["protein"], nutrition["carbs"], nutrition["fat"], photo, source, predicted, conf, meal_type))


def meals_today(username):
    with _conn() as c:
        rows = c.execute("SELECT * FROM meals WHERE username=? AND day=? ORDER BY ts, id",
                         (username, date.today().isoformat())).fetchall()
    return [dict(r) for r in rows]


def get_meal(meal_id, username):
    with _conn() as c:
        row = c.execute("SELECT * FROM meals WHERE id=? AND username=?", (meal_id, username)).fetchone()
    return dict(row) if row else None


def update_meal(meal_id, username, food, grams, nutrition, meal_type, day, ts):
    """Rewrites one meal of this user. Returns True if a row was changed."""
    with _conn() as c:
        cur = c.execute("""UPDATE meals SET food=?, grams=?, kcal=?, protein=?, carbs=?, fat=?, meal_type=?, day=?, ts=?
                           WHERE id=? AND username=?""",
                        (food, grams, nutrition["kcal"], nutrition["protein"], nutrition["carbs"], nutrition["fat"],
                         meal_type, day, ts, meal_id, username))
    return cur.rowcount > 0


def delete_meal(meal_id, username):
    with _conn() as c:
        c.execute("DELETE FROM meals WHERE id=? AND username=?", (meal_id, username))


# ---------- sessions (cookie login for the web app) ----------
def create_session(username):
    import secrets
    token = secrets.token_urlsafe(32)
    with _conn() as c:
        c.execute("INSERT INTO sessions(token, username, created) VALUES(?,?,?)",
                  (token, username.strip().lower(), datetime.now().isoformat()))
    return token


def session_user(token):
    with _conn() as c:
        row = c.execute("SELECT username FROM sessions WHERE token=?", (token,)).fetchone()
    return row["username"] if row else None


def delete_session(token):
    with _conn() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (token,))


# ---------- extra queries ----------
def get_meal_photo(meal_id, username):
    with _conn() as c:
        row = c.execute("SELECT photo FROM meals WHERE id=? AND username=?", (meal_id, username)).fetchone()
    return row["photo"] if row and row["photo"] else None


def week_totals(username, days=7):
    """List of (iso_day, kcal) for the last `days` days, oldest first, zeros included."""
    from datetime import timedelta
    today = date.today()
    wanted = [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    with _conn() as c:
        rows = c.execute("SELECT day, SUM(kcal) AS k FROM meals WHERE username=? AND day>=? GROUP BY day",
                         (username, wanted[0])).fetchall()
    got = {r["day"]: r["k"] for r in rows}
    return [(d, round(got.get(d, 0) or 0)) for d in wanted]


# ---------- meal type, water, history ----------
def default_meal_type(hour=None):
    h = datetime.now().hour if hour is None else hour
    if h < 11:
        return "Breakfast"
    if h < 15:
        return "Lunch"
    if h < 18:
        return "Snack"
    return "Dinner"


def water_goal_glasses(weight_kg):
    """About 35 ml per kg of body weight, in 250 ml glasses, kept between 6 and 14."""
    return max(6, min(14, round(weight_kg * 35 / GLASS_ML)))


def get_water(username, day=None):
    day = day or date.today().isoformat()
    with _conn() as c:
        row = c.execute("SELECT glasses FROM water WHERE username=? AND day=?", (username, day)).fetchone()
    return row["glasses"] if row else 0


def change_water(username, delta):
    """Add or remove glasses for today. Returns the new count (never below 0, never above 30)."""
    day = date.today().isoformat()
    new = max(0, min(30, get_water(username, day) + delta))
    with _conn() as c:
        c.execute("""INSERT INTO water(username, day, glasses) VALUES(?,?,?)
                     ON CONFLICT(username, day) DO UPDATE SET glasses=excluded.glasses""",
                  (username, day, new))
    return new


def meals_on(username, day):
    with _conn() as c:
        rows = c.execute("SELECT * FROM meals WHERE username=? AND day=? ORDER BY ts, id", (username, day)).fetchall()
    return [dict(r) for r in rows]


def history(username, days=60):
    """Days that have meals or water, newest first: [{day, kcal, meals, glasses}]."""
    from datetime import timedelta
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    with _conn() as c:
        m = c.execute("""SELECT day, SUM(kcal) AS k, COUNT(*) AS n FROM meals
                         WHERE username=? AND day>=? GROUP BY day""", (username, start)).fetchall()
        w = c.execute("SELECT day, glasses FROM water WHERE username=? AND day>=? AND glasses>0",
                      (username, start)).fetchall()
    out = {}
    for r in m:
        out[r["day"]] = {"day": r["day"], "kcal": round(r["k"] or 0), "meals": r["n"], "glasses": 0}
    for r in w:
        out.setdefault(r["day"], {"day": r["day"], "kcal": 0, "meals": 0, "glasses": 0})["glasses"] = r["glasses"]
    return sorted(out.values(), key=lambda d: d["day"], reverse=True)


# ---------- water goal ----------
def water_goal(user):
    """The user's own goal if they set one, otherwise the recommended one."""
    if user.get("water_goal"):
        return int(user["water_goal"])
    return water_goal_glasses(user["weight_kg"] or 60)


def set_water_goal(username, glasses):
    """glasses = 4..20, or None to go back to the recommended goal."""
    with _conn() as c:
        c.execute("UPDATE users SET water_goal=? WHERE username=?", (glasses, username))


# ---------- weight tracker ----------
def weights(username):
    with _conn() as c:
        rows = c.execute("SELECT day, kg FROM weights WHERE username=? ORDER BY day", (username,)).fetchall()
    return [{"day": r["day"], "kg": r["kg"]} for r in rows]


def _sync_profile_weight(c, username):
    """The profile weight is always the most recent logged weight (drives BMI and calorie target)."""
    row = c.execute("SELECT kg FROM weights WHERE username=? ORDER BY day DESC LIMIT 1", (username,)).fetchone()
    if row:
        c.execute("UPDATE users SET weight_kg=? WHERE username=?", (row["kg"], username))


def log_weight(username, kg):
    with _conn() as c:
        c.execute("""INSERT INTO weights(username, day, kg) VALUES(?,?,?)
                     ON CONFLICT(username, day) DO UPDATE SET kg=excluded.kg""",
                  (username, date.today().isoformat(), kg))
        _sync_profile_weight(c, username)


def delete_weight(username, day):
    with _conn() as c:
        n = c.execute("SELECT COUNT(*) AS n FROM weights WHERE username=?", (username,)).fetchone()["n"]
        if n <= 1:
            return False  # keep at least one entry so the profile always has a weight
        c.execute("DELETE FROM weights WHERE username=? AND day=?", (username, day))
        _sync_profile_weight(c, username)
    return True


def weight_summary(username):
    """Latest weight and the change over the last 30 days (None if not enough data)."""
    from datetime import timedelta
    rows = weights(username)
    if not rows:
        return None
    latest = rows[-1]
    cutoff = (date.today() - timedelta(days=30)).isoformat()
    recent = [r for r in rows if r["day"] >= cutoff]
    change = round(latest["kg"] - recent[0]["kg"], 1) if len(recent) >= 2 else None
    return {"kg": latest["kg"], "day": latest["day"], "change_30d": change, "count": len(rows)}


# ---------- account settings ----------
def verify_password(username, password):
    return check_login(username, password)


def change_password(username, new_password, keep_token=None):
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters."
    pw_hash = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())
    with _conn() as c:
        c.execute("UPDATE users SET pw_hash=? WHERE username=?", (pw_hash, username))
        # sign out every other device
        c.execute("DELETE FROM sessions WHERE username=? AND token<>?", (username, keep_token or ""))
    return True, "Password changed."


def rename_user(old, new):
    new = new.strip().lower()
    if len(new) < 3:
        return False, "Username must be at least 3 characters."
    if len(new) > 30 or not all(ch.isalnum() or ch in "._-" for ch in new):
        return False, "Use letters, numbers, dot, dash or underscore only."
    if new == old:
        return False, "That is already your username."
    try:
        with _conn() as c:
            c.execute("UPDATE users SET username=? WHERE username=?", (new, old))
            for t in ("meals", "water", "weights", "sessions"):
                c.execute(f"UPDATE {t} SET username=? WHERE username=?", (new, old))
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    return True, new


def delete_user(username):
    with _conn() as c:
        for t in ("meals", "water", "weights", "sessions", "users"):
            c.execute(f"DELETE FROM {t} WHERE username=?", (username,))


def export_meals(username):
    with _conn() as c:
        rows = c.execute("""SELECT day, ts, meal_type, food, grams, kcal, protein, carbs, fat
                            FROM meals WHERE username=? ORDER BY day, id""", (username,)).fetchall()
    return [dict(r) for r in rows]


# ---------- progress ----------
def logging_streak(username):
    """Days in a row with at least one meal, counting back from today (or yesterday if nothing yet today)."""
    from datetime import timedelta
    with _conn() as c:
        have = {r["day"] for r in c.execute("SELECT DISTINCT day FROM meals WHERE username=?", (username,))}
    d = date.today()
    if d.isoformat() not in have:
        d -= timedelta(days=1)
    n = 0
    while d.isoformat() in have:
        n += 1
        d -= timedelta(days=1)
    return n


def progress(username, days, target, health, goal_glasses):
    from datetime import timedelta
    today = date.today()
    wanted = [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    with _conn() as c:
        meals = [dict(r) for r in c.execute(
            "SELECT day, food, grams, kcal, protein, carbs, fat, meal_type FROM meals WHERE username=? AND day>=?",
            (username, wanted[0]))]
        water = {r["day"]: r["glasses"] for r in c.execute(
            "SELECT day, glasses FROM water WHERE username=? AND day>=?", (username, wanted[0]))}
    per = {d: {"day": d, "kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "meals": 0, "glasses": water.get(d, 0)}
           for d in wanted}
    for m in meals:
        p = per[m["day"]]
        p["kcal"] += m["kcal"]; p["protein"] += m["protein"]; p["carbs"] += m["carbs"]; p["fat"] += m["fat"]; p["meals"] += 1
    series = [{**p, "kcal": round(p["kcal"])} for p in per.values()]
    logged = [p for p in series if p["meals"] > 0]
    n = len(logged)
    tot = lambda k: sum(p[k] for p in logged)
    summary = {
        "days": days, "days_logged": n,
        "avg_kcal": round(tot("kcal") / n) if n else 0,
        "days_within": sum(1 for p in logged if p["kcal"] <= target * 1.1),
        "avg_protein": round(tot("protein") / n) if n else 0,
        "avg_carbs": round(tot("carbs") / n) if n else 0,
        "avg_fat": round(tot("fat") / n) if n else 0,
        "avg_glasses": round(sum(p["glasses"] for p in series) / days, 1),
        "days_water_goal": sum(1 for p in series if p["glasses"] >= goal_glasses),
        "streak": logging_streak(username),
    }
    by_type = {}
    for m in meals:
        by_type[m["meal_type"] or "Snack"] = by_type.get(m["meal_type"] or "Snack", 0) + m["kcal"]
    fav = {}
    for m in meals:
        f = fav.setdefault(m["food"], {"food": m["food"], "count": 0, "kcal": 0.0, "grams": 0.0})
        f["count"] += 1; f["kcal"] += m["kcal"]; f["grams"] += m["grams"]
    favourites = sorted(fav.values(), key=lambda f: (-f["count"], -f["kcal"]))[:8]
    for f in favourites:
        f["avg_grams"] = round(f["grams"] / f["count"]); f["avg_kcal"] = round(f["kcal"] / f["count"])
        del f["grams"], f["kcal"]
    tot_k = sum(m["kcal"] for m in meals)
    avg_health = round(sum(health.get(m["food"], 50) * m["kcal"] for m in meals) / tot_k) if tot_k else None
    weights_in = [w for w in weights(username) if w["day"] >= wanted[0]]
    return {"target": target, "series": series, "summary": summary,
            "by_meal_type": {k: round(v) for k, v in by_type.items()},
            "favourites": favourites, "avg_health": avg_health, "weights": weights_in}


def set_custom_target(username, kcal):
    """kcal = 1000..5000, or None to go back to the calculated target."""
    with _conn() as c:
        c.execute("UPDATE users SET custom_target=? WHERE username=?", (kcal, username))
