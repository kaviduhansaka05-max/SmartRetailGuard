SmartRetailGuard | integrated local website with drawer weights
===========================================
Back up your current SmartRetailGuard directory. Stop the running server.
Copy the CONTENTS of this package into that directory and merge the static folder.
Replace matching files. The package contains no .env, database, footage or tokens.
Keep your existing .env, virtual environment and database. Use Start.cmd.
The old Setup_Footage and footage_worker launchers are unused.

The supplied drawer model is included. Keep the original local AI project intact.
The launcher checks its .venv for the AI packages. If usable, the website runs
with that interpreter and installs web packages into .web-runtime in this folder.
Otherwise it uses the website .venv. Internet may be required on first start.
Only use trusted local_ai.json settings because the AI environment runs local code.
For a different machine change the project folder in local_ai.json or set SRG_AI_ROOT.
The website itself never asks for paths. Run Check_Models.cmd after the first setup
to check the model imports without sending any CCTV images. A failed optional
hand-object check does not block drawer or basic shop-floor analysis.

The website installs dependencies once. A working Python with compatible PyTorch
wheels is needed. If the current Python 3.14 cannot install them, use a fresh
Python 3.12 environment in a backup copy. The first model load can take time.
A successful install does not guarantee that all weights are available.

Configuration for the developer
--------------------------------
Use HOSTED=0. Start.cmd serves http://127.0.0.1:8766 by default. Do not expose the
development server or DVR to the public internet. Use one server process. For an
existing Supabase installation keep DATABASE_URL. The screenshot showed DNS
resolution failing. Recheck the exact session pooler host in Supabase and local
DNS. Rotate the previously shared password, update the encoded password in .env
and restart. No new database tables are required. Leaving DATABASE_URL empty
selects a separate local SQLite store with separate credentials and data.
Never share your .env. Keep footage_jobs, private_evidence, camera_analysis.json,
store.db and all model files out of public source control.

See models/README.txt and third_party/README.txt. No detector or interpreter paths
are requested from operators. Without custom weights the app can only analyse
the cues supported by available models. Built-in shop-floor cues and pose-based
cashier movement use standard YOLO models. An absent detection is inconclusive.

Operation
---------
1. Sign in. In Settings turn on notifications, save and enable browser alerts.
   Keep a dashboard tab open. Optional SMTP over SSL uses SMTP_HOST, SMTP_PORT,
   SMTP_USER and SMTP_PASSWORD. Email goes to the configured store email address.
   No mobile push service, SMS or email attachments are configured.
2. Dashboard > Add footage. Choose Shop floor, Cashier or Both and a video up
   to 512 MiB. Upload & preview. For cashier or both, mark the staff/register
   and customer queue boxes. Run analysis. Alerts appear during processing.
   The result includes a JSON summary and annotated MP4. An uploaded clip
   creates real review records with an Upload prefix. Use a test store for demos.
3. For live use, download the updated Hikvision or Legacy connector from
   Settings > Connect camera. Extract it separately from the website and run
   its Start.cmd on the same computer. An old download sends only about one
   JPEG per second. The new one targets up to eight. Confirm a working feed
   inside the connector before sharing. Legacy viewer users should maximise
   one camera tile. Select Share selected camera, the website address, the
   matching unique camera ID and the device token. Keep the connector running.
   This patch cannot resolve DVR login failures. Replacing a token invalidates
   every old connector token.
4. Once shared, each camera automatically starts shop-floor analysis. Use
   Camera analysis below its preview to assign Cashier or Both, draw two
   boxes and save. Pause is available there. A camera being online only
   confirms frame delivery. Check the processed frame count and warnings.
   On slower hardware, use one feed first. Processing is serialised across
   sources, with separate trackers. Live frames may be dropped under load.
5. Open Alerts & incidents to inspect a snapshot and review or dismiss a cue.
   Stored screenshots and uploads remain local until you delete them. Set a
   retention period and remove unneeded files with the server stopped.
   Keep access limited to authorised staff. Human review is essential.

Tests: run .venv\\Scripts\\python.exe test_rules.py for the seven rule checks.
Real camera, model, Windows, SMTP and Supabase testing is still required.
