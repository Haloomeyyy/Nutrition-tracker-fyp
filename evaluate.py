"""Evaluation report for FYP NutriTracker, built from real app usage.

Usage (from the project folder):
    python evaluate.py                 # reads app.db, writes the folder  evaluation_output/
    python evaluate.py path/to/app.db  # use a different database file

Writes tables (CSV + a ready-to-read summary.md) and charts (PNG) you can drop into the report.
Usernames are replaced by User1, User2... so the output contains no personal data.
"""
import os
import sqlite3
import sys

import pandas as pd

DB = sys.argv[1] if len(sys.argv) > 1 else "app.db"
OUT = "evaluation_output"

if not os.path.exists(DB):
    sys.exit(f"Database not found: {DB}")
os.makedirs(OUT, exist_ok=True)

con = sqlite3.connect(DB)
cols = [r[1] for r in con.execute("PRAGMA table_info(meals)")]
want = [c for c in ["id", "username", "day", "ts", "food", "grams", "kcal", "protein", "carbs", "fat",
                    "source", "predicted", "conf"] if c in cols]
df = pd.read_sql_query(f"SELECT {', '.join(want)} FROM meals", con)
users = pd.read_sql_query("SELECT username, sex, age, goal FROM users", con)
con.close()

for c in ("source", "predicted", "conf"):
    if c not in df.columns:
        df[c] = None
df["source"] = df["source"].fillna("ai")
if df.empty:
    sys.exit("No meals logged yet. Have testers use the app first, then run this again.")

anon = {u: f"User{i + 1}" for i, u in enumerate(sorted(df["username"].unique()))}
df["user"] = df["username"].map(anon)

lines = []
def out(s=""):
    lines.append(s)
    print(s)

# ---------- 1. overview ----------
photo = df[df["source"].isin(["ai", "corrected"])]
n_photo, n_ok = len(photo), int((photo["source"] == "ai").sum())
out("# Evaluation summary (real app usage)\n")
out("## 1. Usage overview")
out(f"- Registered users: {len(users)}  |  users who logged meals: {df['user'].nunique()}")
out(f"- Total meals logged: {len(df)}  |  days with activity: {df['day'].nunique()}")
out(f"- Average meals per active user: {len(df) / df['user'].nunique():.1f}")
src = df["source"].value_counts()
out("\n| Entry method | Meals | Share |\n|---|---|---|")
labels = {"ai": "Photo, AI prediction accepted", "corrected": "Photo, user corrected the AI", "manual": "Manual search (no photo)"}
for k in ("ai", "corrected", "manual"):
    out(f"| {labels[k]} | {int(src.get(k, 0))} | {src.get(k, 0) / len(df) * 100:.1f}% |")

# ---------- 2. real-world accuracy ----------
out("\n## 2. Real-world recognition accuracy")
if n_photo:
    out(f"- Photo-based meals: {n_photo}")
    out(f"- AI prediction accepted without changes: {n_ok} ({n_ok / n_photo * 100:.1f}%)")
    out(f"- User had to correct the AI: {n_photo - n_ok} ({(n_photo - n_ok) / n_photo * 100:.1f}%)")
    out("- Note: this is the share of photos where the user kept the AI's answer, a practical measure of "
        "usefulness. The lab accuracy comes from the held-out test set in the training notebook.")
else:
    out("- No photo-based meals yet.")

# ---------- 3. confidence ----------
tracked = photo.dropna(subset=["conf"]).copy()
if len(tracked):
    bins = [0, 0.5, 0.7, 0.9, 1.0001]
    names = ["< 50%", "50-70%", "70-90%", "90-100%"]
    tracked["band"] = pd.cut(tracked["conf"], bins=bins, labels=names, right=False)
    conf_tbl = tracked.groupby("band", observed=False).agg(
        photos=("id", "count"), accepted=("source", lambda s: int((s == "ai").sum())))
    conf_tbl["accept_rate_%"] = (conf_tbl["accepted"] / conf_tbl["photos"] * 100).round(1)
    conf_tbl.to_csv(f"{OUT}/accuracy_by_confidence.csv")
    out("\n## 3. Does confidence mean anything?")
    out("\n| Model confidence | Photos | Accepted | Accepted % |\n|---|---|---|---|")
    for b, r in conf_tbl.iterrows():
        pct = f"{r['accept_rate_%']}%" if r["photos"] else "n/a"
        out(f"| {b} | {int(r['photos'])} | {int(r['accepted'])} | {pct} |")
    out("\nIf the accepted share rises with confidence, the 50% threshold for asking the user is justified.")
else:
    out("\n## 3. Confidence analysis\n- Not available yet: only meals logged after the logging update store the prediction.")

# ---------- 4. per-food and confusions ----------
final = photo.groupby("food").agg(photos=("id", "count"), corrected=("source", lambda s: int((s == "corrected").sum())))
final["corrected_%"] = (final["corrected"] / final["photos"] * 100).round(1)
final.sort_values("photos", ascending=False).to_csv(f"{OUT}/per_food.csv")

pairs = photo[(photo["source"] == "corrected") & photo["predicted"].notna()]
out("\n## 4. Most common mistakes (AI said X, user chose Y)")
if len(pairs):
    conf_pairs = pairs.groupby(["predicted", "food"]).size().reset_index(name="count").sort_values("count", ascending=False)
    conf_pairs.columns = ["ai_predicted", "user_chose", "count"]
    conf_pairs.to_csv(f"{OUT}/corrections.csv", index=False)
    out("\n| AI predicted | User chose | Times |\n|---|---|---|")
    for _, r in conf_pairs.head(10).iterrows():
        out(f"| {r['ai_predicted']} | {r['user_chose']} | {r['count']} |")
else:
    out("- No logged corrections with a recorded prediction yet.")

# ---------- 5. nutrition outcomes ----------
daily = df.groupby(["user", "day"]).agg(kcal=("kcal", "sum"), meals=("id", "count")).reset_index()
out("\n## 5. Daily intake")
out(f"- Average logged calories per user-day: {daily['kcal'].mean():.0f} kcal "
    f"(median {daily['kcal'].median():.0f}), average {daily['meals'].mean():.1f} meals/day")
top_foods = df["food"].value_counts().head(5)
out("- Most logged foods: " + ", ".join(f"{f} ({n})" for f, n in top_foods.items()))

# ---------- exports ----------
df.drop(columns=["username"]).to_csv(f"{OUT}/meals_anonymised.csv", index=False)
daily.to_csv(f"{OUT}/daily_totals.csv", index=False)
with open(f"{OUT}/summary.md", "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

# ---------- charts ----------
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    green, amber, red = "#2E9E5B", "#F2B84B", "#E0663A"

    fig, ax = plt.subplots(figsize=(6, 3.6))
    vals = [int(src.get(k, 0)) for k in ("ai", "corrected", "manual")]
    ax.bar(["AI accepted", "User corrected", "Manual search"], vals, color=[green, red, amber])
    for i, v in enumerate(vals):
        ax.text(i, v, str(v), ha="center", va="bottom")
    ax.set_ylabel("Meals"); ax.set_title("How meals were logged")
    fig.tight_layout(); fig.savefig(f"{OUT}/chart_entry_methods.png", dpi=200); plt.close(fig)

    if len(tracked):
        fig, ax = plt.subplots(figsize=(6, 3.6))
        ax.bar(conf_tbl.index.astype(str), conf_tbl["accept_rate_%"].fillna(0), color=green)
        ax.set_ylim(0, 105); ax.set_ylabel("AI answer kept (%)"); ax.set_xlabel("Model confidence")
        ax.set_title("User acceptance by model confidence")
        fig.tight_layout(); fig.savefig(f"{OUT}/chart_accept_by_confidence.png", dpi=200); plt.close(fig)

    if len(pairs):
        top = conf_pairs.head(8).iloc[::-1]
        fig, ax = plt.subplots(figsize=(6.5, 3.8))
        ax.barh([f"{a} → {b}" for a, b in zip(top["ai_predicted"], top["user_chose"])], top["count"], color=red)
        ax.set_xlabel("Times corrected"); ax.set_title("Most common recognition mistakes")
        fig.tight_layout(); fig.savefig(f"{OUT}/chart_top_mistakes.png", dpi=200); plt.close(fig)
    print(f"\nCharts saved in {OUT}/")
except ImportError:
    print("\n(matplotlib not installed, charts skipped. Run: pip install matplotlib)")

print(f"Done. Files are in the '{OUT}' folder.")
