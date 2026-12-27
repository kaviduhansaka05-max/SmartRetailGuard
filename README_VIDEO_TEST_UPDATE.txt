SMARTRETAILGUARD: RECORDED VIDEO TESTING
========================================
This update is an overlay for SmartRetailGuard_Video_Test_Source.zip.
It adds a hosted dashboard button and a separate local browser test runner.
It does not replace your CCTV connector, live AI models, database records,
or mobile push subscription settings.

INSTALL (PowerShell)
--------------------
Stop any existing video test runner. Keep your .env and models unchanged.
Download SmartRetailGuard_Video_Test_Update.zip into Downloads.

cd "$HOME\Downloads\SRG-Windows\SmartRetailGuard"
$backup = "backup_video_test_$(Get-Date -Format yyyyMMdd_HHmmss)"
New-Item -ItemType Directory -Path $backup | Out-Null
Copy-Item app.py,static,test_tenant_isolation.py,test_service_worker.js -Destination $backup -Recurse
Expand-Archive -Path "$HOME\Downloads\SmartRetailGuard_Video_Test_Update.zip" -DestinationPath (Get-Location).Path -Force

Your earlier git output includes a file beginning "tallation and mobile Web Push notifications".
It contains old terminal output; don't stage it. If already staged, remove it
from Git's index (this does NOT delete your local file):

Get-ChildItem -File -Filter "tallation and mobile Web Push notifications*" | ForEach-Object { git rm --cached -- $_.Name }

Stage only this update's files:
git add app.py video_tests.py video_test_runner.py video_metrics.py Start_Video_Test.cmd static/app.js static/index.html static/sw.js static/video-tests.js static/video-tests.css static/video-test-local.html static/video-test-local.js test_video_tests.py test_video_runner.py test_tenant_isolation.py test_service_worker.js README_VIDEO_TEST_UPDATE.txt
git diff --cached --name-only
git commit -m "Add isolated recorded video AI tests and test notifications"
git push origin main

Do not commit credentials, footage or models. Back up Supabase before deploying.
Railway automatically creates two new isolated test tables at startup.
No new cloud variables are required; keep the existing VAPID keys.

RUN A VIDEO TEST
----------------
1. Wait for the Railway deployment to be active. Open the hosted HTTPS
   website on your Windows laptop and sign in.
2. In File Explorer, open the SmartRetailGuard project folder and
   double-click Start_Video_Test.cmd. The terminal should show the tester
   is ready on http://127.0.0.1:8767. Leave this window running.
   The launcher selects the existing AI environment from local_ai.json
   when available. If Flask/Waitress are missing, it installs only the
   local web runtime to .web-runtime. Model dependencies and weights must
   already exist in the original detector environment. If missing, run
   Check_Models.cmd / check local_ai.json and your original AI installation.
3. Click Upload video for testing on the hosted dashboard or Analytics
   page. Click Open local video tester. This launches a localhost page
   with a limited, one-run ticket for your signed-in account.
4. Select the analysis module and choose a local recording. For theft-risk
   detection only, no zones are needed. For cashier, draw cashier and
   queue rectangles. For analytics, draw entrance, shelf and queue
   rectangles, choose the direction that means "entering" the shop.
   For shop analytics only, no theft/cashier alerts are generated.
   For a combined test, select Both detectors + Include shop analytics.
   Use H.264 MP4 for browser preview, up to 512 MiB. The preview always
   uses the original video's coordinate system; choose a clear frame.
5. Confirm sharing test results with the stated HTTPS site and click
   Start analysis. No actual video or snapshot is uploaded to Railway.
6. Keep the laptop runner open; view results in Video tests from either
   the laptop or phone. Any actual shop-floor/cashier review cue triggers
   the existing Web Push system using "TEST" in the notification title.
   Enable mobile notifications and the matching preference on your phone;
   enable "Notify me about new alerts" in the hosted account.
   No detection = no incident notification. Use Settings > Send test
   notification on the phone to check its subscription independently.
7. Lock the phone after starting analysis, without signing out. The
   cloud sends push messages asynchronously. Actual receipt depends on
   internet, permission, system settings and the existing push config.
   Tap the notification to open Video tests.

DETAILS / LIMITATIONS
---------------------
- Test results are separate from live events, charts, reports and counts.
- Existing recorded-footage analysis was preserved; this is a separate
  hosted-dashboard testing path. No model thresholds were changed.
- Original video stays on the computer. The runner deletes its temporary
  copy on completion or handled failure. Abrupt process termination can
  leave an OS temporary directory; original video remains untouched.
- This new path does not upload evidence images or provide annotated
  video output. Use the original file and reported video timestamp for
  human review. AI cues are not evidence of guilt.
- Analytics use the existing YOLO person model and ByteTrack, plus
  newly implemented test-only counting/zone calculations. Crossing
  counts are approximate, not unique customers. Net flow is not actual
  occupancy; initial occupancy is unknown. Zone counts are based on
  tracked bottom-center positions, not guaranteed customer identity.
- A test can run for 24 hours, one test at a time per local runner, up to
  20 sessions/day/account and 1,000 recorded review cues per run.
  Push dispatch uses existing device queue limits and preferences.
  A cloud/network interruption stops analysis; start a fresh test.
  Incomplete cloud sessions can be cancelled from Video tests.
- Local GPU performance and accuracy depend on your own models and video.
  The source bundle includes no trained weights or real footage, so
  actual local inference and phone delivery remain unverified.
- Test history is retained in Supabase; not mixed with your existing
  operational statistics.

VERIFICATION
------------
Python and JavaScript syntax checks, SQLite backend regression:
tenant isolation, scoped tokens, duplicate suppression, test-only push
queue, separate live records, cancellation, simple tracking metrics.
Mock local runner test, service worker deep links, existing tenant,
push and behaviour rules passed. PostgreSQL deployment, the real AI
environment, and end-to-end phone notification are field tests still
to be performed.
