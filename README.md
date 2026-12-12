# IEEE Student Branch Management System

A Flask web app for running an IEEE student branch: role-based logins (President, Vice President, General Secretary, Treasurer), event records, documentation uploads, nominations, WIE page and PDF report generation. Built for the IEEE NUTECH Student Branch.

**Live demo:** https://talhafaisal92.pythonanywhere.com

## Run it locally

```
pip install -r requirements.txt
python app.py
```

On first run the database is created and four role accounts are seeded (president, vp, gs, treasurer). Their starting password comes from the `SEED_PASSWORD` environment variable — set it before first run, and change passwords from inside the app afterwards.

## Deploy

The app is ready for Render/Railway/Heroku-style platforms: `Procfile` runs gunicorn, `runtime.txt` pins Python. Set `SECRET_KEY` and `DATABASE_URL` in the platform's environment variables; without them it falls back to a local SQLite database.

## Author

Muhammad Talha — Former Vice Chair, IEEE NUTECH Student Branch (2025).
