from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Meal:
    id: str
    label: str
    title: str
    ingredients: dict[str, float]


RICE = {"arroz": 65}
PASTA = {"fideos": 75, "queso": 30}
SALAD = {"tomate": 0.5, "lechuga": 0.2}
LUNCH = (
    ("Milanesa con arroz y ensalada", {"milanesa": 150, **RICE, **SALAD}),
    ("Hamburguesa con papas y ensalada", {"hamburguesa": 1, "papa": 200, **SALAD}),
    ("Milanesa con fideos y ensalada", {"milanesa": 150, **PASTA, **SALAD}),
    ("Hamburguesa con arroz y ensalada", {"hamburguesa": 1, **RICE, **SALAD}),
    ("Milanesa con papas y ensalada", {"milanesa": 150, "papa": 200, **SALAD}),
    ("Milanesa con arroz", {"milanesa": 150, **RICE}),
    ("Ravioles con tuco", {"ravioles": 250, "salsa": 0.5}),
)
DINNER = (
    ("Fideos con queso y huevo", {**PASTA, "huevo": 1}),
    ("Ravioles con tuco y huevo duro", {"ravioles": 250, "salsa": 0.5, "huevo": 1}),
    ("Arroz con huevo y tomate", {**RICE, "huevo": 1, "tomate": 0.5}),
    ("Fideos con queso y huevo", {**PASTA, "huevo": 1}),
    ("Hamburguesa y ensalada con huevo", {"hamburguesa": 1, "huevo": 1, **SALAD}),
    ("Milanesa con papas y huevo", {"milanesa": 150, "papa": 200, "huevo": 1}),
    ("Arroz con huevo y queso", {**RICE, "huevo": 1, "queso": 30}),
)
GYM_DAYS = {1, 3, 5}


def menu(day: date, gym: bool) -> list[Meal]:
    weekday = day.weekday()
    fruit = "manzana" if weekday in {2, 6} else "banana"
    lunch_title, lunch = LUNCH[weekday]
    dinner_title, dinner = DINNER[weekday]
    reinforcement = {"huevo": 1} if gym and weekday in GYM_DAYS else {}
    return [
        Meal("desayuno", "Desayuno", f"Yogur con chía y {fruit}", {"yogur": 250, "chia": 10, fruit: 1}),
        Meal("almuerzo", "Tupper laboral" if weekday < 5 else "Almuerzo", lunch_title, lunch),
        Meal("merienda", "Merienda", "Mate o café con huevo duro" if reinforcement else "Mate amargo o café", reinforcement),
        Meal("cena", "Cena", dinner_title, dinner),
    ]


def cycle(day: date) -> date:
    return day - timedelta(days=(day.weekday() - 5) % 7)


def range_days(start: date, end: date):
    for offset in range((end - start).days):
        yield start + timedelta(days=offset)


def needs(start: date, end: date, gym: bool) -> Counter:
    result = Counter()
    for day in range_days(start, end):
        for meal in menu(day, gym):
            result.update(meal.ingredients)
    return result


def quick_target(meals: list[Meal], action: str):
    if action == "huevo":
        return "cena", "huevo", 1
    if action == "milanesa":
        for meal in meals:
            if "milanesa" in meal.ingredients:
                return meal.id, "milanesa", meal.ingredients["milanesa"]
        return None, "milanesa", 150
    raise ValueError(action)


def missing_ingredients(meal: Meal, meals: list[Meal], done: set[str]) -> dict[str, float]:
    ingredients = meal.ingredients.copy()
    for action in done & {"huevo", "milanesa"}:
        meal_id, product_id, quantity = quick_target(meals, action)
        if meal.id == meal_id:
            ingredients[product_id] -= quantity
    return {key: count for key, count in ingredients.items() if count > 0}
