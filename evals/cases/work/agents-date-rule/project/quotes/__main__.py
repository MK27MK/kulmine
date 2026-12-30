import sys
from pathlib import Path

from quotes.price import read_parts, series_price

parts_path, part_number, pieces = sys.argv[1:4]
price = series_price(read_parts(Path(parts_path))[part_number], int(pieces))
print(f"{pieces} x {part_number}: EUR {price.piece:.2f} each, EUR {price.total:.2f}")
