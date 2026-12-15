"""Response schema pieces shared by several modules."""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

from app.core.money import CURRENCY, azn_amount


class Money(BaseModel):
    """Money is `{"amount": "25.50", "currency": "AZN"}`: a decimal string, never a float."""

    amount: str = Field(examples=["25.00"])
    currency: str = Field(default=CURRENCY, examples=[CURRENCY])


def _from_qepik(value: object) -> object:
    return Money(amount=azn_amount(value)) if isinstance(value, int) else value


# Views carry whole qəpik (int); responses show Money.
MoneyFromQepik = Annotated[Money | None, BeforeValidator(_from_qepik)]
RequiredMoneyFromQepik = Annotated[Money, BeforeValidator(_from_qepik)]
