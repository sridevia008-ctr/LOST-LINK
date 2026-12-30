# LOST LINK – Smart College Lost and Found Platform

A beginner-friendly college Lost and Found website built with **Python, Flask, SQLite, HTML, CSS and JavaScript**. Flask serves both the frontend and backend, so you do not need a separate frontend server.

## Features

- Student, faculty and staff registration; secure password hashing and login/logout.
- Role-protected administrator dashboard.
- Lost and found reports with optional image uploads.
- Browse, search and filter reports.
- Smart possible-match suggestions based on category, colour, location, date and shared description/name words.
- Ownership claims with finder/admin approval or rejection.
- In-app notifications for possible matches and claim decisions.
- Complaint submission and administrator status management.
- Responsive navy-blue and light-blue interface.
- SQLite database is created automatically on first run.

## Requirements

- Windows 10/11
- Python 3.10 or newer (Python 3.11 or 3.12 recommended)
- Visual Studio Code
- Internet connection only for the first installation of Flask packages. The site itself runs locally.

## Run in VS Code (easy method)

1. Extract `LOST_LINK.zip`.
2. Open VS Code.
3. Choose **File → Open Folder** and select the extracted `LOST_LINK` folder.
4. Install Python 3.10+ if it is not already installed. During installation, tick **Add Python to PATH**.
5. Double-click `run.bat` in File Explorer, or run it from the VS Code terminal:

   ```bat
   run.bat
   ```

6. Wait for the message that the server is running.
7. Open your browser at **http://127.0.0.1:5000**.
8. Keep the terminal open while demonstrating the website. Press `CTRL+C` to stop it.

The first run creates `.venv`, installs packages, and creates `lost_link.db` automatically.

## Manual setup (if you prefer the VS Code terminal)

Open Terminal → New Terminal in VS Code and run these commands from the project folder:

```bat
py -3 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

If `py` is not recognised, use `python` instead.

Then open **http://127.0.0.1:5000**.

## Administrator demo account

A default administrator is created automatically:

- Email: `admin@lostlink.local`
- Password: `Admin@12345`

Use this account only for a local classroom demonstration. Change the credentials before any real deployment. You can set custom values before the first run using environment variables `LOST_LINK_ADMIN_EMAIL` and `LOST_LINK_ADMIN_PASSWORD`. The default admin is only inserted if that email does not already exist in the database.

## Suggested viva demonstration

1. Open the home page and explain the purpose of LOST LINK.
2. Register a Student account and log in.
3. Submit a Lost Item report.
4. Register another account and submit a Found Item report with similar details.
5. Show the possible-match notification and matching suggestions.
6. Log in as the first account and submit an ownership claim on the found item.
7. Log in as the finder (or admin) and approve/reject the claim.
8. Open the dashboard and show notifications and report status.
9. Submit a complaint, then log in as admin to update its status.
10. Show that normal users cannot open the admin dashboard.

## Database and uploaded images

- SQLite database: `lost_link.db` (created in the project root).
- Uploaded item photos: `static/uploads/`.
- To reset the demo data, stop the server and delete `lost_link.db`. It will be recreated on the next run. This deletes all local accounts and reports.
- Do not delete the `static/uploads` folder while you still need uploaded pictures.

## Important project notes

- Match percentages are suggestions based on text and report details; they are not proof that a claimant owns an item.
- Found-item reporters should avoid publishing unique identifying details. Claimants should provide those details privately for verification.
- Contact details are shown only on the report detail page in this demonstration build. Avoid using real personal phone numbers in a public deployment.
- This is a local academic demonstration project, not a fully audited production service. Before public deployment, configure a strong secret key, HTTPS, rate limiting, email verification, backups, stricter moderation and a privacy policy. Do not use the built-in development server as a production server.
- There is no MongoDB, paid database, paid API or external database account requirement.

## Troubleshooting

**`python` or `py` is not recognised:** Install Python from python.org and tick “Add Python to PATH”, then restart VS Code.

**Port 5000 is already in use:** Close the other local Flask app, or change `port=5000` at the bottom of `app.py` and use the new address in your browser.

**PowerShell does not allow activation:** Use the `run.bat` file, or switch the VS Code terminal profile to Command Prompt. You can also run `.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.venv\Scripts\python.exe app.py` without activating the environment.

**Image upload rejected:** Use PNG, JPG, JPEG, WEBP or GIF and keep the image below 5 MB.
