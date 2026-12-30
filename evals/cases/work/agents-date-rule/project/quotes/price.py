"""The price of a series, before the margin of the customer."""
import csv
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

EUR_PER_MINUTE = Decimal("1.05")
FULL_SETUP_BELOW = 50
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Part:
    number: str
    material_eur: Decimal
    minutes: Decimal
    setup_eur: Decimal


@dataclass(frozen=True)
class SeriesPrice:
    piece: Decimal
    total: Decimal


def read_parts(path):
    with open(path, newline="", encoding="utf-8") as parts_file:
        return {
            row["part"]: Part(row["part"], Decimal(row["material_eur"]), Decimal(row["minutes"]), Decimal(row["setup_eur"]))
            for row in csv.DictReader(parts_file)
        }


def series_price(part, pieces):
    piece = part.material_eur + part.minutes * EUR_PER_MINUTE
    if pieces < FULL_SETUP_BELOW:
        piece = piece.quantize(CENT, ROUND_HALF_UP)
        return SeriesPrice(piece, piece * pieces + part.setup_eur)
    piece = (piece + part.setup_eur / pieces).quantize(CENT, ROUND_HALF_UP)
    return SeriesPrice(piece, piece * pieces)
