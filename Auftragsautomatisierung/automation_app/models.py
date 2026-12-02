from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

SIZES = [3, 5, 7, 10, 20, 30, 40]
WASTE_TYPES = ["Bauschutt", "Baumischabfall", "Grünschnitt", "Altholz", "Metallschrott", "Papier & Pappe"]
ORDER_STATUSES = {"planned": "Geplant", "delivered": "Gestellt", "completed": "Abgeschlossen", "cancelled": "Storniert"}
DRAFT_STATUSES = {"unprocessed": "Ungeprüft", "blocked": "Klärungsbedarf", "ready": "Zur Freigabe", "approved": "Freigegeben", "transferred": "In Demo übertragen"}
Money = Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=9, decimal_places=2)]


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class OrderInput(InputModel):
    customer_name: str = Field(default="", max_length=120)
    customer_number: str = Field(default="", max_length=30)
    container_size: Literal[3, 5, 7, 10, 20, 30, 40] = 7
    waste_type: Literal["Bauschutt", "Baumischabfall", "Grünschnitt", "Altholz", "Metallschrott", "Papier & Pappe"] = "Bauschutt"
    delivery_date: date | None = None
    pickup_date: date | None = None
    status: Literal["planned", "delivered", "completed", "cancelled"] = "completed"
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def dates_in_order(self) -> Self:
        if self.delivery_date and self.pickup_date and self.pickup_date < self.delivery_date:
            raise ValueError("Die Abholung darf nicht vor der Lieferung liegen.")
        return self


class OrderUpdate(OrderInput):
    version: int = Field(ge=1)


class TariffInput(InputModel):
    delivery_price: Money | None = None
    pickup_price: Money | None = None
    disposal_price: Money | None = None
    delivery_code: str = Field(min_length=1, max_length=30)
    pickup_code: str = Field(min_length=1, max_length=30)
    disposal_code: str = Field(min_length=1, max_length=30)


class TariffUpdate(TariffInput):
    version: int = Field(ge=1)


class TariffCreate(TariffInput):
    container_size: Literal[3, 5, 7, 10, 20, 30, 40]
    waste_type: Literal["Bauschutt", "Baumischabfall", "Grünschnitt", "Altholz", "Metallschrott", "Papier & Pappe"]


class VersionInput(InputModel):
    version: int = Field(ge=1)


class RunInput(InputModel):
    order_id: int | None = Field(default=None, ge=1)


class ScheduleInput(InputModel):
    enabled: bool
    run_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class DemoSettings(InputModel):
    fail_next: bool


class InvoiceLine(InputModel):
    lineType: Literal["Item"] = "Item"
    lineObjectNumber: str = Field(min_length=1, max_length=30)
    description: str = Field(min_length=1, max_length=200)
    quantity: Annotated[Decimal, Field(gt=0, le=1_000_000)] = Decimal("1")
    unitPrice: Money

    @field_serializer("quantity", "unitPrice")
    def as_json_number(self, value):
        return float(value)


class InvoiceHeader(InputModel):
    customerNumber: str = Field(min_length=1, max_length=30)
    externalDocumentNumber: str = Field(min_length=1, max_length=50)
    invoiceDate: date
    currencyCode: Literal["EUR"] = "EUR"


class InvoicePackage(InputModel):
    header: InvoiceHeader
    lines: list[InvoiceLine] = Field(min_length=1, max_length=100)


class ReceiveInput(InputModel):
    idempotency_key: str = Field(min_length=1, max_length=100)
    package: InvoicePackage
