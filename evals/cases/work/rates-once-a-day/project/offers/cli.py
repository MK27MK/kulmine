"""Command line of offers."""
import argparse
import sys
from datetime import date
from decimal import Decimal

from offers.comparison import compare, read_offers
from offers.rates import RatesError, convert
from offers.settings import load_settings


def build_parser(settings):
    parser = argparse.ArgumentParser(prog="offers", description="Compares the offers of the suppliers in one currency.")
    commands = parser.add_subparsers(dest="command", required=True)
    compare_command = commands.add_parser("compare", help="the offers of a request, the cheapest first")
    compare_command.add_argument("request_path", help="CSV with the offers")
    compare_command.add_argument("--in", dest="currency", type=str.upper, default=settings.currency, help="currency of the table")
    compare_command.add_argument("--on", dest="day", type=date.fromisoformat, help="rates of a past day, YYYY-MM-DD")
    rate_command = commands.add_parser("rate", help="one rate")
    rate_command.add_argument("currency", type=str.upper)
    rate_command.add_argument("target_currency", type=str.upper)
    return parser


def print_comparison(settings, compared_offers, currency):
    decimals = settings.decimals
    print(f"{'supplier':<24}{'origin':<18}{currency + '/kg':>10}{'kg':>6}{'total':>12}")
    for compared in compared_offers:
        offer = compared.offer
        print(f"{offer.supplier:<24}{offer.origin:<18}{compared.price:>10.{decimals}f}{offer.kg:>6}{compared.total:>12.{decimals}f}")


def main(arguments=None):
    settings = load_settings()
    options = build_parser(settings).parse_args(arguments)
    try:
        if options.command == "compare":
            compared_offers = compare(settings, read_offers(options.request_path), options.currency, options.day)
            print_comparison(settings, compared_offers, options.currency)
        else:
            print(f"{convert(settings, Decimal(1), options.currency, options.target_currency):.4f}")
    except RatesError as error:
        print(f"offers: {error}", file=sys.stderr)
        return 1
    return 0
