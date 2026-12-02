from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ContainerSize = Literal[3, 5, 7, 10, 20, 30, 40]
WasteType = Literal["Baumischabfall", "Bauschutt", "Grünschnitt", "Altholz", "Papier & Pappe", "Metallschrott"]
Status = Literal["planned", "delivered", "collected", "completed", "cancelled"]

SIZES = [3, 5, 7, 10, 20, 30, 40]
WASTE_TYPES = ["Baumischabfall", "Bauschutt", "Grünschnitt", "Altholz", "Papier & Pappe", "Metallschrott"]
STATUS_LABELS = {
    "planned": "Geplant", "delivered": "Gestellt", "collected": "Abgeholt",
    "completed": "Abgeschlossen", "cancelled": "Storniert",
}
TRANSITIONS = {
    "planned": ["delivered", "cancelled"],
    "delivered": ["collected"],
    "collected": ["completed"],
    "completed": [],
    "cancelled": [],
}


class OrderInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    customer: str = Field(min_length=2, max_length=120)
    contact: str = Field(default="", max_length=100)
    phone: str = Field(default="", max_length=50)
    street: str = Field(min_length=3, max_length=160)
    postal_code: str = Field(pattern=r"^\d{5}$")
    city: str = Field(min_length=2, max_length=100)
    container_size: ContainerSize
    waste_type: WasteType
    delivery_date: date
    pickup_date: date
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.pickup_date < self.delivery_date:
            raise ValueError("Das Abholdatum darf nicht vor dem Lieferdatum liegen.")
        return self


class OrderUpdate(OrderInput):
    version: int = Field(ge=1)


class StatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status
    version: int = Field(ge=1)
