"""FYP NutriTracker web server (FastAPI). Run with:  python -m uvicorn server:app --host 0.0.0.0 --port 8000"""
import hashlib
from datetime import date, datetime, timedelta
from typing import Optional
import io
import json
import os
import time
from contextlib import asynccontextmanager

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

import health
import logic

BASE = os.path.dirname(os.path.abspath(__file__))
logic.DB_PATH = os.path.join(BASE, "app.db")
MODEL_PATH = os.path.join(BASE, "nutritrak_mobilenetv2.keras")
CLASSES_PATH = os.path.join(BASE, "class_names.json")
CONFIDENCE_THRESHOLD = 0.5
FAKE_MODEL = bool(os.environ.get("FAKE_MODEL"))  # developer testing only
MAX_UPLOAD = 8 * 1024 * 1024

STATE = {"model": None, "classes": [], "foods": None}
FAILED = {}  # login rate limiting: key -> list of timestamps


def pretty(name):
    return name.replace("_", " ").title()


@asynccontextmanager
async def lifespan(app):
    logic.init_db()
    STATE["foods"] = pd.read_csv(os.path.join(BASE, "nutrition.csv")).set_index("food")
    STATE["health"] = {f: health.health_score(f, r.kcal, r.protein, r.fat) for f, r in STATE["foods"].iterrows()}
    if os.path.exists(CLASSES_PATH):
        STATE["classes"] = json.load(open(CLASSES_PATH))
    if FAKE_MODEL:
        STATE["classes"] = STATE["classes"] or list(STATE["foods"].index[:20])
        print("Running with FAKE model (testing only)")
    elif os.path.exists(MODEL_PATH):
        try:
            import keras
            STATE["model"] = keras.saving.load_model(MODEL_PATH)
            print("Model loaded.")
        except Exception as e:  # keep the server up so the rest of the app still works
            print("Could not load model:", e)
    else:
        print("Model file not found, photo recognition disabled.")
    yield


app = FastAPI(lifespan=lifespan)


# ---------------- helpers ----------------
def current_user(request: Request):
    token = request.cookies.get("session")
    user = logic.session_user(token) if token else None
    if not user:
        raise HTTPException(401, "Not signed in")
    return user


def food_row(food):
    foods = STATE["foods"]
    if food not in foods.index:
        raise HTTPException(400, "Unknown food")
    return foods.loc[food]


def check_when(day, hhmm):
    """Validates a chosen eating time. Returns (day_iso, 'HH:MM'). Not in the future, at most a year back."""
    try:
        d = date.fromisoformat(day)
        t = datetime.strptime(hhmm, "%H:%M")
    except (TypeError, ValueError):
        raise HTTPException(400, "Pick a valid date and time")
    now = datetime.now()
    if datetime.combine(d, t.time()) > now + timedelta(minutes=5):
        raise HTTPException(400, "That time is in the future")
    if d < now.date() - timedelta(days=365):
        raise HTTPException(400, "That date is too far back")
    return d.isoformat(), t.strftime("%H:%M")


def meal_json(m):
    return {"id": m["id"], "day": m["day"], "ts": m["ts"], "food": m["food"], "label": pretty(m["food"]),
            "grams": m["grams"], "kcal": m["kcal"], "protein": m["protein"],
            "carbs": m["carbs"], "fat": m["fat"], "has_photo": bool(m.get("photo")),
            "source": m.get("source"), "meal_type": m.get("meal_type") or "Snack",
            "health": STATE["health"].get(m["food"])}


def clean(nut):
    return {k: float(v) for k, v in nut.items()}


def targets(u):
    maintenance, target = logic.daily_target(u["sex"], u["weight_kg"], u["height_cm"], u["age"],
                                             u["activity"], u["goal"])
    val = logic.bmi(u["weight_kg"], u["height_cm"])
    custom = u.get("custom_target")
    final = int(custom) if custom else target
    return {"bmi": round(val, 1), "category": logic.bmi_category(val),
            "maintenance": maintenance, "target": final, "weekly": final * 7,
            "calculated": target, "custom": bool(custom),
            "floor": 1500 if u["sex"] == "Male" else 1200}


def set_session(response, username):
    response.set_cookie("session", logic.create_session(username), httponly=True, samesite="lax",
                        max_age=60 * 60 * 24 * 30)


def check_rate(key):
    now = time.time()
    FAILED[key] = [t for t in FAILED.get(key, []) if now - t < 600]
    if len(FAILED[key]) >= 10:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")


# ---------------- public ----------------
@app.get("/api/options")
def options():
    return {"activity": list(logic.ACTIVITY), "goals": list(logic.GOALS),
            "portion_factors": logic.PORTION_FACTORS, "threshold": CONFIDENCE_THRESHOLD,
            "meal_types": logic.MEAL_TYPES, "default_meal_type": logic.default_meal_type(),
            "glass_ml": logic.GLASS_ML}


@app.get("/api/foods")
def foods():
    df = STATE["foods"]
    return [{"food": f, "label": pretty(f), "kcal": float(r.kcal), "protein": float(r.protein),
             "carbs": float(r.carbs), "fat": float(r.fat), "serving_g": float(r.serving_g),
             "health": STATE["health"][f], "health_label": health.health_label(STATE["health"][f])}
            for f, r in df.iterrows()]


class Creds(BaseModel):
    username: str
    password: str


@app.post("/api/signup")
def signup(c: Creds, response: Response):
    ok, msg = logic.create_user(c.username, c.password)
    if not ok:
        raise HTTPException(400, msg)
    set_session(response, c.username)
    return {"ok": True}


@app.post("/api/login")
def login(c: Creds, request: Request, response: Response):
    key = f"{c.username.strip().lower()}|{request.client.host if request.client else ''}"
    check_rate(key)
    if not logic.check_login(c.username, c.password):
        FAILED.setdefault(key, []).append(time.time())
        raise HTTPException(401, "Wrong username or password")
    set_session(response, c.username)
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get("session")
    if token:
        logic.delete_session(token)
    response.delete_cookie("session")
    return {"ok": True}


# ---------------- signed-in ----------------
@app.get("/api/me")
def me(username: str = Depends(current_user)):
    u = logic.get_user(username)
    out = {"username": username, "profile": None, "stats": None, "today": None, "week": None}
    if u and u["age"]:
        out["profile"] = {k: u[k] for k in ("sex", "age", "height_cm", "weight_kg", "activity", "goal")}
        out["stats"] = targets(u)
        meals = logic.meals_today(username)
        out["today"] = {
            "eaten": sum(m["kcal"] for m in meals),
            "protein": sum(m["protein"] for m in meals),
            "carbs": sum(m["carbs"] for m in meals),
            "fat": sum(m["fat"] for m in meals),
            "meals": [meal_json(m) for m in meals],
        }
        out["week"] = [{"day": d, "kcal": k} for d, k in logic.week_totals(username)]
        out["water"] = {"glasses": logic.get_water(username),
                        "goal": logic.water_goal(u), "custom": bool(u.get("water_goal")),
                        "recommended": logic.water_goal_glasses(u["weight_kg"]), "glass_ml": logic.GLASS_ML}
        out["weight"] = logic.weight_summary(username)
    return out


class Profile(BaseModel):
    sex: str
    age: int
    height_cm: float
    weight_kg: float
    activity: str
    goal: str


@app.post("/api/profile")
def save_profile(p: Profile, username: str = Depends(current_user)):
    if p.sex not in ("Male", "Female"):
        raise HTTPException(400, "Pick Male or Female")
    if not 10 <= p.age <= 100:
        raise HTTPException(400, "Age must be between 10 and 100")
    if not 100 <= p.height_cm <= 250:
        raise HTTPException(400, "Height must be between 100 and 250 cm")
    if not 25 <= p.weight_kg <= 300:
        raise HTTPException(400, "Weight must be between 25 and 300 kg")
    if p.activity not in logic.ACTIVITY or p.goal not in logic.GOALS:
        raise HTTPException(400, "Invalid activity level or goal")
    logic.save_profile(username, p.sex, p.age, p.height_cm, p.weight_kg, p.activity, p.goal)
    return {"ok": True}


def predict_probs(img_bytes):
    classes = STATE["classes"]
    if FAKE_MODEL:
        h = int(hashlib.md5(img_bytes).hexdigest(), 16)
        rng = np.random.default_rng(h % (2 ** 32))
        p = rng.random(len(classes)) ** 4
        p[h % len(classes)] += 4 if (h % 2 == 0) else 0.6
        return p / p.sum()
    if STATE["model"] is None:
        raise HTTPException(503, "Food recognition is not available right now. Use search instead.")
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB").resize((224, 224))
    arr = np.asarray(img, dtype="float32")[None]  # raw 0-255 pixels; scaling is inside the model
    return STATE["model"].predict(arr, verbose=0)[0]


@app.post("/api/predict")
async def predict(image: UploadFile = File(...), username: str = Depends(current_user)):
    data = await image.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Image too large")
    try:
        probs = predict_probs(data)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Could not read that image")
    order = np.argsort(probs)[::-1][:3]
    return {"preds": [{"food": STATE["classes"][i], "label": pretty(STATE["classes"][i]),
                       "conf": float(probs[i])} for i in order]}


class Preview(BaseModel):
    food: str
    grams: float


@app.post("/api/preview")
def preview(p: Preview, username: str = Depends(current_user)):
    if not 1 <= p.grams <= 5000:
        raise HTTPException(400, "Portion must be between 1 and 5000 g")
    meal = clean(logic.meal_nutrition(food_row(p.food), p.grams))
    u = logic.get_user(username)
    target = targets(u)["target"]
    eaten = sum(m["kcal"] for m in logic.meals_today(username))
    return {"meal": meal, "tips": logic.recommendation(meal, eaten, target)}


@app.post("/api/meal")
async def add_meal(food: str = Form(...), grams: float = Form(...), source: str = Form("ai"),
                   predicted: str = Form(None), conf: float = Form(None),
                   meal_type: str = Form(None), day: str = Form(None), time: str = Form(None),
                   photo: UploadFile = File(None), username: str = Depends(current_user)):
    if not 1 <= grams <= 5000:
        raise HTTPException(400, "Portion must be between 1 and 5000 g")
    if source not in ("ai", "corrected", "manual"):
        source = "ai"
    meal = logic.meal_nutrition(food_row(food), grams)
    if meal_type not in logic.MEAL_TYPES:
        meal_type = logic.default_meal_type()
    when_day = when_ts = None
    if day or time:
        now = datetime.now()
        when_day, when_ts = check_when(day or now.date().isoformat(), time or now.strftime("%H:%M"))
    if predicted not in STATE["classes"]:
        predicted = None
    if conf is not None and not 0 <= conf <= 1:
        conf = None
    thumb = None
    if photo is not None:
        data = await photo.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Image too large")
        try:
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((240, 240))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=80)
            thumb = buf.getvalue()
        except Exception:
            thumb = None
    logic.add_meal(username, food, grams, meal, photo=thumb, source=source,
                    predicted=predicted, conf=conf, meal_type=meal_type, day=when_day, ts=when_ts)
    return {"ok": True, "meal": clean(meal)}


class MealEdit(BaseModel):
    food: Optional[str] = None
    grams: Optional[float] = None
    meal_type: Optional[str] = None
    day: Optional[str] = None
    time: Optional[str] = None


@app.patch("/api/meal/{meal_id}")
def edit_meal(meal_id: int, p: MealEdit, username: str = Depends(current_user)):
    old = logic.get_meal(meal_id, username)
    if not old:
        raise HTTPException(404, "Meal not found")
    food = p.food if p.food is not None else old["food"]
    grams = p.grams if p.grams is not None else old["grams"]
    if not 1 <= grams <= 5000:
        raise HTTPException(400, "Portion must be between 1 and 5000 g")
    meal_type = p.meal_type if p.meal_type is not None else (old["meal_type"] or "Snack")
    if meal_type not in logic.MEAL_TYPES:
        raise HTTPException(400, "Pick Breakfast, Lunch, Dinner or Snack")
    nutrition = logic.meal_nutrition(food_row(food), grams)
    day, ts = old["day"], old["ts"]
    if p.day is not None or p.time is not None:
        day, ts = check_when(p.day or old["day"], p.time or old["ts"])
    logic.update_meal(meal_id, username, food, grams, nutrition, meal_type, day, ts)
    return {"ok": True, "meal": clean(nutrition)}


@app.delete("/api/meal/{meal_id}")
def remove_meal(meal_id: int, username: str = Depends(current_user)):
    logic.delete_meal(meal_id, username)
    return {"ok": True}


@app.get("/api/meal/{meal_id}/photo")
def meal_photo(meal_id: int, username: str = Depends(current_user)):
    data = logic.get_meal_photo(meal_id, username)
    if not data:
        raise HTTPException(404, "No photo")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


class WaterChange(BaseModel):
    delta: int


@app.post("/api/water")
def water(w: WaterChange, username: str = Depends(current_user)):
    if w.delta not in (-1, 1):
        raise HTTPException(400, "Change water by one glass at a time")
    u = logic.get_user(username)
    glasses = logic.change_water(username, w.delta)
    return {"glasses": glasses, "goal": logic.water_goal(u)}


# ---- account settings ----
def check_password_for(username, password):
    key = f"acct|{username}"
    check_rate(key)
    if not logic.verify_password(username, password):
        FAILED.setdefault(key, []).append(time.time())
        raise HTTPException(401, "Current password is wrong")


class PasswordChange(BaseModel):
    current: str
    new: str


@app.post("/api/account/password")
def account_password(p: PasswordChange, request: Request, username: str = Depends(current_user)):
    check_password_for(username, p.current)
    ok, msg = logic.change_password(username, p.new, keep_token=request.cookies.get("session"))
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True}


class UsernameChange(BaseModel):
    new: str
    password: str


@app.post("/api/account/username")
def account_username(p: UsernameChange, username: str = Depends(current_user)):
    check_password_for(username, p.password)
    ok, msg = logic.rename_user(username, p.new)
    if not ok:
        raise HTTPException(400, msg)
    return {"ok": True, "username": msg}


class AccountDelete(BaseModel):
    password: str


@app.post("/api/account/delete")
def account_delete(p: AccountDelete, response: Response, username: str = Depends(current_user)):
    check_password_for(username, p.password)
    logic.delete_user(username)
    response.delete_cookie("session")
    return {"ok": True}


@app.get("/api/export")
def export(what: str = "meals", username: str = Depends(current_user)):
    import csv
    buf = io.StringIO()
    w = csv.writer(buf)
    if what == "weights":
        w.writerow(["date", "weight_kg"])
        for r in logic.weights(username):
            w.writerow([r["day"], r["kg"]])
        name = "my_weight_log.csv"
    else:
        w.writerow(["date", "time", "meal_type", "food", "grams", "kcal", "protein_g", "carbs_g", "fat_g"])
        for r in logic.export_meals(username):
            w.writerow([r["day"], r["ts"], r["meal_type"] or "", pretty(r["food"]), r["grams"], r["kcal"],
                        r["protein"], r["carbs"], r["fat"]])
        name = "my_meals.csv"
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/progress")
def progress(days: int = 7, username: str = Depends(current_user)):
    if days not in (7, 30, 90):
        raise HTTPException(400, "Pick 7, 30 or 90 days")
    u = logic.get_user(username)
    if not (u and u["age"]):
        raise HTTPException(400, "Finish your profile first")
    out = logic.progress(username, days, targets(u)["target"], STATE["health"], logic.water_goal(u))
    for f in out["favourites"]:
        f["label"] = pretty(f["food"])
        f["health"] = STATE["health"].get(f["food"])
    return out


class CalorieTarget(BaseModel):
    kcal: int | None = None   # None = back to the calculated target


@app.post("/api/target")
def set_target(t: CalorieTarget, username: str = Depends(current_user)):
    if t.kcal is not None and not 1000 <= t.kcal <= 5000:
        raise HTTPException(400, "Calorie target must be between 1000 and 5000 kcal")
    logic.set_custom_target(username, t.kcal)
    return targets(logic.get_user(username))


class WaterGoal(BaseModel):
    glasses: int | None = None   # None = back to the recommended goal


@app.post("/api/water-goal")
def water_goal_set(w: WaterGoal, username: str = Depends(current_user)):
    if w.glasses is not None and not 4 <= w.glasses <= 20:
        raise HTTPException(400, "Water goal must be between 4 and 20 glasses")
    logic.set_water_goal(username, w.glasses)
    u = logic.get_user(username)
    return {"goal": logic.water_goal(u), "custom": bool(u.get("water_goal")),
            "recommended": logic.water_goal_glasses(u["weight_kg"] or 60)}


class WeightLog(BaseModel):
    kg: float


@app.get("/api/weights")
def weights_list(username: str = Depends(current_user)):
    return {"entries": logic.weights(username), "summary": logic.weight_summary(username)}


@app.post("/api/weight")
def weight_log(w: WeightLog, username: str = Depends(current_user)):
    if not 25 <= w.kg <= 300:
        raise HTTPException(400, "Weight must be between 25 and 300 kg")
    logic.log_weight(username, round(w.kg, 1))
    return {"ok": True}


@app.delete("/api/weight/{day}")
def weight_delete(day: str, username: str = Depends(current_user)):
    try:
        date.fromisoformat(day)
    except ValueError:
        raise HTTPException(400, "Bad date")
    if not logic.delete_weight(username, day):
        raise HTTPException(400, "Keep at least one weight entry")
    return {"ok": True}


@app.get("/api/history")
def history(username: str = Depends(current_user)):
    u = logic.get_user(username)
    target = targets(u)["target"] if u and u["age"] else None
    return {"target": target, "days": logic.history(username)}


@app.get("/api/day/{day}")
def day_detail(day: str, username: str = Depends(current_user)):
    try:
        date.fromisoformat(day)
    except ValueError:
        raise HTTPException(400, "Bad date")
    u = logic.get_user(username)
    meals = logic.meals_on(username, day)
    return {"day": day, "target": targets(u)["target"] if u and u["age"] else None,
            "eaten": sum(m["kcal"] for m in meals), "protein": sum(m["protein"] for m in meals),
            "carbs": sum(m["carbs"] for m in meals), "fat": sum(m["fat"] for m in meals),
            "meals": [meal_json(m) for m in meals],
            "water": {"glasses": logic.get_water(username, day),
                      "goal": logic.water_goal(u) if u and u["weight_kg"] else 8}}


# ---------------- frontend ----------------
@app.get("/")
def index():
    return FileResponse(os.path.join(BASE, "static", "index.html"))


app.mount("/", StaticFiles(directory=os.path.join(BASE, "static")), name="static")
