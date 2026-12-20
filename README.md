# FYP NutriTracker

A Personalized Calorie and Nutrition Recommendation System Using Artificial Intelligence.
UCSI University, Bachelor of Computer Science (Honours), Final Year Project 2026.

Take a photo of your food and the app recognises it, shows the calories and macronutrients, and compares the meal with your personal daily calorie target.

## Features

- **Food recognition from a photo** (camera or gallery) using a MobileNetV2 model trained by transfer learning. It recognises 30 foods: 20 dishes from Food-101 and 10 everyday foods from Open Images V7.
- **Confidence check:** below 50% confidence the app shows the top 3 guesses, and the user can always correct the food or search for it by name.
- **Personal calorie target** from the Mifflin-St Jeor equation, an activity factor and the user's goal, with a safety minimum (1,500 kcal male, 1,200 kcal female). The target can be edited by hand.
- **Nutrition facts, health score and advice** after each meal.
- **Meal log** with meal types, portion in grams or Small/Medium/Large, an eating date and time, and the option to edit or delete a meal.
- **Water and weight tracking** with a custom water goal.
- **Progress page** with 7, 30 and 90 day charts, streak, macros, favourite foods and past days.
- **Accounts and settings:** sign up and login (bcrypt passwords, cookie sessions, login rate limit), change username and password, CSV export, delete account, light and dark theme.
- **98 foods** in the nutrition table (USDA FoodData Central SR Legacy, plus 14 approximate Malaysian dishes).

## Tech stack

Python, FastAPI, Uvicorn, TensorFlow/Keras, SQLite, bcrypt, Pillow, pandas. The front end is plain HTML, CSS and JavaScript with no framework.

## Project structure

```
server.py          FastAPI server and API endpoints
logic.py           BMR/BMI/targets, advice rules, database
health.py          health score
nutrition.csv      nutrition values per 100 g
evaluate.py        model evaluation script
class_names.json   class names in the model's output order
nutritrak_mobilenetv2.keras   trained model
static/            web app (index.html, app.js, style.css)
tests/test_app.py  automated tests
```

The model file and `class_names.json` must always be used together.

## Run it

```
pip install -r requirements.txt
python -m uvicorn server:app --host 0.0.0.0 --port 8000
```

Then open `http://localhost:8000` in a browser. The database `app.db` is created automatically on first start.

To open it on a phone, use a tunnel such as `cloudflared tunnel --url http://localhost:8000` and open the `https://` link it prints. The live camera needs a secure (HTTPS) page.

## Run the tests

```
pip install pytest httpx
python -m pytest tests -v
```

The tests use a fake prediction function (`FAKE_MODEL=1` is set by the test file), so they check the app around the model. The model's accuracy was measured separately on a held-out test set: 84.35% on 5,469 images.

## Model

- Base: MobileNetV2 (ImageNet), 224 x 224 input
- Stage 1: frozen base, new head, Adam 1e-3; Stage 2: top 30 layers unfrozen, Adam 1e-5
- Trained on Google Colab (T4 GPU)

## Limitations

- Closed set of 30 foods. A food outside the list is matched to the nearest class.
- One food per photo, and the user enters the portion.
- Calorie values are averages per 100 g, and the Malaysian dishes are estimates.
- The health score uses calories, protein and fat only. It is not medical advice.

## Credits

Food-101 (Bossard et al., ECCV 2014), Open Images V7, USDA FoodData Central, MobileNetV2 (Sandler et al., CVPR 2018).

Author: Helmi Bassam Nassasra (1002372867)
