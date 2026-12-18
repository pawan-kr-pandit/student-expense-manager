# Student Expense Manager

A multi-user budgeting app built with Flask, SQLAlchemy and Chart.js. Use SQLite locally or PostgreSQL on Render. Track income, spending and monthly budgets in Indian rupees.

![Monthly dashboard with fictional student transactions](preview.jpg)

## How it works

Choose a month, set a spending budget and record income or expenses. The dashboard keeps two numbers separate.

| Example | Calculation | Result |
| --- | --- | --- |
| Remaining balance | ₹1,000 income − ₹250 spent | ₹750 |
| Budget left | ₹600 budget − ₹250 spent | ₹350 |

- Add dated transactions with a category and optional notes.
- Review expenses by category in a doughnut chart.
- View the eight most recent transactions for a month and delete incorrect entries.
- Export the entire selected month as a CSV file, including older transactions.

## Run on Windows 11

Install Python 3.11 or newer and Git. Open PowerShell and run these commands. If you already have a clean clone, open its folder and run `git pull --ff-only` instead of cloning again.

```powershell
git clone https://github.com/pawan-kr-pandit/student-expense-manager.git
cd student-expense-manager
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [localhost](http://127.0.0.1:5000), select **Create an account** and use a password of at least 10 characters. To restart later, run the last command from the folder containing `app.py`. Gunicorn runs on the Linux host. Windows uses Flask for local development.

## Deploy on Render with Neon PostgreSQL

1. Create a project in the [Neon console](https://console.neon.tech/). Open **Connect** and copy the PostgreSQL connection string including the SSL settings. Keep this password-bearing URL private.
2. Open the [Render dashboard](https://dashboard.render.com/) and select **New → Blueprint**. Connect this GitHub repository and choose the main branch. Render reads [render.yaml](render.yaml).
3. Paste the connection string into **DATABASE_URL**. Review the free web service and apply the blueprint. Render generates the session secret. The start command creates missing tables before launching Gunicorn.
4. Open the assigned HTTPS URL, create an account and add a sample expense. Sign in on another device with the same account to see it. A second account starts empty.

For a manually configured Render **Web Service**, select Python 3 and leave Root Directory blank. Use the following commands and set all three environment variables below.

```sh
# Build
pip install -r requirements.txt
# Start
python -m flask --app app init-db && gunicorn --no-control-socket --bind 0.0.0.0:$PORT app:app
```

| Variable | Development | Production |
| --- | --- | --- |
| APP_ENV | development | production |
| DATABASE_URL | Blank uses instance/accounts.db | PostgreSQL URL with SSL from Neon |
| SECRET_KEY | Blank generates a new key each restart | Stable random secret of at least 32 characters |

For local overrides copy [.env.example](.env.example) to `.env`. Never commit that file. To generate a key use `py -c "import secrets; print(secrets.token_hex(32))"`. Production requires HTTPS and refuses to start without PostgreSQL and a secret. Free services can sleep and have usage limits. See [Render](https://render.com/docs/free) and [Neon](https://neon.com/pricing).

## Bring over an older expenses.db

The original local database has no account information. Back it up first. The app leaves it untouched and starts with empty accounts. To copy all old transactions and budgets to one account you own, create an empty account on the target database. Stop the local server. For a hosted target, temporarily set DATABASE_URL in your local .env to the same Neon connection string as Render. Otherwise leave it blank for local SQLite.

```powershell
.\.venv\Scripts\python.exe -m flask --app app import-legacy .\expenses.db
```

Enter the destination email and password when prompted. The import reads the source in read-only mode and refuses nonempty accounts. Verify monthly totals before removing any backup. Remove the hosted URL from your local .env after importing. Never upload a database, CSV or secret to GitHub.

## Account privacy and tests

Passwords are hashed with Werkzeug. Forms use CSRF tokens. Queries scope records to the signed-in user, including deletion, budget updates and CSV downloads. This student project has open registration. It does not offer email verification, password recovery or login rate limiting. Add these controls before wider public use.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Tests use temporary SQLite files by default. Set TEST_DATABASE_URL to a dedicated PostgreSQL test database with schema creation rights to run the same suite there. Each test creates and removes an isolated schema.

## Author

[Pawan Kr. Pandit](https://github.com/pawan-kr-pandit) · [License](LICENSE)

## Install on your phone

Open the deployed HTTPS site online first. Tap **Install App** to use the browser prompt or see manual steps. In iPhone Safari, use **Share → Add to Home Screen**. Launch from the new icon and sign in with the same account.

Supporting browsers build the launch screen from the wallet icon and green manifest background. Installation and splash appearance vary by platform. After the service worker activates, offline navigation shows a connection message. Account data, exports and submissions are never stored in the worker cache. Reconnect and verify the dashboard before repeating an interrupted submission.
