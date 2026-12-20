"""Simple, transparent health score (0-100) for each food, worked out from nutrition.csv.

This is NOT a clinical score (it is not Nutri-Score). The table only has calories, protein,
carbs and fat per 100 g, so it cannot see sugar, salt or fibre. A few short lists below add a
small, fixed adjustment for those. Everything is per 100 g of the food.
"""

SWEET = {"soft_drink", "orange_juice", "milk_tea", "teh_tarik", "latte", "cendol", "ice_cream", "chocolate_bar",
         "cookies", "cheesecake", "donuts", "chocolate_cake", "apple_pie", "pancakes", "waffles"}   # lots of added sugar: -15
SALTY = {"potato_chips", "hot_dog", "nachos", "onion_rings", "french_fries", "ramen", "fried_calamari",
         "chicken_wings", "fried_chicken", "curry_puff"}                                              # salty or deep fried: -6
SWEET_DRINK = {"soft_drink": 40, "milk_tea": 40, "teh_tarik": 40, "orange_juice": 30, "latte": 20}  # sugary drinks: -20 to -40
SOUP = {"ramen", "laksa", "bak_kut_teh", "chicken_soup"}                                            # salty broth: -12
GOOD_FAT = {"almonds": 15, "avocado": 12, "guacamole": 8, "salmon": 8, "peanut_butter": 10}         # healthy fats: +8 to +15
FIBRE = {"oatmeal", "beans_cooked", "lentils", "brown_rice", "almonds", "sweet_potato", "avocado", "guacamole"}  # fibre-rich: +8


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def health_score(food, kcal, protein, fat):
    score = 70.0
    score -= clamp((kcal - 60) / 340) * 45        # energy density: heavy foods lose up to 45
    score -= clamp((fat - 5) / 20) * 20            # fat above 5 g per 100 g loses up to 20
    score += clamp(protein / 15) * 20              # protein up to 15 g per 100 g gains up to 20
    score += clamp((120 - kcal) / 60) * 20         # light foods (fruit, vegetables) gain up to 20
    if food in SWEET:
        score -= 15
    if food in SALTY:
        score -= 6
    score -= SWEET_DRINK.get(food, 0)
    if food in SOUP:
        score -= 12
    score += GOOD_FAT.get(food, 0)
    if food in FIBRE:
        score += 8
    return int(round(max(0, min(100, score))))


def health_label(score):
    if score >= 75:
        return "Great choice"
    if score >= 55:
        return "Good"
    if score >= 35:
        return "Fine in moderation"
    return "Occasional treat"
