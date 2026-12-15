# Azure demo (fictional data, open to the public)

No real users, no real resume, no API keys. The startup script turns on demo mode:
file upload is off, real job fetch is off, and every page says it is a demo.

1. Open Azure Cloud Shell (portal, top bar).
2. `git clone https://github.com/virwang/AutoJob.git && cd AutoJob`
3. `az webapp up --name jobmatch-YOURNAME --runtime PYTHON:3.12 --sku F1`
4. Portal > the web app > Environment variables:
   `DB_PATH` = `/home/data/jobmatch.db`, `COOKIE_SECURE` = `1`,
   `SECRET_KEY` = output of `openssl rand -hex 32` (the site will not start without it)
5. Configuration > Startup command: `sh deploy/azure_demo.sh`
6. Turn on **HTTPS Only**.
7. Open the site, register with a made-up email, take screenshots.

## Backup emails (optional)
Add these app settings: `SMTP_HOST`, `SMTP_PORT` (587 or 465), `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, and `SITE_URL` (the site's https address).
Without them no email is sent. Saved resumes are encrypted with `SECRET_KEY`, so changing that key makes them unreadable.

## Closed beta with real resumes
Add two app settings: `INVITE_CODE` (a long random phrase, shared only with testers) and `ALLOW_UPLOAD` = `1`.
Without an invite code, a server that allows upload refuses new sign-ups. One-click demo accounts cannot upload.
Demo mode still applies: jobs are fictional and accounts are removed after about a day.

On F1 the site stops for the day if it uses up its free quota.
Demo accounts older than a day are removed when someone opens the register page.
Check that the plan says **F1 (Free)**. Delete the resource group when you are done.
