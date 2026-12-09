from app.db import Base, Price, Product, Purchase, Setting, engine, local_today, write_session

PRODUCTS = (
    ("milanesa", "Milanesas de pollo", "g", "Heladera", 1150, 0, 8.9),
    ("hamburguesa", "Hamburguesas", "unidades", "Heladera", 4, 0, 2067.5),
    ("huevo", "Huevos", "unidades", "Heladera", 30, 0, 130),
    ("yogur", "Yogur", "ml", "Heladera", 2500, 0, 1.59),
    ("queso", "Queso cremoso o de barra", "g", "Heladera", 150, 150, None),
    ("tomate", "Tomates", "unidades", "Heladera", 3, 1, None),
    ("lechuga", "Lechuga", "plantas", "Heladera", 1.5, 0.5, None),
    ("mandarina", "Mandarina", "unidades", "Heladera", 1, 0, None),
    ("banana", "Bananas", "unidades", "Alacena", 5, 0, None),
    ("manzana", "Manzanas", "unidades", "Alacena", 2, 0, None),
    ("chia", "Semillas de chía", "g", "Alacena", 100, 0, 13.5),
    ("arroz", "Arroz", "g", "Alacena", 2000, 0, None),
    ("fideos", "Fideos", "g", "Alacena", 3000, 0, None),
    ("salsa", "Puré o salsa de tomate", "cajas", "Alacena", 1, 0, None),
    ("soda", "Soda", "botellas", "Alacena", 1, 0, 2200),
    ("papa", "Papas", "g", "Alacena", 0, 0, None),
    ("ravioles", "Ravioles", "g", "Freezer", 0, 0, None),
    ("gato", "Alimento para gato", "kg", "Alacena", 1, 0, 3200),
    ("perro", "Alimento para perro", "kg", "Alacena", 1, 0, 2600),
)


def seed():
    Base.metadata.create_all(engine)
    today = local_today()
    with write_session() as session:
        if session.get(Setting, "seeded"):
            return
        for product_id, name, unit, location, quantity, priority, unit_price in PRODUCTS:
            category = "other" if product_id in {"gato", "perro"} else "food"
            session.add(Product(id=product_id, name=name, unit=unit, location=location, quantity=quantity,
                                priority_quantity=priority, priority=bool(priority), unit_price=unit_price,
                                category=category))
        session.flush()
        for product_id, *_, unit_price in PRODUCTS:
            if unit_price is not None:
                session.add(Price(product_id=product_id, date=today, unit_price=unit_price))
        # The total includes the three advances. Only their known subtotals are itemized.
        initial = (
            ("huevo", "food", 30, 390000, 30),
            ("yogur", "food", 2500, 397500, 10),
            ("chia", "food", 100, 135000, 10),
            (None, "food", None, (36975 - 3900 - 3975 - 1350) * 100, 1),
            ("gato", "other", 1, 320000, 1),
            ("perro", "other", 1, 260000, 1),
        )
        for product_id, category, quantity, cents, days in initial:
            session.add(Purchase(product_id=product_id, date=today, category=category, quantity=quantity,
                                 cents=cents, days=days))
        session.add_all([Setting(key="seeded", value=today.isoformat()), Setting(key="gym", value="off")])


if __name__ == "__main__":
    seed()
    print("Inventario inicial verificado.")
