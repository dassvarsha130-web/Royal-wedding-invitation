# Royal Wedding Invitation — upgraded files

This folder contains the upgraded royal wedding invitation site, with the opening sequence inspired by the supplied reference video:

- `server.py` — Python backend, SQLite storage, secure admin sessions, draft/publish APIs, and RSVP storage.
- `index.html` — traditional haveli-style wooden double-door opening animation with a Ganesh-inspired emblem; the doors open first and the **OPEN INVITATION** button appears only after the animation. The guest invitation then shows the royal maroon-and-gold design, countdown, celebration cards, Google Maps previews/directions, photo gallery, background music control, WhatsApp sharing, copy-link control, and RSVP form.
- `admin.html` — admin dashboard to edit the couple details, wedding date, event schedule, venues, map links, dress codes, photos, preview/publish, and review/delete RSVPs.

## Run locally

Requires Python 3.8+ and no third-party Python packages.

### macOS / Linux

```bash
cd royal_wedding_upgrade
export ADMIN_USER="your-admin-username"
export ADMIN_PASS="use-a-long-unique-password"
python server.py
```

### Windows PowerShell

```powershell
cd royal_wedding_upgrade
$env:ADMIN_USER = "your-admin-username"
$env:ADMIN_PASS = "use-a-long-unique-password"
python server.py
```

Open:

- Guest invitation: `http://localhost:8000/`
- Admin dashboard: `http://localhost:8000/admin`

Sign in with the username and password you configured. Edit the details, choose **Save draft**, use **Preview**, then choose **Publish invitation** when ready.

## Deployment notes

- Set `ADMIN_USER` and `ADMIN_PASS` as private environment variables in your hosting provider. Use a unique password of at least 12 characters.
- Serve the site over HTTPS. Set `SECURE_COOKIES=1` when HTTPS is enabled.
- If hosted behind a trusted reverse proxy that sets `X-Forwarded-For`, set `TRUST_PROXY=1`. Do not enable this unless your hosting proxy controls that header.
- Use a persistent disk/volume for the SQLite database. Set `DB_PATH` to a path on that persistent volume. Without persistent storage, RSVP submissions and invitation edits may be lost on redeploy/restart depending on the host.
- The built-in music is generated in the browser. If you use a custom music URL, use an HTTPS MP3 that you have permission to use.
- Add each event's venue and full address in the admin dashboard. The invitation generates a Google Maps preview and directions link from those details. You can paste a specific Google Maps link if needed.
- Test the public page, preview, RSVP form, map directions, and music on a phone before sharing the invitation link.

## RSVP privacy

RSVPs are stored in the site's SQLite database and are visible to anyone with access to the admin dashboard. Collect only details you need. The optional contact field and note are not required.

## Checks performed

- Python syntax compilation passed.
- JavaScript syntax checks passed for both HTML pages.
- The updated HTML pages passed JavaScript syntax checks.

This package has not been deployed to a public hosting provider. Hosting configuration and a live public URL still need to be set up.

## Details prefilled from the reference video

- Couple names: Chanchal & Daman
- Wedding date: Monday, 25 January 2027
- Time: 8:00 AM
- Readable location text: Sikanderpur, near Civil Hindon Airport, Bhopura, Sahibabad

The video does not make a separate venue name or the rest of the address reliably readable, so those fields are intentionally left blank/not guessed. You can complete them in the admin dashboard whenever you have the details. The sample location is placed in the address field for the wedding event.
