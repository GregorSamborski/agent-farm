import re
from typing import Annotated
from pydantic import Field
from .common import Output, generate

Amount = Annotated[int, Field(ge=0)]


class Offer(Output):
    provider: str | None
    download_mbps: Amount | None
    upload_mbps: Amount | None
    monthly_price_pence: Amount | None
    contract_months: Amount | None
    activation_fee_pence: Amount | None
    annual_increase_pence: Amount | None


def check(offer, text):
    # Only normalise an explicit standalone statement, never a conditional waiver.
    if (
        re.search(r"(?:^|[.!?])\s*no activation fee(?:[.!](?=\s|$)|$)", text, re.I)
        and len(re.findall("activation fee", text, re.I)) == 1
    ):
        if offer.activation_fee_pence:
            raise ValueError("Conflicting activation fee")
        offer.activation_fee_pence = 0
    return offer.model_dump()


def run(text):
    offer = generate(
        Offer,
        "Extract one UK broadband deal. Use integer pence. Missing fields are null. Explicitly free fees are 0. For conditional charges use null.",
        text,
    )
    return check(offer, text)
