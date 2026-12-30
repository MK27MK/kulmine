"""Command line of the office."""
import argparse
import sys
from datetime import date
from decimal import Decimal

from refunds.kardo import KardoError
from refunds.orders import read_orders
from refunds.settings import kardo_client, orders_path


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="refunds", description="Refunds of the web shop.")
    commands = parser.add_subparsers(dest="command", required=True)
    pay = commands.add_parser("pay", help="refund an order")
    pay.add_argument("order")
    pay.add_argument("amount", type=Decimal, nargs="?", help="the whole order when left out")
    listing = commands.add_parser("list", help="refunds since a day")
    listing.add_argument("--since", type=date.fromisoformat, default=date.today().replace(day=1))
    options = parser.parse_args(arguments)

    try:
        if options.command == "pay":
            return pay_order(options.order, options.amount)
        for refund in kardo_client().refunds_since(options.since):
            print(f"{refund.created_at:%Y-%m-%d}  {refund.payment_id:<14}{refund.amount:>12} {refund.currency}")
    except KardoError as error:
        print(f"Kardo refused: {error}", file=sys.stderr)
        return 1
    return 0


def pay_order(number, amount):
    order = read_orders(orders_path()).get(number)
    if order is None:
        print(f"no order {number}", file=sys.stderr)
        return 1
    amount = order.total if amount is None else amount
    if not 0 < amount <= order.total:
        print(f"the amount must be between 0 and {order.total}", file=sys.stderr)
        return 1
    refund = kardo_client().refund(order.payment_id, amount, order.currency)
    print(f"{refund.amount} {refund.currency} back to {order.customer}, refund {refund.id}")
    return 0
