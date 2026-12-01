from fastapi import HTTPException
from sqlalchemy import select, text, update

from database import Booking, BookingLine, CartLine, Medicine, Offer, Pharmacy, Session


def cart_rows(db, user_id):
    query = (select(CartLine, Offer, Medicine, Pharmacy)
             .join(Offer, CartLine.offer_id == Offer.id).join(Medicine).join(Pharmacy)
             .where(CartLine.user_id == user_id).order_by(CartLine.offer_id))
    return db.execute(query).all()


def cart(db, user_id):
    rows = [{"offer_id": offer.id, "medicine_id": med.id, "item": f"{med.name} · {med.pack}",
             "city": pharmacy.city, "pickup": f"{pharmacy.city}, {pharmacy.name}, {pharmacy.address}",
             "quantity": line.quantity, "price": offer.price,
             "stock": offer.stock if med.active else 0}
            for line, offer, med, pharmacy in cart_rows(db, user_id)]
    return {"items": rows, "total": sum(row["quantity"] * row["price"] for row in rows)}


def set_quantity(user_id, offer_id, quantity):
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        offer = db.get(Offer, offer_id)
        if offer is None or not db.get(Medicine, offer.medicine_id).active:
            raise HTTPException(404, "Ұсыныс табылмады.")
        if offer.stock < quantity:
            raise HTTPException(409, "Қоймадағы қор жеткіліксіз.")
        line = db.get(CartLine, (user_id, offer_id))
        if line is None:
            db.add(CartLine(user_id=user_id, offer_id=offer_id, quantity=quantity))
        else:
            line.quantity = quantity
        db.flush()
        return cart(db, user_id)


def add_list(user_id, pharmacy_id, items):
    quoted = {item.medicine_id: item.price for item in items}
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        offers = db.scalars(select(Offer).join(Medicine).where(
            Offer.pharmacy_id == pharmacy_id, Offer.medicine_id.in_(quoted), Medicine.active.is_(True)
        )).all()
        if len(offers) != len(quoted):
            raise HTTPException(409, "Дәріханадағы ұсыныстар өзгерді. Тізімді жаңартыңыз.")
        for offer in offers:
            line = db.get(CartLine, (user_id, offer.id))
            if offer.price != quoted[offer.medicine_id] or offer.stock < (line.quantity if line else 1):
                raise HTTPException(409, "Баға немесе қор өзгерді. Тізімді жаңартыңыз.")
            if line is None:
                db.add(CartLine(user_id=user_id, offer_id=offer.id, quantity=1))
        db.flush()
        return cart(db, user_id)


def remove(user_id, offer_id):
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        line = db.get(CartLine, (user_id, offer_id))
        if line is not None:
            db.delete(line)
            db.flush()
        return cart(db, user_id)


def checkout(user_id):
    with Session.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        rows = cart_rows(db, user_id)
        if not rows:
            raise HTTPException(409, "Себет бос.")
        booking = Booking(user_id=user_id, total=0)
        db.add(booking)
        db.flush()
        for line, offer, medicine, pharmacy in rows:
            if not medicine.active:
                raise HTTPException(409, f"{medicine.name} каталогтан алынып тасталды.")
            updated = db.execute(update(Offer).where(
                Offer.id == offer.id, Offer.stock >= line.quantity
            ).values(stock=Offer.stock - line.quantity))
            if updated.rowcount != 1:
                raise HTTPException(409, f"{medicine.name} қоры жеткіліксіз.")
            db.add(BookingLine(booking_id=booking.id, item=f"{medicine.name} · {medicine.pack}",
                               pickup=f"{pharmacy.city}, {pharmacy.name}, {pharmacy.address}",
                               quantity=line.quantity, price=offer.price))
            booking.total += offer.price * line.quantity
            db.delete(line)
        return {"id": booking.id, "total": booking.total}


def history(db, user_id):
    orders = db.scalars(select(Booking).where(Booking.user_id == user_id).order_by(Booking.id.desc())).all()
    lines = db.scalars(select(BookingLine).join(Booking).where(Booking.user_id == user_id)
                       .order_by(BookingLine.id)).all()
    by_booking = {}
    for line in lines:
        by_booking.setdefault(line.booking_id, []).append(line)
    return [{"id": order.id, "created_at": order.created_at, "total": order.total,
             "items": by_booking.get(order.id, [])} for order in orders]
