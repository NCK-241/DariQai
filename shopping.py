from collections import defaultdict
from datetime import datetime

from sqlalchemy import select

from database import Medicine, Offer, Pharmacy
from pharmacy_hours import LOCAL_TIME, hours_status


def compare(db, city, ids, open_now=False):
    medicines = {item.id: item for item in db.scalars(
        select(Medicine).where(Medicine.id.in_(ids), Medicine.active.is_(True))
    )}
    query = (select(Offer, Pharmacy).join(Pharmacy)
             .where(Offer.medicine_id.in_(medicines), Pharmacy.city == city, Offer.stock > 0)
             .order_by(Offer.price, Offer.id))
    by_branch = defaultdict(dict)
    best = {}
    now = datetime.now(LOCAL_TIME)
    for offer, pharmacy in db.execute(query):
        if open_now and not hours_status(pharmacy.hours, now).is_open:
            continue
        by_branch[pharmacy.id][offer.medicine_id] = {"price": offer.price, "pharmacy": pharmacy}
        best.setdefault(offer.medicine_id, {"price": offer.price, "pharmacy": pharmacy})
    rows = []
    for offers in by_branch.values():
        rows.append({"pharmacy": next(iter(offers.values()))["pharmacy"],
                     "found": len(offers), "price": sum(offer["price"] for offer in offers.values()),
                     "complete": len(offers) == len(ids), "offers": offers,
                     "cart_items": [{"medicine_id": key, "price": value["price"]} for key, value in offers.items()]})
    rows.sort(key=lambda row: (-row["found"], row["price"], row["pharmacy"].id))
    split_total = sum(offer["price"] for offer in best.values()) if ids and len(best) == len(ids) else None
    full_branch = next((row for row in rows if row["complete"]), None)
    return {"items": [{"id": key, "medicine": medicines.get(key), "best": best.get(key)} for key in ids],
            "branches": rows, "full_branch": full_branch, "split_total": split_total}
