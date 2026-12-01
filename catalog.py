from collections import defaultdict
from math import ceil
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import Field, field_validator, model_validator
from sqlalchemy import select

from database import Category, Medicine, Offer, Pharmacy
from schemas import Input
from seed import CITIES

City = Literal["Қызылорда", "Көкшетау", "Астана", "Алматы"]
DEFAULT_CITY = CITIES[0]


class Filters(Input):
    city: City = DEFAULT_CITY
    q: Annotated[str, Field(max_length=100)] = ""
    category: Annotated[int, Field(ge=0)] = 0
    low: Annotated[int, Field(ge=0)] = 0
    high: Annotated[int | None, Field(ge=0)] = None
    available: bool = False
    sort: Literal["popular", "price", "name"] = "popular"
    page: Annotated[int, Field(ge=1)] = 1

    @field_validator("low", "high", mode="before")
    @classmethod
    def empty_price(cls, value, info):
        if value == "":
            return 0 if info.field_name == "low" else None
        return value

    @model_validator(mode="after")
    def price_range(self):
        if self.high is not None and self.high < self.low:
            raise ValueError("Жоғарғы баға төменгі бағадан кем болмауы керек.")
        return self


def categories(db):
    return db.scalars(select(Category).order_by(Category.id)).all()


def available_offers(db, medicine_id, city):
    query = select(Offer, Pharmacy).join(Pharmacy).where(
        Offer.medicine_id == medicine_id, Pharmacy.city == city
    ).order_by(Offer.stock == 0, Offer.price, Offer.id)
    return [{"id": offer.id, "price": offer.price, "stock": offer.stock,
             "pharmacy_id": pharmacy.id, "pharmacy": pharmacy.name, "address": pharmacy.address, "hours": pharmacy.hours}
            for offer, pharmacy in db.execute(query)]


def catalog(db, filters, pharmacy_id=None):
    query = select(Medicine, Category).join(Category).where(Medicine.active.is_(True)).order_by(Medicine.id)
    if filters.category:
        query = query.where(Medicine.category_id == filters.category)
    city_offers = select(Offer).join(Pharmacy).where(Pharmacy.city == filters.city, Offer.stock > 0)
    if pharmacy_id is not None:
        city_offers = city_offers.where(Offer.pharmacy_id == pharmacy_id)
    by_medicine = defaultdict(list)
    for offer in db.scalars(city_offers):
        by_medicine[offer.medicine_id].append(offer)
    terms = filters.q.casefold().split()
    items = []
    for medicine, category in db.execute(query):
        haystack = f"{medicine.name} {medicine.ingredient} {medicine.form} {medicine.pack}".casefold()
        if any(term not in haystack for term in terms):
            continue
        offers = by_medicine[medicine.id]
        price = min((offer.price for offer in offers), default=None)
        if price is None and (pharmacy_id is not None or filters.available or filters.low or filters.high is not None):
            continue
        if price is not None and (price < filters.low or (filters.high is not None and price > filters.high)):
            continue
        row = {"medicine": medicine, "category": category.name, "price": price, "count": len(offers)}
        if pharmacy_id is not None:
            row.update(offer_id=offers[0].id, stock=offers[0].stock)
        items.append(row)
    if filters.sort == "price":
        items.sort(key=lambda row: (row["price"] is None, row["price"] or 0))
    if filters.sort == "name":
        items.sort(key=lambda row: row["medicine"].name.casefold())
    start = (filters.page - 1) * 8
    return {"items": items[start:start + 8], "total": len(items), "pages": ceil(len(items) / 8)}


def detail(db, medicine_id, city):
    medicine = db.get(Medicine, medicine_id)
    if medicine is None or not medicine.active:
        raise HTTPException(404, "Дәрі табылмады.")
    category = db.get(Category, medicine.category_id)
    return {"medicine": medicine, "category": category.name, "offers": available_offers(db, medicine_id, city)}
