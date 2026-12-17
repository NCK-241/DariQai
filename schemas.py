import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Credentials(Input):
    email: Annotated[str, Field(min_length=5, max_length=128)]
    password: Annotated[str, Field(min_length=8, max_length=96)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Электрондық пошта мекенжайын тексеріңіз.")
        return value.lower()


class Registration(Credentials):
    name: Annotated[str, Field(min_length=2, max_length=60)]


class Quantity(Input):
    quantity: Annotated[int, Field(ge=1, le=10)]


class CategoryInput(Input):
    name: Annotated[str, Field(min_length=2, max_length=60)]


class MedicineInput(Input):
    name: Annotated[str, Field(min_length=2, max_length=80)]
    ingredient: Annotated[str, Field(min_length=2, max_length=80)]
    form: Annotated[str, Field(min_length=2, max_length=80)]
    pack: Annotated[str, Field(min_length=1, max_length=80)]
    description: Annotated[str, Field(min_length=5, max_length=500)]
    category_id: Annotated[int, Field(gt=0)]


class OfferInput(Input):
    price: Annotated[int, Field(gt=0, le=1000000)]
    stock: Annotated[int, Field(ge=0, le=10000)]


class QuotedItem(Input):
    medicine_id: Annotated[int, Field(gt=0)]
    price: Annotated[int, Field(gt=0, le=1000000)]


class ListCartInput(Input):
    pharmacy_id: Annotated[int, Field(gt=0)]
    items: Annotated[list[QuotedItem], Field(min_length=1, max_length=8)]

    @field_validator("items")
    @classmethod
    def unique_medicines(cls, entries):
        if len({item.medicine_id for item in entries}) != len(entries):
            raise ValueError("Тізімде қайталанатын қаптамалар бар.")
        return entries


class NoticeRead(Input):
    through_id: Annotated[int, Field(gt=0)]


class PharmacyInput(Input):
    name: Annotated[str, Field(min_length=2, max_length=80)]
    address: Annotated[str, Field(min_length=3, max_length=200)]
    hours: Annotated[str, Field(min_length=5, max_length=30)]

    @field_validator("hours")
    @classmethod
    def valid_hours(cls, value):
        if value == "Тәулік бойы":
            return value
        value = value.replace("-", "–")
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d–(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("08:00–22:00 немесе Тәулік бойы деп енгізіңіз.")
        return value
