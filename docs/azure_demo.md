# Azure demo (fictional data, open to the public)

No real users, no real resume, no API keys. The startup script turns on demo mode:
file upload is off, real job fetch is off, and every page says it is a demo.

1. Open Azure Cloud Shell (portal, top bar).
2. `git clone -b demo https://github.com/virwang-web/job_apply.git && cd job_apply`
3. `az webapp up --name jobmatch-YOURNAME --runtime PYTHON:3.12 --sku F1`
4. Portal > the web app > Environment variables:
   `DB_PATH` = `/home/data/jobmatch.db`, `COOKIE_SECURE` = `1`
5. Configuration > Startup command: `sh deploy/azure_demo.sh`
6. Turn on **HTTPS Only**.
7. Open the site, register with a made-up email, take screenshots.

On F1 the site stops for the day if it uses up its free quota.
Demo accounts older than a day are removed when someone opens the register page.
Check that the plan says **F1 (Free)**. Delete the resource group when you are done.
