Website-sharing diagnostics patch for the working V4 Universal Connector
Close the connector. Extract Connector.py and cloud_share.py into the existing
V4 folder (replace the two files only). Keep the native folder, working SDK,
.venv, requirements and all other files. Start.cmd as before.
Connect cameras, choose existing camera IDs when you want to retain the shop's
settings, then paste the correct device token and click Share enabled cameras.
A registration failure now persists in the Website column and displays a
specific message. Copy discovery report includes website status and frame counts,
never passwords or tokens. No runtime API authentication changes; no footage is
sent until you confirm sharing. There is no new dependency.
Do not replace a store device token unless lost/stale; replacing it revokes
the old token for all connected devices for that store.
