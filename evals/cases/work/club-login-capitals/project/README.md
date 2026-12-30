# clubhouse

Members' area of the Lake Rowing Club: accounts, boats shared by crews, guest invitations and the monthly newsletter.

Python 3.11+, SQLite, standard library only.

```
python -m clubhouse init                         creates data/club.db
python -m clubhouse import data/members-2026.csv adds the members of the season, updates the known ones
python -m clubhouse newsletter-recipients        addresses for the next issue
python -m clubhouse serve                        http://localhost:8080
python -m unittest                               tests
```

The federation sends us the members' list each January. We import it as it is.
