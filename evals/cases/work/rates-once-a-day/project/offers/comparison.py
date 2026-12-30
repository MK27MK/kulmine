"""Reads the offers of a request and puts them in one currency."""
import csv
from dataclasses import dataclass
from decimal import Decimal

from offers.rates import convert


@dataclass(frozen=True)
class Offer:
    supplier: str
    origin: str
    price: Decimal
    currency: str
    kg: int


@dataclass(frozen=True)
class ComparedOffer:
    offer: Offer
    price: Decimal
    total: Decimal


def read_offers(path):
    with open(path, newline="", encoding="utf-8") as offers_file:
        return [
            Offer(row["supplier"], row["origin"], Decimal(row["price"]), row["currency"].upper(), int(row["kg"]))
            for row in csv.DictReader(offers_file)
        ]


def compare(settings, offers, currency, day=None):
    """The offers in that currency, the cheapest per kg first."""
    compared_offers = []
    for offer in offers:
        price = convert(settings, offer.price, offer.currency, currency, day)
        compared_offers.append(ComparedOffer(offer, price, price * offer.kg))
    return sorted(compared_offers, key=lambda compared: compared.price)
