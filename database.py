import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATA = Path(os.environ.get("DARIQAI_DATA", Path(__file__).parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{(DATA / 'dariqai.sqlite3').as_posix()}")
Session = sessionmaker(engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def enable_foreign_keys(connection, _):
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")


class Base(DeclarativeBase):
    pass


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    icon: Mapped[str]


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str]
    ingredient: Mapped[str]
    form: Mapped[str]
    pack: Mapped[str]
    description: Mapped[str]
    photo: Mapped[str] = mapped_column(default="")
    active: Mapped[bool] = mapped_column(default=True)


class Pharmacy(Base):
    __tablename__ = "pharmacies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    address: Mapped[str]
    hours: Mapped[str]


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (UniqueConstraint("medicine_id", "pharmacy_id"),
                      CheckConstraint("price > 0"), CheckConstraint("stock >= 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), index=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id"))
    price: Mapped[int]
    stock: Mapped[int]


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(default="customer")


class CartLine(Base):
    __tablename__ = "cart_lines"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 10"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), primary_key=True)
    quantity: Mapped[int]


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[str] = mapped_column(default=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    total: Mapped[int]


class BookingLine(Base):
    __tablename__ = "booking_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    item: Mapped[str]
    pickup: Mapped[str]
    quantity: Mapped[int]
    price: Mapped[int]


class OfferPrice(Base):
    __tablename__ = "offer_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), index=True)
    price: Mapped[int]
    recorded_at: Mapped[str]


class StockWatch(Base):
    __tablename__ = "stock_watches"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), primary_key=True, index=True)


class Notice(Base):
    __tablename__ = "notices"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"))
    message: Mapped[str]
    created_at: Mapped[str]
    read: Mapped[bool] = mapped_column(default=False)
