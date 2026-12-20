"""Automated tests for the nutrition tracker (run: python -m pytest tests -v).
The photo-prediction endpoint uses a FAKE model (FAKE_MODEL=1), so these tests check the
app around the model, not its accuracy. Accuracy comes from the Colab test-set evaluation."""
import io
import os
import tempfile

os.environ["FAKE_MODEL"] = "1"
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import logic
import health
import server

ACT = list(logic.ACTIVITY)
GOAL = list(logic.GOALS)
PROFILE = {"sex": "Male", "age": 25, "height_cm": 175, "weight_kg": 70, "activity": ACT[2], "goal": GOAL[1]}


@pytest.fixture()
def client():
    d = tempfile.mkdtemp()
    logic.DB_PATH = os.path.join(d, "t.db")
    server.FAILED.clear()
    with TestClient(server.app) as c:
        yield c


@pytest.fixture(scope="module", autouse=True)
def _startup():
    d = tempfile.mkdtemp(); logic.DB_PATH = os.path.join(d, "m.db")
    with TestClient(server.app):
        yield


def signed(client, name="alice", pw="secret1"):
    assert client.post("/api/signup", json={"username": name, "password": pw}).status_code == 200
    assert client.post("/api/profile", json=PROFILE).status_code == 200
    return client


def img_bytes(color=(200, 50, 50)):
    b = io.BytesIO(); Image.new("RGB", (64, 64), color).save(b, "JPEG"); return b.getvalue()


# ---------- unit: calculations ----------
def test_bmr_male():
    assert logic.bmr_mifflin("Male", 70, 175, 25) == pytest.approx(1673.75)

def test_bmr_female():
    assert logic.bmr_mifflin("Female", 60, 165, 30) == pytest.approx(1320.25)

def test_bmi_value():
    assert logic.bmi(70, 175) == pytest.approx(22.86, abs=0.01)

@pytest.mark.parametrize("v,cat", [(15, "Severely underweight"), (17, "Underweight"), (22, "Normal weight"),
                                   (27, "Overweight"), (32, "Obese"), (40, "Severely obese")])
def test_bmi_categories(v, cat):
    assert logic.bmi_category(v) == cat

def test_target_maintain():
    m, t = logic.daily_target("Male", 70, 175, 25, ACT[2], GOAL[1])
    assert m == t == round(1673.75 * 1.55)

def test_target_lose_is_550_below():
    m, t = logic.daily_target("Male", 70, 175, 25, ACT[2], GOAL[0])
    assert m - t == 550

def test_target_gain_is_550_above():
    m, t = logic.daily_target("Male", 70, 175, 25, ACT[2], GOAL[2])
    assert t - m == 550

def test_target_safety_floor_female():
    _, t = logic.daily_target("Female", 45, 150, 60, ACT[0], GOAL[0])
    assert t == 1200

def test_target_safety_floor_male():
    _, t = logic.daily_target("Male", 50, 150, 70, ACT[0], GOAL[0])
    assert t == 1500

def test_meal_nutrition_scales_with_grams():
    row = {"kcal": 200, "protein": 10, "carbs": 20, "fat": 5}
    assert logic.meal_nutrition(row, 150) == {"kcal": 300, "protein": 15.0, "carbs": 30.0, "fat": 7.5}

def test_recommendation_over_target():
    tips = logic.recommendation({"kcal": 800, "protein": 20, "carbs": 50, "fat": 10}, 1500, 2000)
    assert any("over your daily target" in t for t in tips)

def test_recommendation_high_fat_and_carbs_and_low_protein():
    tips = logic.recommendation({"kcal": 600, "protein": 5, "carbs": 90, "fat": 30}, 0, 2000)
    text = " ".join(tips)
    assert "high in fat" in text and "high in carbohydrates" in text and "Low protein" in text

def test_recommendation_plenty_left():
    tips = logic.recommendation({"kcal": 200, "protein": 15, "carbs": 20, "fat": 5}, 0, 2000)
    assert any("still have" in t for t in tips)

def test_water_goal_clamped():
    assert logic.water_goal_glasses(20) == 6 and logic.water_goal_glasses(200) == 14

def test_meal_type_by_hour():
    assert logic.default_meal_type(8) == "Breakfast" and logic.default_meal_type(13) == "Lunch"
    assert logic.default_meal_type(19) == "Dinner"


# ---------- unit: health score ----------
def test_health_score_bounds_all_foods():
    for f, r in server.STATE["foods"].iterrows():
        assert 0 <= health.health_score(f, r.kcal, r.protein, r.fat) <= 100

def test_health_score_order():
    foods = server.STATE["foods"]
    s = lambda f: health.health_score(f, foods.loc[f].kcal, foods.loc[f].protein, foods.loc[f].fat)
    assert s("broccoli") > s("pizza") > s("donuts")
    assert s("apple") > s("soft_drink")

def test_health_labels():
    assert health.health_label(90) == "Great choice" and health.health_label(60) == "Good"
    assert health.health_label(40) == "Fine in moderation" and health.health_label(10) == "Occasional treat"

def test_nutrition_table_complete():
    foods = server.STATE["foods"]
    assert len(foods) == 98 and foods.index.is_unique
    assert (foods[["kcal", "protein", "carbs", "fat"]] >= 0).all().all()

def test_all_30_classes_in_nutrition_table():
    import json
    if not os.path.exists(server.CLASSES_PATH):
        pytest.skip("class_names.json not present in this folder")
    classes = json.load(open(server.CLASSES_PATH))
    assert len(classes) == 30
    assert all(c in server.STATE["foods"].index for c in classes)


# ---------- API: accounts and security ----------
def test_signup_login_logout(client):
    signed(client)
    assert client.get("/api/me").status_code == 200
    client.post("/api/logout")
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json={"username": "alice", "password": "secret1"}).status_code == 200

def test_signup_validation(client):
    assert client.post("/api/signup", json={"username": "ab", "password": "secret1"}).status_code == 400
    assert client.post("/api/signup", json={"username": "abc", "password": "123"}).status_code == 400

def test_duplicate_username(client):
    signed(client)
    assert client.post("/api/signup", json={"username": "ALICE", "password": "secret1"}).status_code == 400

def test_wrong_password_rejected(client):
    signed(client); client.post("/api/logout")
    assert client.post("/api/login", json={"username": "alice", "password": "nope"}).status_code == 401

def test_password_stored_as_bcrypt_hash(client):
    signed(client)
    import sqlite3
    h = sqlite3.connect(logic.DB_PATH).execute("SELECT pw_hash FROM users").fetchone()[0]
    assert h.startswith(b"$2") and b"secret1" not in h

def test_login_rate_limit(client):
    signed(client); client.post("/api/logout")
    codes = [client.post("/api/login", json={"username": "alice", "password": "bad"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    assert client.post("/api/login", json={"username": "alice", "password": "secret1"}).status_code == 429

def test_cookie_is_httponly(client):
    r = client.post("/api/signup", json={"username": "bob12", "password": "secret1"})
    assert "httponly" in r.headers["set-cookie"].lower()

@pytest.mark.parametrize("method,path", [("get", "/api/me"), ("get", "/api/progress?days=7"), ("get", "/api/history"),
                                         ("get", "/api/weights"), ("get", "/api/export"), ("post", "/api/water"),
                                         ("post", "/api/meal"), ("post", "/api/predict"), ("delete", "/api/meal/1")])
def test_endpoints_need_login(client, method, path):
    assert getattr(client, method)(path).status_code == 401

def test_users_cannot_see_each_others_meals(client):
    signed(client, "alice")
    client.post("/api/meal", data={"food": "pizza", "grams": 200})
    mid = client.get("/api/me").json()["today"]["meals"][0]["id"]
    client.post("/api/logout")
    signed(client, "bobby")
    assert client.get("/api/me").json()["today"]["meals"] == []
    client.delete(f"/api/meal/{mid}")
    client.post("/api/logout"); client.post("/api/login", json={"username": "alice", "password": "secret1"})
    assert len(client.get("/api/me").json()["today"]["meals"]) == 1

def test_sql_injection_text_is_harmless(client):
    r = client.post("/api/login", json={"username": "' OR '1'='1", "password": "' OR '1'='1"})
    assert r.status_code == 401

def test_change_password_needs_current(client):
    signed(client)
    assert client.post("/api/account/password", json={"current": "x", "new": "newpass1"}).status_code == 401
    assert client.post("/api/account/password", json={"current": "secret1", "new": "12"}).status_code == 400
    assert client.post("/api/account/password", json={"current": "secret1", "new": "newpass1"}).status_code == 200
    client.post("/api/logout")
    assert client.post("/api/login", json={"username": "alice", "password": "newpass1"}).status_code == 200

def test_rename_keeps_data(client):
    signed(client)
    client.post("/api/meal", data={"food": "apple", "grams": 100})
    assert client.post("/api/account/username", json={"new": "alicia", "password": "secret1"}).status_code == 200
    assert len(client.get("/api/me").json()["today"]["meals"]) == 1

def test_delete_account(client):
    signed(client)
    assert client.post("/api/account/delete", json={"password": "bad"}).status_code == 401
    assert client.post("/api/account/delete", json={"password": "secret1"}).status_code == 200
    assert client.get("/api/me").status_code == 401


# ---------- API: profile and meals ----------
@pytest.mark.parametrize("field,val", [("age", 5), ("age", 150), ("height_cm", 50), ("weight_kg", 10), ("sex", "X")])
def test_profile_validation(client, field, val):
    signed(client)
    assert client.post("/api/profile", json={**PROFILE, field: val}).status_code == 400

def test_me_returns_targets(client):
    signed(client)
    s = client.get("/api/me").json()["stats"]
    assert s["target"] == round(1673.75 * 1.55) and s["category"] == "Normal weight"

def test_add_and_delete_meal(client):
    signed(client)
    r = client.post("/api/meal", data={"food": "pizza", "grams": 200, "meal_type": "Dinner"})
    assert r.status_code == 200 and r.json()["meal"]["kcal"] > 0
    meals = client.get("/api/me").json()["today"]["meals"]
    assert len(meals) == 1 and meals[0]["meal_type"] == "Dinner"
    assert client.delete(f"/api/meal/{meals[0]['id']}").status_code == 200
    assert client.get("/api/me").json()["today"]["meals"] == []

@pytest.mark.parametrize("grams", [0, -5, 5001])
def test_meal_portion_limits(client, grams):
    signed(client)
    assert client.post("/api/meal", data={"food": "pizza", "grams": grams}).status_code == 400

def test_unknown_food_rejected(client):
    signed(client)
    assert client.post("/api/meal", data={"food": "dragon_stew", "grams": 100}).status_code == 400

def test_preview(client):
    signed(client)
    r = client.post("/api/preview", json={"food": "pizza", "grams": 150})
    assert r.status_code == 200 and r.json()["tips"]
    assert client.post("/api/preview", json={"food": "pizza", "grams": 0}).status_code == 400

def test_predict_returns_top3(client):
    signed(client)
    r = client.post("/api/predict", files={"image": ("a.jpg", img_bytes(), "image/jpeg")})
    p = r.json()["preds"]
    assert r.status_code == 200 and len(p) == 3 and p[0]["conf"] >= p[1]["conf"] >= p[2]["conf"]

def test_predict_rejects_huge_upload(client):
    signed(client)
    big = b"0" * (8 * 1024 * 1024 + 1)
    assert client.post("/api/predict", files={"image": ("a.jpg", big, "image/jpeg")}).status_code == 413

def test_meal_photo_stored_as_thumbnail(client):
    signed(client)
    client.post("/api/meal", data={"food": "apple", "grams": 100}, files={"photo": ("a.jpg", img_bytes(), "image/jpeg")})
    mid = client.get("/api/me").json()["today"]["meals"][0]["id"]
    r = client.get(f"/api/meal/{mid}/photo")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size[0] <= 240

def test_ai_source_recorded(client):
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 100, "source": "corrected", "predicted": "sushi", "conf": 0.4})
    import sqlite3
    row = sqlite3.connect(logic.DB_PATH).execute("SELECT source, predicted, conf FROM meals").fetchone()
    assert row == ("corrected", "sushi", 0.4)


# ---------- API: water, weight, target, progress ----------
def test_water_up_down_and_limits(client):
    signed(client)
    assert client.post("/api/water", json={"delta": 1}).json()["glasses"] == 1
    assert client.post("/api/water", json={"delta": -1}).json()["glasses"] == 0
    assert client.post("/api/water", json={"delta": -1}).json()["glasses"] == 0
    assert client.post("/api/water", json={"delta": 5}).status_code == 400

def test_weight_log_and_delete(client):
    signed(client)
    assert client.post("/api/weight", json={"kg": 69.5}).status_code == 200
    assert client.post("/api/weight", json={"kg": 5}).status_code == 400
    assert client.get("/api/weights").status_code == 200

def test_custom_target(client):
    signed(client)
    assert client.post("/api/target", json={"kcal": 1800}).status_code == 200
    assert client.get("/api/me").json()["stats"]["target"] == 1800
    assert client.post("/api/target", json={"kcal": 500}).status_code == 400

def test_progress_ranges_and_summary(client):
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 200})
    client.post("/api/meal", data={"food": "pizza", "grams": 100})
    for d in (7, 30, 90):
        r = client.get(f"/api/progress?days={d}")
        assert r.status_code == 200 and len(r.json()["series"]) == d
    r = client.get("/api/progress?days=7").json()
    assert r["summary"]["streak"] == 1 and r["favourites"][0]["food"] == "pizza" and r["favourites"][0]["count"] == 2
    assert client.get("/api/progress?days=5").status_code == 400

def test_export_csv(client):
    signed(client)
    client.post("/api/meal", data={"food": "apple", "grams": 100})
    r = client.get("/api/export?what=meals")
    assert r.status_code == 200 and "apple" in r.text.lower()

def test_foods_have_health_fields(client):
    signed(client)
    foods = client.get("/api/foods").json()
    foods = foods if isinstance(foods, list) else foods.get("foods", foods)
    assert len(foods) == 98 and all("health" in f for f in foods)

def test_static_page_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "html" in r.headers["content-type"]


# ---------- edit meal and eating time ----------
def _first_meal(client):
    return client.get("/api/me").json()["today"]["meals"][0]

def test_add_meal_at_chosen_time_today(client):
    signed(client)
    r = client.post("/api/meal", data={"food": "pizza", "grams": 200, "day": __import__("datetime").date.today().isoformat(), "time": "00:01"})
    assert r.status_code == 200
    assert _first_meal(client)["ts"] == "00:01"

def test_add_meal_on_earlier_day_shows_in_that_day(client):
    from datetime import date, timedelta
    signed(client)
    y = (date.today() - timedelta(days=2)).isoformat()
    assert client.post("/api/meal", data={"food": "pizza", "grams": 100, "day": y, "time": "08:30", "meal_type": "Breakfast"}).status_code == 200
    assert client.get("/api/me").json()["today"]["meals"] == []
    d = client.get(f"/api/day/{y}").json()
    assert len(d["meals"]) == 1 and d["meals"][0]["ts"] == "08:30"

def test_future_and_too_old_times_refused(client):
    from datetime import date, timedelta
    signed(client)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    old = (date.today() - timedelta(days=400)).isoformat()
    assert client.post("/api/meal", data={"food": "pizza", "grams": 100, "day": tomorrow, "time": "10:00"}).status_code == 400
    assert client.post("/api/meal", data={"food": "pizza", "grams": 100, "day": old, "time": "10:00"}).status_code == 400
    assert client.post("/api/meal", data={"food": "pizza", "grams": 100, "day": "nope", "time": "10:00"}).status_code == 400
    assert client.post("/api/meal", data={"food": "pizza", "grams": 100, "time": "25:99"}).status_code == 400

def test_edit_meal_type_only(client):
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 200, "meal_type": "Breakfast"})
    m = _first_meal(client)
    assert client.patch(f"/api/meal/{m['id']}", json={"meal_type": "Dinner"}).status_code == 200
    after = _first_meal(client)
    assert after["meal_type"] == "Dinner" and after["kcal"] == m["kcal"] and after["grams"] == 200

def test_edit_portion_recalculates_nutrition(client):
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 100})
    m = _first_meal(client)
    r = client.patch(f"/api/meal/{m['id']}", json={"grams": 300})
    assert r.status_code == 200
    after = _first_meal(client)
    assert after["grams"] == 300 and after["kcal"] == pytest.approx(m["kcal"] * 3, abs=3)

def test_edit_food_recalculates(client):
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 100})
    m = _first_meal(client)
    assert client.patch(f"/api/meal/{m['id']}", json={"food": "apple"}).status_code == 200
    after = _first_meal(client)
    assert after["food"] == "apple" and after["kcal"] < m["kcal"]

def test_edit_time_and_day(client):
    from datetime import date, timedelta
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 100})
    m = _first_meal(client)
    y = (date.today() - timedelta(days=1)).isoformat()
    assert client.patch(f"/api/meal/{m['id']}", json={"day": y, "time": "07:15"}).status_code == 200
    assert client.get("/api/me").json()["today"]["meals"] == []
    assert client.get(f"/api/day/{y}").json()["meals"][0]["ts"] == "07:15"

def test_edit_validation(client):
    from datetime import date, timedelta
    signed(client)
    client.post("/api/meal", data={"food": "pizza", "grams": 100})
    i = _first_meal(client)["id"]
    assert client.patch(f"/api/meal/{i}", json={"grams": 0}).status_code == 400
    assert client.patch(f"/api/meal/{i}", json={"grams": 6000}).status_code == 400
    assert client.patch(f"/api/meal/{i}", json={"meal_type": "Brunch"}).status_code == 400
    assert client.patch(f"/api/meal/{i}", json={"food": "dragon_stew"}).status_code == 400
    assert client.patch(f"/api/meal/{i}", json={"day": (date.today() + timedelta(days=1)).isoformat(), "time": "09:00"}).status_code == 400
    assert client.patch("/api/meal/99999", json={"grams": 50}).status_code == 404

def test_cannot_edit_someone_elses_meal(client):
    signed(client, "alice")
    client.post("/api/meal", data={"food": "pizza", "grams": 100, "meal_type": "Lunch"})
    mid = _first_meal(client)["id"]
    client.post("/api/logout")
    signed(client, "bobby")
    assert client.patch(f"/api/meal/{mid}", json={"meal_type": "Dinner"}).status_code == 404
    client.post("/api/logout"); client.post("/api/login", json={"username": "alice", "password": "secret1"})
    assert _first_meal(client)["meal_type"] == "Lunch"

def test_edit_needs_login(client):
    assert client.patch("/api/meal/1", json={"grams": 50}).status_code == 401

def test_meals_listed_by_eaten_time(client):
    from datetime import date
    signed(client)
    t = date.today().isoformat()
    client.post("/api/meal", data={"food": "pizza", "grams": 100, "day": t, "time": "00:03"})
    client.post("/api/meal", data={"food": "apple", "grams": 100, "day": t, "time": "00:01"})
    assert [m["food"] for m in client.get("/api/me").json()["today"]["meals"]] == ["apple", "pizza"]
