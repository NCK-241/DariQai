from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import booking
import catalog
import inventory_activity
from database import Category, Medicine, Offer, Pharmacy, User
from schemas import CategoryInput, Credentials, ListCartInput, MedicineInput, NoticeRead, OfferInput, PharmacyInput, Quantity, Registration
from security import COOKIE, get_db, hash_password, require_admin, require_user, token_for, verify_password

api = APIRouter(prefix="/api")
POS = Annotated[int, Path(gt=0)]


def commit(db):
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Бұл жазба бұрыннан бар немесе басқа жазбамен байланысқан.") from error


def login(db, data):
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Пошта немесе құпиясөз қате.")
    return user


def session_cookie(response, request, user):
    response.set_cookie(COOKIE, token_for(user), max_age=28800, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return {"id": user.id, "name": user.name, "role": user.role}


@api.get("/categories", tags=["Каталог"])
def category_list(db=Depends(get_db)):
    return catalog.categories(db)


@api.get("/medicines", tags=["Каталог"])
def search(filters: Annotated[catalog.Filters, Query()], db=Depends(get_db)):
    return catalog.catalog(db, filters)


@api.get("/medicines/{medicine_id}", tags=["Каталог"])
def medicine(medicine_id: POS, city: catalog.City = catalog.DEFAULT_CITY, db=Depends(get_db)):
    return catalog.detail(db, medicine_id, city)


@api.post("/register", status_code=201, tags=["Аккаунт"])
def register(data: Registration, request: Request, response: Response, db=Depends(get_db)):
    user = User(name=data.name, email=data.email, password_hash=hash_password(data.password), role="customer")
    db.add(user)
    commit(db)
    return session_cookie(response, request, user)


@api.post("/login", tags=["Аккаунт"])
def login_browser(data: Credentials, request: Request, response: Response, db=Depends(get_db)):
    return session_cookie(response, request, login(db, data))


@api.post("/token", tags=["Аккаунт"])
def login_token(form: Annotated[OAuth2PasswordRequestForm, Depends()], db=Depends(get_db)):
    credentials = Credentials.model_validate({"email": form.username, "password": form.password})
    return {"access_token": token_for(login(db, credentials)), "token_type": "bearer"}


@api.post("/logout", tags=["Аккаунт"])
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@api.get("/cart", tags=["Себет"])
def cart(user=Depends(require_user), db=Depends(get_db)):
    return booking.cart(db, user.id)


@api.post("/cart/from-list", tags=["Себет"])
def add_list(data: ListCartInput, user=Depends(require_user)):
    return booking.add_list(user.id, data.pharmacy_id, data.items)


@api.get("/notifications", tags=["Хабарламалар"])
def notifications(user=Depends(require_user), db=Depends(get_db)):
    records = inventory_activity.notifications(db, user.id)
    return {"unread": inventory_activity.unread_count(db, user.id),
            "notices": [{"id": note.id, "message": note.message, "read": note.read, "created_at": note.created_at}
                        for note, _, _ in records["notices"]],
            "watches": [offer.id for offer, _, _ in records["watches"]]}


@api.post("/notifications/read", tags=["Хабарламалар"])
def read_notices(data: NoticeRead, user=Depends(require_user), db=Depends(get_db)):
    inventory_activity.mark_read(db, user.id, data.through_id)
    return {"ok": True}


@api.put("/stock-watches/{offer_id}", tags=["Хабарламалар"])
def subscribe(offer_id: POS, user=Depends(require_user)):
    inventory_activity.subscribe(user.id, offer_id)
    return {"watching": True}


@api.delete("/stock-watches/{offer_id}", tags=["Хабарламалар"])
def unsubscribe(offer_id: POS, user=Depends(require_user)):
    inventory_activity.unsubscribe(user.id, offer_id)
    return {"watching": False}


@api.get("/offers/{offer_id}/price-history", tags=["Каталог"])
def price_history(offer_id: POS, db=Depends(get_db)):
    data = inventory_activity.price_history(db, offer_id)
    return {"offer_id": offer_id, "points": [{"price": point.price, "recorded_at": point.recorded_at}
                                            for point in data["points"]]}


@api.put("/cart/{offer_id}", tags=["Себет"])
def quantity(offer_id: POS, data: Quantity, user=Depends(require_user)):
    return booking.set_quantity(user.id, offer_id, data.quantity)


@api.delete("/cart/{offer_id}", tags=["Себет"])
def remove(offer_id: POS, user=Depends(require_user)):
    return booking.remove(user.id, offer_id)


@api.post("/bookings", status_code=201, tags=["Бронь"])
def checkout(user=Depends(require_user)):
    return booking.checkout(user.id)


@api.get("/bookings", tags=["Бронь"])
def history(user=Depends(require_user), db=Depends(get_db)):
    return booking.history(db, user.id)


admin = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)], tags=["Әкімші"])


@admin.get("/medicines")
def admin_items(db=Depends(get_db)):
    return db.scalars(select(Medicine).order_by(Medicine.id)).all()


@admin.post("/medicines", status_code=201)
def create_medicine(data: MedicineInput, db=Depends(get_db)):
    find(db, Category, data.category_id)
    item = Medicine(**data.model_dump())
    db.add(item)
    commit(db)
    return item


@admin.put("/medicines/{medicine_id}")
def update_medicine(medicine_id: POS, data: MedicineInput, db=Depends(get_db)):
    find(db, Category, data.category_id)
    item = find(db, Medicine, medicine_id)
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    commit(db)
    return item


@admin.delete("/medicines/{medicine_id}")
def delete_medicine(medicine_id: POS, db=Depends(get_db)):
    item = find(db, Medicine, medicine_id)
    db.refresh(item)
    # Old cart entries can still reference the offer and can be removed by their owners.
    if db.scalar(select(Offer.id).where(Offer.medicine_id == item.id).limit(1)) is None:
        db.delete(item)
    else:
        item.active = False
    commit(db)
    return {"ok": True}


@admin.post("/categories", status_code=201)
def create_category(data: CategoryInput, db=Depends(get_db)):
    category = Category(name=data.name, icon="spark")
    db.add(category)
    commit(db)
    return category


@admin.put("/categories/{category_id}")
def update_category(category_id: POS, data: CategoryInput, db=Depends(get_db)):
    category = find(db, Category, category_id)
    category.name = data.name
    commit(db)
    return category


@admin.delete("/categories/{category_id}")
def delete_category(category_id: POS, db=Depends(get_db)):
    db.delete(find(db, Category, category_id))
    commit(db)
    return {"ok": True}


@admin.put("/medicines/{medicine_id}/offers/{pharmacy_id}")
def update_offer(medicine_id: POS, pharmacy_id: POS, data: OfferInput):
    return inventory_activity.change_offer(medicine_id, pharmacy_id, data.price, data.stock)


def find(db, model, key):
    item = db.get(model, key)
    if item is None:
        raise HTTPException(404, "Жазба табылмады.")
    return item


@admin.put("/pharmacies/{pharmacy_id}")
def update_pharmacy(pharmacy_id: POS, data: PharmacyInput, db=Depends(get_db)):
    item = find(db, Pharmacy, pharmacy_id)
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    commit(db)
    return item


api.include_router(admin)
