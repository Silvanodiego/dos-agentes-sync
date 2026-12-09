from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from datetime import date, timedelta
from datetime import date as calendar_date
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import unicodedata
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Consumption, Price, Product, Purchase, RequestReceipt, Setting, ShoppingCheck, engine, local_today, write_session
from app.menu import cycle, menu, missing_ingredients, needs, quick_target, range_days
from app.seed import seed

STATIC = Path(__file__).parent / "static"
DAY_LIMIT = 8000
WEEK_LIMIT = 56000
MONTH_LIMIT = 240000
Category = Literal["food", "other"]
Location = Literal["Heladera", "Freezer", "Alacena"]
Unit = Literal["g", "kg", "ml", "l", "unidades", "plantas", "cajas", "botellas"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Adjustment(Input):
    delta: float | None = Field(default=None, ge=-1_000_000, le=1_000_000)
    location: Location | None = None
    priority: bool | None = None


class PurchaseItem(Input):
    product_id: str | None = None
    name: Name | None = None
    unit: Unit | None = None
    location: Location | None = None
    quantity: float = Field(gt=0, le=1_000_000)
    total: Decimal = Field(ge=0, le=100_000_000, decimal_places=2)
    category: Category
    multiweek: bool = False
    days: int | None = Field(default=None, ge=2, le=365)


class Ticket(Input):
    items: list[PurchaseItem] = Field(min_length=1, max_length=80)
    date: calendar_date | None = None
    request_id: str | None = Field(default=None, min_length=1, max_length=100)


class Consume(Input):
    action: Literal["desayuno", "almuerzo", "merienda", "cena", "huevo", "milanesa"]
    request_id: str | None = Field(default=None, min_length=1, max_length=100)


class Gym(Input):
    enabled: bool


class Check(Input):
    checked: bool


@asynccontextmanager
async def lifespan(_app):
    seed()
    yield


app = FastAPI(title="Piloto Comidas", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def no_api_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/manifest.json", include_in_schema=False)
def manifest():
    return FileResponse(STATIC / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def worker():
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
def health():
    with Session(engine) as session:
        session.get(Setting, "seeded")
    return {"status": "ok"}


def gym_enabled(session: Session) -> bool:
    return session.get(Setting, "gym").value == "on"


def product_data(product: Product) -> dict:
    return {key: getattr(product, key) for key in
            ("id", "name", "unit", "location", "category", "quantity", "priority", "priority_quantity", "unit_price")}


def require_product(session: Session, product_id: str) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "No encontramos ese insumo.")
    return product


def apply_quantity(product: Product, delta: float):
    next_quantity = round(product.quantity + delta, 6)
    if next_quantity < 0:
        raise HTTPException(409, f"Stock insuficiente de {product.name}. Disponible: {product.quantity:g} {product.unit}.")
    if delta < 0:
        product.priority_quantity = max(0, round(product.priority_quantity + delta, 6))
    product.quantity = next_quantity
    product.priority = product.priority_quantity > 0


def budget_for(session: Session, today: date) -> dict:
    start = cycle(today)
    month = today.replace(day=1)
    purchases = session.scalars(select(Purchase).where(
        Purchase.date.between(min(start - timedelta(days=364), month), today)
    )).all()
    cash_today = cash_week = cash_month = pets_week = pets_today = 0
    allocation_today = allocation_week = 0.0
    for purchase in purchases:
        if purchase.category == "other":
            if purchase.date >= start:
                pets_week += purchase.cents
            if purchase.date == today:
                pets_today += purchase.cents
            continue
        if purchase.date >= month:
            cash_month += purchase.cents
        if purchase.date >= start:
            cash_week += purchase.cents
        if purchase.date == today:
            cash_today += purchase.cents
        end = purchase.date + timedelta(days=purchase.days)
        overlap = (min(end, start + timedelta(days=7)) - max(start, purchase.date)).days
        allocation_week += purchase.cents * max(0, overlap) / purchase.days
        if today < end:
            allocation_today += purchase.cents / purchase.days
    return {
        "cycle_start": start, "cash_today": cash_today / 100, "cash_week": cash_week / 100,
        "cash_month": cash_month / 100, "pets_week": pets_week / 100, "pets_today": pets_today / 100,
        "amortized_daily": round(allocation_today / 100, 2),
        "amortized_week": round(allocation_week / 100, 2),
        "amortized_average": round(allocation_week / 700, 2),
        "remaining": WEEK_LIMIT - cash_week / 100, "daily_limit": DAY_LIMIT,
        "weekly_limit": WEEK_LIMIT, "monthly_limit": MONTH_LIMIT,
    }


def actions_for(session: Session, start: date, end: date):
    result = defaultdict(set)
    records = session.scalars(select(Consumption).where(Consumption.date >= start, Consumption.date < end))
    for record in records:
        result[record.date].add(record.action)
    return result


@app.get("/api/dashboard")
def dashboard():
    today = local_today()
    with Session(engine) as session:
        gym = gym_enabled(session)
        meals = menu(today, gym)
        products = {product.id: product for product in session.scalars(select(Product))}
        done = actions_for(session, today, today + timedelta(days=1))[today]
        return {
            "date": today, "gym": gym, "budget": budget_for(session, today),
            "weekly_eggs": needs(cycle(today), cycle(today) + timedelta(days=7), gym)["huevo"],
            "meals": [{"id": meal.id, "label": meal.label, "title": meal.title, "consumed": meal.id in done,
                       "ingredients": [{"name": products[key].name, "quantity": quantity, "unit": products[key].unit}
                                       for key, quantity in meal.ingredients.items()]}
                      for meal in meals],
            "quick": [{"id": action, "label": label, "consumed": action in done or quick_target(meals, action)[0] in done}
                      for action, label in [("huevo", "1 huevo"), ("milanesa", "1 milanesa")]],
        }


@app.put("/api/gym")
def set_gym(body: Gym):
    with write_session() as session:
        session.get(Setting, "gym").value = "on" if body.enabled else "off"
    return {"enabled": body.enabled}


@app.get("/api/inventory")
def inventory():
    with Session(engine) as session:
        rows = session.scalars(select(Product).order_by(Product.priority.desc(), Product.name)).all()
        return [product_data(product) for product in rows]


@app.get("/api/inventory/{product_id}/prices")
def prices(product_id: str):
    with Session(engine) as session:
        require_product(session, product_id)
        rows = session.scalars(select(Price).where(Price.product_id == product_id)
                               .order_by(Price.date.desc(), Price.id.desc()))
        return [{"date": row.date, "unit_price": row.unit_price} for row in rows]


@app.patch("/api/inventory/{product_id}")
def adjust(product_id: str, body: Adjustment):
    with write_session() as session:
        product = require_product(session, product_id)
        if body.delta is not None:
            apply_quantity(product, body.delta)
        if body.location is not None:
            product.location = body.location
        if body.priority is not None:
            product.priority_quantity = product.quantity if body.priority else 0
            product.priority = product.priority_quantity > 0
        return product_data(product)


def normalized(name: str) -> str:
    return " ".join("".join(char for char in unicodedata.normalize("NFKD", name.casefold())
                            if not unicodedata.combining(char)).split())


def ticket_product(session: Session, item: PurchaseItem) -> Product:
    if item.product_id:
        product = require_product(session, item.product_id)
    else:
        if not (item.name and item.unit and item.location):
            raise HTTPException(422, "Para un insumo nuevo, completá nombre, unidad y ubicación.")
        product = next((row for row in session.scalars(select(Product).where(Product.category == item.category))
                        if normalized(row.name) == normalized(item.name)), None)
        if product is None:
            product = Product(id=uuid4().hex, name=item.name, unit=item.unit, location=item.location,
                              category=item.category, quantity=0, priority_quantity=0, priority=False)
            session.add(product)
            session.flush()
    if product.category != item.category:
        raise HTTPException(422, f"{product.name} está en una categoría distinta.")
    compatible = {"kg": "g", "l": "ml"}
    if item.unit and item.unit != product.unit:
        if compatible.get(item.unit, item.unit) != compatible.get(product.unit, product.unit):
            raise HTTPException(422, f"La unidad no coincide con el inventario de {product.name}.")
    return product


@app.post("/api/purchases", status_code=201)
def record_ticket(body: Ticket):
    today = local_today()
    day = body.date or today
    if day > today:
        raise HTTPException(422, "La fecha de compra no puede ser futura.")
    payload = json.dumps(body.model_dump(mode="json"), sort_keys=True)
    with write_session() as session:
        receipt = session.get(RequestReceipt, body.request_id) if body.request_id else None
        if receipt:
            if receipt.payload != payload:
                raise HTTPException(409, "El identificador ya corresponde a otro ticket.")
            return {"saved": len(body.items), "duplicate": True}
        weekly = needs(cycle(day), cycle(day) + timedelta(days=7), gym_enabled(session))
        for item in body.items:
            product = ticket_product(session, item)
            multiplier = {"kg": 1000, "l": 1000}
            quantity = round(item.quantity * multiplier.get(item.unit or product.unit, 1)
                             / multiplier.get(product.unit, 1), 6)
            if quantity <= 0:
                raise HTTPException(422, "La cantidad es demasiado pequeña.")
            days = 1
            if item.multiweek and item.category == "food":
                rate = weekly[product.id] / 7
                days = item.days or (min(365, max(7, math.ceil(quantity / rate))) if rate else 14)
            cents = int((item.total * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            unit_price = round(cents / 100 / quantity, 8)
            latest = session.scalar(select(Price).where(Price.product_id == product.id)
                                    .order_by(Price.date.desc(), Price.id.desc()).limit(1))
            if latest is None or day >= latest.date:
                product.unit_price = unit_price
            apply_quantity(product, quantity)
            session.add(Price(product_id=product.id, date=day, unit_price=unit_price))
            session.add(Purchase(product_id=product.id, date=day, category=item.category, cents=cents,
                                 days=days, quantity=quantity))
            session.flush()
        if body.request_id:
            session.add(RequestReceipt(key=body.request_id, payload=payload))
        return {"saved": len(body.items), "duplicate": False}


@app.post("/api/consume")
def consume(body: Consume):
    today = local_today()
    with write_session() as session:
        if body.request_id:
            key = "consume:" + body.request_id
            receipt = session.get(RequestReceipt, key)
            if receipt:
                if receipt.payload != body.action:
                    raise HTTPException(409, "El identificador ya corresponde a otro consumo.")
                return {"consumed": True, "duplicate": True}
        done = actions_for(session, today, today + timedelta(days=1))[today]
        if body.action in done:
            return {"consumed": True, "duplicate": True}
        meals = menu(today, gym_enabled(session))
        if body.action in {"huevo", "milanesa"}:
            target, product_id, quantity = quick_target(meals, body.action)
            if target in done:
                return {"consumed": True, "duplicate": True}
            ingredients = {product_id: quantity}
        else:
            meal = next(meal for meal in meals if meal.id == body.action)
            ingredients = missing_ingredients(meal, meals, done)
        for product_id, quantity in ingredients.items():
            apply_quantity(require_product(session, product_id), -quantity)
        session.add(Consumption(date=today, action=body.action))
        if body.request_id:
            session.add(RequestReceipt(key=key, payload=body.action))
        return {"consumed": True, "duplicate": False}


def saturday(today: date):
    current = cycle(today)
    return current if current == today else current + timedelta(days=7)


@app.get("/api/shopping")
def shopping():
    today = local_today()
    start = saturday(today)
    end = start + timedelta(days=7)
    with Session(engine) as session:
        gym = gym_enabled(session)
        done = actions_for(session, today, end)
        required = Counter()
        before = Counter()
        for day in range_days(today, end):
            meals = menu(day, gym)
            for meal in meals:
                if meal.id not in done[day]:
                    target = before if day < start else required
                    target.update(missing_ingredients(meal, meals, done[day]))
        checked = set(session.scalars(select(ShoppingCheck.product_id).where(ShoppingCheck.start == start)))
        items = []
        for product in session.scalars(select(Product).where(Product.id.in_(required)).order_by(Product.name)):
            projected = max(0, product.quantity - before[product.id])
            missing = round(required[product.id] - projected, 6)
            if missing <= 0:
                continue
            estimate = round(missing * product.unit_price, 2) if product.unit_price is not None else None
            items.append({**product_data(product), "quantity": missing, "estimated": estimate,
                          "projected_stock": round(projected, 6), "checked": product.id in checked})
        estimated = round(sum(item["estimated"] or 0 for item in items), 2)
        remaining = budget_for(session, today)["remaining"]
        over_budget = bool(items) and estimated > max(remaining, 0)
        suggestions = []
        if over_budget:
            substitutes = {"ravioles": "arroz con salsa", "milanesa": "arroz o fideos con queso",
                           "hamburguesa": "fideos con queso", "papa": "arroz",
                           "banana": "manzana", "manzana": "banana"}
            ranked = sorted((item for item in items if item["id"] in substitutes),
                            key=lambda item: item["estimated"] or 0, reverse=True)
            for item in ranked[:3]:
                suggestions.append(f"Reemplazá parte de {item['name'].lower()} por {substitutes[item['id']]} si tenés stock.")
            if not suggestions:
                suggestions.append("Comprá solo la cantidad faltante y postergá los adelantos de stock.")
        return {"start": start, "end": end - timedelta(days=1), "estimated": estimated,
                "remaining": remaining, "over_budget": over_budget, "items": items,
                "unpriced": sum(item["estimated"] is None for item in items), "suggestions": suggestions}


@app.patch("/api/shopping/{product_id}")
def check_item(product_id: str, body: Check):
    start = saturday(local_today())
    with write_session() as session:
        require_product(session, product_id)
        check = session.get(ShoppingCheck, (start, product_id))
        if body.checked and check is None:
            session.add(ShoppingCheck(start=start, product_id=product_id))
        if not body.checked and check is not None:
            session.delete(check)
        return {"checked": body.checked}
