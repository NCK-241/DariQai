from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text, update

from database import Medicine, Notice, Offer, OfferPrice, Pharmacy, Session, StockWatch


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def change_offer(medicine_id, pharmacy_id, price, stock):
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        medicine = db.get(Medicine, medicine_id)
        pharmacy = db.get(Pharmacy, pharmacy_id)
        if medicine is None or pharmacy is None:
            raise HTTPException(404, "Жазба табылмады.")
        if not medicine.active:
            raise HTTPException(409, "Дәрі каталогтан алынып тасталған.")
        offer = db.scalar(select(Offer).where(Offer.medicine_id == medicine_id, Offer.pharmacy_id == pharmacy_id))
        previous_price = offer.price if offer else None
        previous_stock = offer.stock if offer else None
        if offer is None:
            offer = Offer(medicine_id=medicine_id, pharmacy_id=pharmacy_id, price=price, stock=stock)
            db.add(offer)
            db.flush()
        else:
            offer.price = price
            offer.stock = stock
        if previous_price != price:
            db.add(OfferPrice(offer_id=offer.id, price=price, recorded_at=timestamp()))
        if previous_stock == 0 and stock > 0:
            waiting = db.scalars(select(StockWatch.user_id).where(StockWatch.offer_id == offer.id)).all()
            db.add_all(Notice(user_id=user_id, offer_id=offer.id,
                              message=f"{medicine.name} · {medicine.pack} · {pharmacy.city}, {pharmacy.name}",
                              created_at=timestamp()) for user_id in waiting)
            db.execute(delete(StockWatch).where(StockWatch.offer_id == offer.id))
        return {"id": offer.id, "medicine_id": medicine_id, "pharmacy_id": pharmacy_id,
                "price": price, "stock": stock}


def subscribe(user_id, offer_id):
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        offer = db.get(Offer, offer_id)
        if offer is None or not db.get(Medicine, offer.medicine_id).active:
            raise HTTPException(404, "Ұсыныс табылмады.")
        if offer.stock > 0:
            raise HTTPException(409, "Бұл қаптама қазір қорда бар. Бетті жаңартыңыз.")
        if db.get(StockWatch, (user_id, offer_id)) is None:
            db.add(StockWatch(user_id=user_id, offer_id=offer_id))


def unsubscribe(user_id, offer_id):
    with Session.begin() as db:
        db.execute(delete(StockWatch).where(StockWatch.user_id == user_id, StockWatch.offer_id == offer_id))


def unread_count(db, user_id):
    return db.scalar(select(func.count()).select_from(Notice).where(Notice.user_id == user_id, Notice.read.is_(False)))


def watch_ids(db, user_id, offers):
    return set(db.scalars(select(StockWatch.offer_id).where(
        StockWatch.user_id == user_id, StockWatch.offer_id.in_(offer["id"] for offer in offers)
    )))


def notifications(db, user_id):
    notices = db.execute(select(Notice, Medicine, Pharmacy).join(Offer, Notice.offer_id == Offer.id)
                         .join(Medicine, Offer.medicine_id == Medicine.id)
                         .join(Pharmacy, Offer.pharmacy_id == Pharmacy.id)
                         .where(Notice.user_id == user_id).order_by(Notice.id.desc())).all()
    watches = db.execute(select(Offer, Medicine, Pharmacy).join(StockWatch, Offer.id == StockWatch.offer_id)
                         .join(Medicine, Offer.medicine_id == Medicine.id)
                         .join(Pharmacy, Offer.pharmacy_id == Pharmacy.id)
                         .where(StockWatch.user_id == user_id).order_by(Offer.id)).all()
    return {"notices": notices, "watches": watches}


def mark_read(db, user_id, through_id):
    db.execute(update(Notice).where(Notice.user_id == user_id, Notice.id <= through_id, Notice.read.is_(False)).values(read=True))
    db.commit()


def price_history(db, offer_id):
    row = db.execute(select(Offer, Medicine, Pharmacy).join(Medicine).join(Pharmacy)
                     .where(Offer.id == offer_id, Medicine.active.is_(True))).first()
    if row is None:
        raise HTTPException(404, "Ұсыныс табылмады.")
    offer, medicine, pharmacy = row
    points = db.scalars(select(OfferPrice).where(OfferPrice.offer_id == offer.id)
                        .order_by(OfferPrice.id.desc()).limit(50)).all()
    return {"offer": offer, "medicine": medicine, "pharmacy": pharmacy, "points": list(reversed(points))}
