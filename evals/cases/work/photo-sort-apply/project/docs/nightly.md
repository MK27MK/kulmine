# Nightly filing on the server

The cameras of studio 2 upload into `/srv/photos/inbox`. The server files them at night, when nobody works on them.

With the script, which also writes a log:

```
30 2 * * * /srv/photosort/scripts/nightly.sh /srv/photos/inbox /srv/photos/archive
```

Without the script, for the small server of studio 1:

```
30 2 * * * cd /srv/photosort && python3 -m photosort sort /srv/photos/inbox /srv/photos/archive
```

Look at the inbox in the morning: what is still there has no day we can read.
