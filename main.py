from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from starlette.exceptions import HTTPException

import booking
import catalog
import inventory_activity
import shopping
from api import api
from database import Medicine, Offer, Pharmacy
from pharmacy_hours import LOCAL_TIME, hours_status
from security import get_db, signed_in
from seed import CITIES, initialize

ROOT = Path(__file__).parent


@asynccontextmanager
async def lifespan(_):
    initialize()
    yield


app = FastAPI(title="DáriQai API", version="1.0.0", lifespan=lifespan,
              description="Дәріні іздеу, қорды салыстыру және оқу бронін рәсімдеу.")
app.include_router(api)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")
templates.env.filters["tenge"] = lambda number: f"{number:,} ₸".replace(",", " ")
templates.env.filters["local_datetime"] = lambda value: datetime.fromisoformat(value).astimezone(LOCAL_TIME).strftime("%d.%m.%Y %H:%M")


def render(request, name, user, city=catalog.DEFAULT_CITY, status=200, **data):
    return templates.TemplateResponse(request=request, name=name, status_code=status,
                                      context={"user": user, "city": city, "cities": CITIES, **data})


def enters(request, city=catalog.DEFAULT_CITY):
    return RedirectResponse("/account?" + urlencode({"next": request.url.path, "city": city}), status_code=303)


@app.exception_handler(HTTPException)
async def http_error(request, error):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": error.detail}, status_code=error.status_code, headers=error.headers)
    return render(request, "error.html", None, status=error.status_code, message=error.detail)


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
async def validation_error(request, error):
    errors = [{"loc": row["loc"], "msg": row["msg"], "type": row["type"]} for row in error.errors()]
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)
    return render(request, "error.html", None, status=422, message="Іздеу параметрлерін тексеріңіз.")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request, filters: Annotated[catalog.Filters, Query()],
         db=Depends(get_db), user=Depends(signed_in)):
    options = filters.model_dump(exclude_defaults=True)
    if set(options) - {"city"}:
        return RedirectResponse("/catalog?" + urlencode(options), status_code=307)
    return render(request, "home.html", user, filters.city, categories=catalog.categories(db))


def catalog_page(request, filters, db, user, pharmacy=None):
    path = f"/pharmacies/{pharmacy.id}" if pharmacy else "/catalog"
    base = filters.model_dump(exclude_defaults=True, exclude={"page"})
    return render(request, "catalog.html", user, filters.city, filters=filters, pharmacy=pharmacy,
                  results=catalog.catalog(db, filters, pharmacy.id if pharmacy else None),
                  categories=catalog.categories(db), base=urlencode(base), catalog_path=path,
                  filtered=bool(set(base) - {"city"}) or filters.page > 1,
                  medicines=db.scalars(select(Medicine).where(Medicine.active == True).order_by(Medicine.name)).all()
                  if pharmacy and user and user.role == "admin" else [],
                  offers={offer.medicine_id: offer for offer in db.scalars(select(Offer).where(Offer.pharmacy_id == pharmacy.id)).all()}
                  if pharmacy and user and user.role == "admin" else {})


@app.get("/catalog", response_class=HTMLResponse, include_in_schema=False)
def medicine_catalog(request: Request, filters: Annotated[catalog.Filters, Query()],
                     db=Depends(get_db), user=Depends(signed_in)):
    return catalog_page(request, filters, db, user)


@app.get("/medicine/{medicine_id}", response_class=HTMLResponse, include_in_schema=False)
def medicine(request: Request, medicine_id: int, city: catalog.City = catalog.DEFAULT_CITY,
             db=Depends(get_db), user=Depends(signed_in)):
    data = catalog.detail(db, medicine_id, city)
    now = datetime.now(LOCAL_TIME)
    for offer in data["offers"]:
        offer["status"] = hours_status(offer["hours"], now)
    watches = inventory_activity.watch_ids(db, user.id, data["offers"]) if user else set()
    return render(request, "medicine.html", user, city, watches=watches, **data)


@app.get("/offers/{offer_id}/price-history", response_class=HTMLResponse, include_in_schema=False)
def price_history(request: Request, offer_id: int, db=Depends(get_db), user=Depends(signed_in)):
    data = inventory_activity.price_history(db, offer_id)
    return render(request, "price_history.html", user, data["pharmacy"].city, **data)


@app.get("/notifications", response_class=HTMLResponse, include_in_schema=False)
def notifications(request: Request, city: catalog.City = catalog.DEFAULT_CITY,
                  db=Depends(get_db), user=Depends(signed_in)):
    if not user:
        return enters(request, city)
    return render(request, "notifications.html", user, city, **inventory_activity.notifications(db, user.id))


@app.get("/shopping-list", response_class=HTMLResponse, include_in_schema=False)
def shopping_list(request: Request, city: catalog.City = catalog.DEFAULT_CITY,
                  ids: Annotated[str, Query(pattern=r"^(?:[1-9][0-9]{0,8}(?:,[1-9][0-9]{0,8}){0,7})?$")] = "",
                  open_now: bool = False,
                  db=Depends(get_db), user=Depends(signed_in)):
    selected = list(dict.fromkeys(int(value) for value in ids.split(",") if value))
    return render(request, "shopping.html", user, city, open_now=open_now, selected_ids=",".join(map(str, selected)),
                  **shopping.compare(db, city, selected, open_now))


@app.get("/pharmacies", response_class=HTMLResponse, include_in_schema=False)
def pharmacies(request: Request, city: catalog.City = catalog.DEFAULT_CITY,
               open_now: bool = False, db=Depends(get_db), user=Depends(signed_in)):
    pharmacies = db.scalars(select(Pharmacy).where(Pharmacy.city == city).order_by(Pharmacy.id)).all()
    now = datetime.now(LOCAL_TIME)
    records = [(item, hours_status(item.hours, now)) for item in pharmacies]
    if open_now:
        records = [(item, status) for item, status in records if status.is_open]
    return render(request, "pharmacies.html", user, city, pharmacies=records, open_now=open_now)


@app.get("/pharmacies/{pharmacy_id}", response_class=HTMLResponse, include_in_schema=False)
def pharmacy_catalog(request: Request, pharmacy_id: int, filters: Annotated[catalog.Filters, Query()],
                     db=Depends(get_db), user=Depends(signed_in)):
    pharmacy = db.get(Pharmacy, pharmacy_id)
    if pharmacy is None:
        raise HTTPException(404, "Дәріхана табылмады.")
    return catalog_page(request, filters.model_copy(update={"city": pharmacy.city}), db, user, pharmacy)


@app.get("/account", response_class=HTMLResponse, include_in_schema=False)
def account(request: Request, city: catalog.City = catalog.DEFAULT_CITY, db=Depends(get_db), user=Depends(signed_in)):
    return render(request, "account.html", user, city, orders=booking.history(db, user.id) if user else [],
                  unread=inventory_activity.unread_count(db, user.id) if user else 0)


@app.get("/cart", response_class=HTMLResponse, include_in_schema=False)
def cart(request: Request, city: catalog.City = catalog.DEFAULT_CITY, db=Depends(get_db), user=Depends(signed_in)):
    if not user:
        return enters(request, city)
    return render(request, "cart.html", user, city, cart=booking.cart(db, user.id))


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
def admin(request: Request, pharmacy_id: Annotated[int | None, Query(gt=0)] = None,
          db=Depends(get_db), user=Depends(signed_in)):
    if not user:
        return enters(request)
    if user.role != "admin":
        raise HTTPException(403, "Әкімші рөлі қажет.")
    pharmacies = db.scalars(select(Pharmacy).order_by(Pharmacy.city, Pharmacy.id)).all()
    pharmacy = db.get(Pharmacy, pharmacy_id) if pharmacy_id else next(iter(pharmacies), None)
    if pharmacy_id and not pharmacy:
        raise HTTPException(404, "Дәріхана табылмады.")
    medicines = db.scalars(select(Medicine).where(Medicine.active.is_(True)).order_by(Medicine.name, Medicine.id)).all()
    offers = db.scalars(select(Offer).where(Offer.pharmacy_id == pharmacy.id)).all() if pharmacy else []
    return render(request, "admin.html", user, pharmacy.city if pharmacy else catalog.DEFAULT_CITY,
                  categories=catalog.categories(db), medicines=medicines,
                  pharmacies=pharmacies, pharmacy=pharmacy, offers={offer.medicine_id: offer for offer in offers})
