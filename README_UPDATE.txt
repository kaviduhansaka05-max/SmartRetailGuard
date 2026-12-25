SMARTRETAILGUARD — SMOOTH LIVE v2

Stop the previous connector and website. Back up and replace only:
    app.py
    monitoring.py
    vision.py
    static/app.js
Restart Start.cmd from the project folder. Refresh Ctrl+F5.
For legacy DVRs, download a fresh legacy connector from the updated website.
Extract it into a NEW folder and run Start.cmd. Its title contains "Smooth live v2".
Keep NetViewer displaying the approved grid and start sharing as before.
Do not reuse the old connector when testing speed; it sends individual uploads.
Existing stored cameras, tokens, database, models, evidence and settings remain.
Hikvision connector download remains unchanged and works with the new preview.

How it works:
- Connector aims for up to 13.3 capture cycles/s, sending one fresh JPEG batch
  instead of one HTTP connection per camera per frame. Real capture time matters.
- Browser polls visible cameras at up to 12.5 times/s, with one in-flight request.
  New frames are sent only when changed. Live badges show measured display update
  rate, distinct from AI inference rate. Raw preview does not wait for AI.
- AI analysis and marked evidence remain available through existing controls.
  The smooth preview deliberately displays raw video, not stale annotated frames.
- New/unconfigured cameras remain paused for AI until the owner selects a mode.
  Existing explicit analysis settings are retained.
- Black channel check ignores borders and timestamps, but very dark scenes can
  still be misclassified. Verify the local preview before sharing.
- Legacy source remains a crop of a screen-rendered DVR grid. Maximum attainable
  quality/FPS depends on NetViewer, Windows capture, network and hardware.
  Native 25–30 FPS is not guaranteed. If both the connector and browser show low
  FPS, a native vendor SDK or RTSP/ONVIF stream is the better long-term route.

Tests: Python/JS syntax, exact embedded connector archive verification, actual
supplied grid sample CH01 black/CH02–08 active, persistent batch HTTP requests,
isolated endpoint validation and duplicate suppression. Full Windows GPU and
browser video throughput not measured here.
