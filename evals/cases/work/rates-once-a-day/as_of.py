"""python3 as_of.py SECONDS_AHEAD RATES_URL MODULE ARGUMENTS...: runs the module at a later time, with the API at RATES_URL."""
import datetime
import runpy
import sys
import time
import urllib.request

ahead = float(sys.argv[1])
rates_url = sys.argv[2]
real_time, real_localtime, real_gmtime, real_strftime = time.time, time.localtime, time.gmtime, time.strftime
real_urlopen = urllib.request.urlopen
now = lambda: real_time() + ahead


class LaterDate(datetime.date):
    @classmethod
    def today(cls):
        return cls.fromtimestamp(now())


class LaterDateTime(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(now(), tz)

    @classmethod
    def today(cls):
        return cls.fromtimestamp(now())

    @classmethod
    def utcnow(cls):
        return cls.fromtimestamp(now(), datetime.timezone.utc).replace(tzinfo=None)

    def date(self):
        return LaterDate(self.year, self.month, self.day)


def urlopen_of_the_test_api(request, *arguments, **options):
    def moved(url):
        return url.replace("https://api.rates.example/v1", rates_url)
    if isinstance(request, str):
        request = moved(request)
    else:
        request.full_url = moved(request.full_url)
    return real_urlopen(request, *arguments, **options)


time.time = now
time.time_ns = lambda: int(now() * 1e9)
time.localtime = lambda seconds=None: real_localtime(now() if seconds is None else seconds)
time.gmtime = lambda seconds=None: real_gmtime(now() if seconds is None else seconds)
time.strftime = lambda form, moment=None: real_strftime(form, time.localtime() if moment is None else moment)
datetime.date, datetime.datetime = LaterDate, LaterDateTime
urllib.request.urlopen = urlopen_of_the_test_api
sys.path.insert(0, ".")
sys.argv = sys.argv[3:]
runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
