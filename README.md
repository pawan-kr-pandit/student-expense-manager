# Student Expense Manager

A local budgeting app for students, built with Python, Flask, SQLite and Chart.js. Track income, spending and monthly budgets in Indian rupees.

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

Install Python 3.10 or newer and Git. Open PowerShell and run the following commands.

```powershell
git clone https://github.com/pawan-kr-pandit/student-expense-manager.git
cd student-expense-manager
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

If you downloaded a ZIP, extract it and open PowerShell in the folder containing `app.py` and `requirements.txt`. Start at the third command.

Open [the dashboard](http://127.0.0.1:5000/) in your browser. Press Ctrl+C to stop the server. To restart later, open the same folder and run only the last command. Virtual environment activation is optional.

Chart.js loads from a CDN, so the chart requires internet access unless cached. SQLite creates `expenses.db` in the working directory on the first request.

## Project files

| File | Purpose |
| --- | --- |
| [app.py](app.py) | Flask routes, input validation, database tables and CSV export |
| [templates/base.html](templates/base.html) | Shared page layout and chart dependency |
| [templates/index.html](templates/index.html) | Dashboard, forms and chart configuration |
| [static/style.css](static/style.css) | Dashboard styles |
| [requirements.txt](requirements.txt) | Python dependency |
| [test_app.py](test_app.py) | Automated tests using a temporary SQLite database |

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The tests cover monthly totals, budget calculations, month filtering, the eight-entry display limit, CSV export, deletion and invalid amounts.

## Data and limitations

This is a single-user learning project for local use. It has no login or CSRF protection. Keep the server on your own computer. Keep database files and CSV exports private. Back up the database before moving the project or replacing local files.

## Author

[Pawan Kr. Pandit](https://github.com/pawan-kr-pandit) · [License](LICENSE)
