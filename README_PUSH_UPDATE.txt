SMARTRETAILGUARD — MOBILE INSTALLATION AND WEB PUSH UPDATE
========================================================

This is an overlay for the exact SmartRetailGuard_Push_Update_Source.zip
provided by the project owner. It keeps the existing landing page, account
system, CCTV connector, WebRTC, incident dashboard and detector modules.
It is an installable web application (PWA), not a native Android APK/IPA.

1. BACK UP AND INSTALL (Windows PowerShell)
   Stop any local SmartRetailGuard website or ReportSync process first.
   Download the update ZIP to Downloads. Run:

   cd "$HOME\Downloads\SRG-Windows\SmartRetailGuard"
   $backup = "backup_push_$(Get-Date -Format yyyyMMdd_HHmmss)"
   New-Item -ItemType Directory -Path $backup | Out-Null
   Copy-Item app.py,ReportSync.py,requirements-railway.txt,test_tenant_isolation.py,static -Destination $backup -Recurse
   Expand-Archive -Path "$HOME\Downloads\SmartRetailGuard_Push_Update.zip" -DestinationPath (Get-Location).Path -Force
   .\.venv\Scripts\python.exe -m py_compile app.py push_notifications.py generate_push_keys.py ReportSync.py

   Do not delete .env, models, local_ai.json or any existing data.
   If your project location is different, change the first path.

2. CREATE WEB PUSH KEYS ONCE
   Run:
   .\.venv\Scripts\python.exe generate_push_keys.py

   If cryptography is missing:
   .\.venv\Scripts\python.exe -m pip install cryptography
   .\.venv\Scripts\python.exe generate_push_keys.py

   Enter your contact email when prompted.
   Open Railway > SmartRetailGuard service > Variables.
   Add the two values printed by the generator, individually:
       VAPID_PRIVATE_KEY
       VAPID_SUBJECT
   Do not overwrite your existing Railway variables. Keep these values
   private; do not send the key in chat or commit it to GitHub.
   Keep the same private key across deployments. Changing it requires
   re-subscribing devices. The browser receives only its public key.

3. DEPLOY
   Back up the Supabase database before the first deployment. The app
   automatically adds two new tables for push devices and delivery jobs.
   It uses existing database authentication; no manual SQL is needed.
   In the project folder:

   git add app.py ReportSync.py push_notifications.py generate_push_keys.py requirements-railway.txt test_tenant_isolation.py test_push_notifications.py test_service_worker.js static/index.html static/app.js static/landing.js static/manifest.webmanifest static/sw.js static/mobile-push.js static/mobile-push.css static/app-icon-192.png static/app-icon-512.png static/app-icon-maskable.png static/apple-touch-icon.png README_PUSH_UPDATE.txt
   git diff --cached --name-only
   git commit -m "Add mobile PWA and Web Push notifications"
   git push origin main

   Verify the changed-files list before committing. Never commit .env,
   VAPID secrets or footage. Wait for Railway to deploy successfully
   (or deploy the new GitHub commit from Railway). Open your existing
   public HTTPS Railway URL. No new hosting service is required.

4. INSTALL AND TEST ON A PHONE
   Android: open the public HTTPS site in Chrome. Tap Install on phone
   on the landing page, or Chrome menu > Install app/Add to Home screen.
   iPhone/iPad: Safari > Share > Add to Home Screen (iOS/iPadOS 16.4+).
   Open the installed home-screen icon and sign in to your existing account.
   In Settings > Mobile notifications, select Enable on this device and
   allow notifications. Choose your alert types and save preferences.
   Enable Notify me about new alerts in Store & notifications for actual
   incident alerts. Press Send test notification and lock the screen.
   A test is independent of CCTV and does not create a fake incident.
   It may take a few seconds; test rate limit is 20 seconds per device.
   Provider acceptance is not proof the phone displayed a notification;
   confirm the actual pop-up or notification tray yourself.
   Do not sign out during testing: signing out disables that subscription.
   Do not force-stop the browser or block its background notifications.
   If no notification arrives, check Internet, phone/browser notification
   permissions, battery restrictions and Focus/Do Not Disturb.

5. WHAT AUTOMATIC ALERTS DO
   Newly inserted shop-floor or cashier review incidents enqueue encrypted
   notifications for that store's subscribed devices. Repeated imports
   of the same event do not enqueue duplicates. Bulk reports are grouped.
   The cloud-side worker sends them independently of the open web page.
   Camera feed interruption is checked after 60 seconds without new relay
   frames, only for feeds seen during the current server run, once per
   outage. Restarting the service clears this detection baseline.
   A notification opens the relevant signed-in dashboard area. On the
   lock screen we display general review cues, not CCTV images, customer
   information or accusations. This is not proof of theft.
   Delivery is best effort: 10-minute queue TTL, limited retries and
   device queue cap. The dashboard retains the actual incident records.
   Existing mobile notifications are revoked for the current device when
   a user disables them, signs out, or successfully switches accounts.

6. DETECTORS AND CAMERA CONNECTION
   The existing Railway service does not run the local AI detector models.
   Real push alerts depend on the AI producing events that reach the
   hosted database: either the existing ReportSync event upload path
   (use your shop's trusted HTTPS hostname and device token) or a local
   SmartRetailGuard instance writing events to the same Supabase database.
   A local SQLite-only event will not automatically reach Railway;
   use the report sync path for events produced as report files.
   This update includes a repair to ReportSync's existing HTTP uploader.
   Apply the same update on the shop PC where applicable; do not place
   VAPID keys on that computer. The live camera and AI systems are otherwise
   unchanged. If detectors are still failing, mobile notifications cannot
   fix inference or generate genuine events on their own.

7. VERIFICATION
   Tested locally with isolated temporary SQLite stores and a simulated
   hosted configuration: account isolation, device subscription lifecycle,
   deduplication, test rate limit, preferences, offline detection,
   retry and expired endpoint removal. A real encrypted Web Push request
   was generated and inspected using a mocked provider transport.
   Service worker behavior tested with a simulated JavaScript runtime.
   Existing tenant-isolation and scoring tests passed.
   Actual production Supabase migration, Railway deployment and Android/
   iPhone receipt remain to be verified by the owner.
   To rerun tests in a suitable development environment:
      python -m pip install -r requirements-railway.txt
      python test_push_notifications.py
      python test_tenant_isolation.py
      python test_rules.py
      node test_service_worker.js
