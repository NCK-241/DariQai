from sqlalchemy import select, text

from catalog_expansion import expand_catalog

from database import Base, Category, Medicine, Offer, Pharmacy, Session, User, engine
from inventory_activity import timestamp
from security import hash_password

CITIES = ("Қызылорда", "Көкшетау", "Астана", "Алматы")
CATEGORIES = (
    ("Ауырсыну", "pulse"), ("Суық тию", "snow"), ("Ас қорыту", "leaf"),
    ("Аллергия", "sun"), ("Дәрумендер", "spark"), ("Антисептиктер", "shield"),
)
ITEMS = (
    (1, "Парацетамол", "Парацетамол", "Таблетка", "500 мг · №10", 290, "lavender"),
    (1, "Ибупрофен", "Ибупрофен", "Таблетка", "200 мг · №20", 790, "peach"),
    (4, "Лоратадин", "Лоратадин", "Таблетка", "10 мг · №10", 520, "mint"),
    (2, "Амброксол", "Амброксол", "Шәрбат", "100 мл", 980, "blue"),
    (5, "Аскорбин қышқылы", "Аскорбин қышқылы", "Драже", "50 мг · №50", 430, "peach"),
    (6, "Хлоргексидин", "Хлоргексидин", "Ерітінді", "0,05% · 100 мл", 410, "mint"),
    (3, "Белсендірілген көмір", "Белсендірілген көмір", "Таблетка", "250 мг · №10", 230, "blue"),
    (4, "Цетиризин", "Цетиризин", "Таблетка", "10 мг · №10", 1020, "lavender"),
    (1, "Парацетамол", "Парацетамол", "Таблетка", "500 мг · №20", 520, "lavender"),
    (2, "Ацетилцистеин", "Ацетилцистеин", "Ұнтақ", "200 мг · №20", 1380, "blue"),
    (3, "Диосмектит", "Диосмектит", "Ұнтақ", "3 г · №10", 1060, "mint"),
    (6, "Сутек асқын тотығы", "Сутек асқын тотығы", "Ерітінді", "3% · 100 мл", 280, "peach"),
    (5, "Фолий қышқылы", "Фолий қышқылы", "Таблетка", "1 мг · №50", 610, "lavender"),
    (4, "Дезлоратадин", "Дезлоратадин", "Таблетка", "5 мг · №10", 1490, "mint"),
    (3, "Симетикон", "Симетикон", "Капсула", "40 мг · №25", 1720, "peach"),
    (2, "Натрий хлориді", "Натрий хлориді", "Ерітінді", "0,9% · 100 мл", 340, "blue"),
)
DEMO = (("Демо пайдаланушы", "demo@dariqai.test", "DariDemo38!", "customer"),
        ("Каталог әкімшісі", "admin@dariqai.test", "DariAdmin38!", "admin"))


def initialize():
    Base.metadata.create_all(engine)
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        if db.scalar(select(User.id).limit(1)) is None:
            seed_initial(db)
        db.flush()
        expand_catalog(db)
        db.flush()
        db.execute(text("""
            INSERT INTO offer_prices (offer_id, price, recorded_at)
            SELECT offers.id, offers.price, :recorded_at FROM offers
            WHERE NOT EXISTS (SELECT 1 FROM offer_prices WHERE offer_prices.offer_id = offers.id)
        """), {"recorded_at": timestamp()})


def seed_initial(db):
    db.add_all(Category(id=i, name=name, icon=icon) for i, (name, icon) in enumerate(CATEGORIES, 1))
    db.flush()
    for i, (category, name, ingredient, form, pack, price, color) in enumerate(ITEMS, 1):
        db.add(Medicine(id=i, category_id=category, name=name, ingredient=ingredient, form=form,
                        pack=pack, photo=color,
                        description=f"{name} · {form.lower()} · {pack}. Бұл қаптама туралы оқу каталогындағы жазба."))
    sites = [("Sana", "Абай көшесі, 18", "08:00–22:00"),
             ("Aq Niyet", "Достық даңғылы, 42", "09:00–21:00"),
             ("Orta", "Әуезов көшесі, 7", "Тәулік бойы")]
    for city_id, city in enumerate(CITIES):
        for shop, (name, address, hours) in enumerate(sites, 1):
            db.add(Pharmacy(id=city_id * 3 + shop, city=city, name=name, address=address, hours=hours))
    db.flush()
    for i, (_, _, _, _, _, price, _) in enumerate(ITEMS, 1):
        for city_id, _ in enumerate(CITIES):
            for shop in range(1, 4):
                stock = (i * 3 + city_id + shop * 5) % 20
                if i % 5 == 0 and shop == 3 or i == 16 and city_id == 0:
                    stock = 0
                db.add(Offer(medicine_id=i, pharmacy_id=city_id * 3 + shop,
                             price=price + city_id * 30 + (shop - 1) * 65, stock=stock))
    for name, email, password, role in DEMO:
        db.add(User(name=name, email=email, password_hash=hash_password(password), role=role))
