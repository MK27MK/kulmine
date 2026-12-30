import csv, datetime, random, sys
random.seed(7)
folder = sys.argv[1]
tickers = [f"{a}{b}" for a in "ABCDE" for b in "XYZW"]
days, day = [], datetime.date(2021, 1, 4)
while day <= datetime.date(2025, 12, 31):
    if day.weekday() < 5:
        days.append(day)
    day += datetime.timedelta(1)
with open(f"{folder}/prices.csv", "w", newline="") as file:
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow(["date", "ticker", "adj_close"])
    for ticker in tickers:
        price = random.uniform(20, 200)
        for date in days:
            price *= 1 + random.gauss(0.0003, 0.018)
            writer.writerow([date, ticker, round(price, 2)])
with open(f"{folder}/fundamentals.csv", "w", newline="") as file:
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow(["ticker", "period_end", "published", "eps"])
    for ticker in tickers:
        for year in range(2020, 2026):
            for month, last in ((3, 31), (6, 30), (9, 30), (12, 31)):
                end = datetime.date(year, month, last)
                writer.writerow([ticker, end, end + datetime.timedelta(random.randint(30, 75)), round(random.gauss(1.2, 0.9), 2)])
with open(f"{folder}/universe.csv", "w", newline="") as file:
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow(["ticker"])
    writer.writerows([[ticker] for ticker in tickers])
