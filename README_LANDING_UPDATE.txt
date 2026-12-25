SMARTRETAILGUARD | LANDING PAGE & SEPARATE SHOP ACCOUNTS
=====================================================

Apply this ZIP over your CURRENT SmartRetailGuard folder. This is an update,
not a separate website. It does not include or replace your .env, installed
Python environment, AI model weights, private footage/evidence or database.

WHAT CHANGED
- Public dark-navy responsive landing page with an original CCTV illustration.
- Sign in and real hosted sign up; existing shop owners can still sign in.
- Separate dashboard, camera registration, preview frames, incident records,
  device token and WebRTC signaling for each hosted shop account.
- Existing shop ID 1 is preserved. A transactional, repeatable schema upgrade
  assigns existing cameras and alerts to shop 1 and adds compound keys so
  different shops can use the same camera ID.
- New accounts have passwords hashed, and email uniqueness is enforced.
- Existing local AI functionality remains single-shop. Hosted users can view
  cameras and import detector reports; AI is not being executed on Railway.
- NEW accounts are not email-verified. Email alert sending is disabled for
  those accounts; dashboard and authorized browser alerts are still available.
  Email verification and password recovery are not part of this update.
- The legacy connector download now includes the current source version from
  the uploaded archive. Modern/Hikvision connector download remains unchanged.

BEFORE DEPLOYING
1. Back up your Supabase database using a trusted database backup/export.
   The migration uses PostgreSQL DDL and requires the same owner-level access
   used by your existing app. It runs automatically on the first startup.
   Do not drop tables or rerun an old schema manually.
2. Keep your Railway HOSTED=1, DATABASE_URL and SECRET_KEY settings. Keep the
   database password private and rotate it if it was previously exposed.
3. Back up your existing source folder (the commands below save the files
   being replaced). Existing browser sessions will require signing in again.

WINDOWS POWERSHELL
cd "$HOME\Downloads\SRG-Windows\SmartRetailGuard"
$backup = "backup_landing_$(Get-Date -Format yyyyMMdd_HHmmss)"
New-Item -ItemType Directory -Path $backup | Out-Null
Copy-Item app.py,rtc_server.py,schema.sql,static -Destination $backup -Recurse
Expand-Archive -Path "$HOME\Downloads\SmartRetailGuard_Landing_Update.zip" -DestinationPath (Get-Location).Path -Force
.\.venv\Scripts\python.exe -m py_compile app.py rtc_server.py tenant_schema.py
if ($LASTEXITCODE -ne 0) { throw "Python syntax check failed. Do not deploy." }
git add app.py rtc_server.py schema.sql tenant_schema.py test_tenant_isolation.py static/app.js static/index.html static/footage.js static/landing.js static/landing.css static/retail-hero.webp README_LANDING_UPDATE.txt
git commit -m "Add landing page and isolated shop accounts"
git push origin main

Railway's GitHub deployment should rebuild automatically if enabled. Check
its logs and /health endpoint before opening the website. Restore the source
from your backup if necessary; after migration, do not run old single-shop
code on the shared database, because it was not designed for multiple shops.
If migration fails, check the Railway log before trying further changes.

AFTER DEPLOYING
1. Open the existing Railway public URL. You should see the landing page.
2. Sign in with your old account and confirm your original shop's camera and
   alert records are still there.
3. Sign out and use Sign up to create a test shop with a different email.
   Its dashboard must start empty. Use a unique token from that new account
   if you later pair a connector with it.
4. Test real camera video at the shop and check local AI/report synchronization
   separately. Network, device compatibility and TURN settings still apply.

TESTS
The supplied regression test can be run in a Python environment containing
the requirements-railway.txt dependencies; it copies only the required code
and uses a temporary fixture database, not your real database.
- Python compilation / Node JavaScript syntax checks.
- Existing rule tests: 7 passed.
- Hosted route policy tested against temporary SQLite: signup, login, original
  records, token rotation, isolated registrations/frames/events/RTC and logout.
- Repeat SQLite migration checked. PostgreSQL live database migration and
  browser rendering could not be tested in this restricted environment.
  Never deploy directly to a production database without a verified backup.
