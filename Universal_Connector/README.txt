SMARTRETAILGUARD — UNIVERSAL DIRECT CONNECTOR (source update)
===========================================================
Use the same application for compatible CCTV devices on each shop LAN.
Original SmartRetailGuard-style interface; no copy of NetViewer or window
capture. This is a separate replacement connector package, not a site update.

QUICK START ON WINDOWS
1. Extract this ZIP into a NEW folder; keep your old connector as backup.
2. Install Python 3.11 64-bit if not already installed. Double-click Start.cmd.
   The first run creates its own .venv and installs Python packages from PyPI.
   Internet access is needed for the first setup; no administrator is assumed.
3. Connect the PC to the same authorized LAN as the recorder. Close the OLD
   connector so it does not upload competing frames. NetViewer isn't needed for
   any supported direct source.
4. Choose the correct Wi-Fi/Ethernet network (one adapter at a time). Click
   Find CCTV IP addresses. Confirm permission for the local subnet scan.
   Choose the discovered recorder IP from the dropdown; the connector checks
   common ports and fills the port dropdown. There can be several ports.
   Generic web devices may also appear; they are candidates, not verified DVRs.
   You can type a known private IP and click Detect ports on selected DVR.
   You can type a custom TCP port if it doesn't appear. Common-port scans
   aren't exhaustive and won't find every arbitrary port/device.
5. Choose Auto or the appropriate connection method, preferred main/substream,
   enter a valid DVR username/password. Click Detect and connect cameras.
   ONVIF Media 1 advertises profiles/channels; fallback RTSP methods test
   channels through the editable scan limit (default 16; max scan range 256).
   Sparse channels are supported, direct detection takes longer for large
   limits, and Auto tests known stream paths. If channel 1–3 are all offline,
   select the brand preset or a specific custom RTSP URL as appropriate.
   If ONVIF is disabled, enable it with an authorized account on the recorder
   yourself. An authentication rejection stops speculative login attempts.
   If the DVR responds 401, correct permissions/credentials rather than retrying.
6. ONLY share intended cameras after seeing real live video. Select a row
   to preview, Rename, Main / sub, Enable / disable, Remove. You can add
   additional DVRs before sharing. Select All cameras to show up to 9
   thumbnails per page; the table scrolls. This is not a 9-camera limit.
   The quality setting selects the DVR's stream type. Some cameras only
   advertise one stream or identical resolutions; high/low ONVIF profiles
   approximate main/sub. If a stream is unavailable, no video is invented.
7. Enter your CURRENT SmartRetailGuard HTTPS website hostname, and existing
   device token from the owner's website settings. Click Share enabled cameras
   to website. Confirm the destination and number of approved channels.
   Use Camera ID before sharing to reuse an existing website camera ID and
   retain its existing zones/configuration. The server does not overwrite
   an existing registered camera's display name; update it on the website.
   Newly generated IDs are deterministic for the recorder IP/source but can
   change if its IP/profile changes. Use stable DHCP reservation or reuse ID.
8. Open Live monitoring on the website. The same endpoints are used:
   /api/register, /api/ingest-batch, /api/rtc/poll, /api/rtc/answer,
   /api/rtc/stop. No website changes or Git push are necessary for this
   connector-only upgrade on the uploaded backend version.
9. You may minimize THIS app. It reads live camera streams independently of
   Windows screen pixels. Keep the shop PC powered, awake, connected, and
   this app running. Closing/exiting stops feeds. This is not a Windows
   service, and automatic startup after reboot isn't implemented.
10. To troubleshoot, click Copy discovery report. It includes IPs, port
    candidates and camera statuses, not passwords/tokens/stream URLs.

IMPLEMENTED COMPATIBILITY (hardware validation still required)
- RTSP (TCP): Hikvision/HiLook, Dahua-style, RaySharp-style RTSP where
  available, generic stream1/stream2 presets, custom exact RTSP URL.
- ONVIF Media 1 GetCapabilities/GetProfiles/GetStreamUri with WS-Security.
  ONVIF Media 2-only devices, proxy/other-device URLs, and untrusted
  self-signed HTTPS are not silently bypassed. HTTP ONVIF may use unencrypted
  local transport; use trusted private LAN only.
- Optional DVR-IP/XMEye/Sofia native-to-RTSP engine for devices using that
  protocol (commonly 34567). See optional engine instructions below.
- Hikvision port 8000/Dahua port 37777/NetViewer port 9000/legacy mobile
  port 18004 can be detected as candidates, but vendor SDK decoding for
  those native ports is NOT implemented. Port 9000 is shared by unrelated
  proprietary protocols. A reachable port isn't enough to decode video.
  This code is NOT a verified replacement for the specific older NetViewer
  recorder that had only 9000 and 18004 open. Do not remove the working
  fallback until direct compatibility is proven. If neither RTSP nor ONVIF
  is available, a compatible authorized vendor SDK/bridge is needed.
  A verified local or same-recorder RTSP bridge can be used with Custom RTSP
  URL (select that bridge's private/loopback IP; enter its RTSP credentials).
  No hardcoded authentication bypass, default password guessing, or capture
  of NetViewer is included.

OPTIONAL DVR-IP ENGINE (one-time setup; not needed for RTSP/ONVIF)
Open https://github.com/AlexxIT/go2rtc/releases/
Download go2rtc_win64.zip from the official release for your Windows CPU.
Extract go2rtc.exe beside Connector.py. Do not double-click it.
SmartRetailGuard automatically starts its internal go2rtc engine only when
DVR-IP / XMEye is used, binds API/RTSP to loopback, uses random local auth,
and stops the engine when the GUI closes. No separate viewer UI is needed.
Choose port 34567 or an explicitly known custom DVR-IP port. Channel scan
uses 0-based DVR-IP numbering internally. This optional engine has not been
installed or exercised on hardware in our build environment. The executable
is NOT bundled. A supported engine version with local_auth is required.
This engine does not decode every port 9000 protocol.
Upstream documentation:
https://github.com/AlexxIT/go2rtc/blob/master/internal/dvrip/README.md
https://github.com/AlexxIT/go2rtc/blob/master/internal/api/README.md
https://supportusa.hikvision.com/support/solutions/articles/17000129022

VIDEO / CLOUD LIMITS
Native main/substream selection is retained. Video is decoded on the shop
PC, without AI inference, and the latest frames are held in memory. Preview
and relay frames are resized (up to 1280x720 for the website). WebRTC aims at
15 fps on requested feeds; JPEG fallback sends up to 4 batches/sec with
16 cameras per HTTP request, splitting large batches. Existing browser code
limits concurrent WebRTC viewers to 8, with JPEG fallback for the rest.
Camera count and processing rate depend on network, recorder and PC capacity.
Device logins and device token aren't written to configuration or diagnostics.
Credentials must be re-entered after restart. HTTPS is used to the website
except the explicit local testing address 127.0.0.1:8766. Never expose DVR
ports to the public internet; the existing WebRTC sender and HTTPS ingest
handle outbound sharing. Owner authorization is required for camera access.
The optional helper handles DVR credentials in memory and listens on
loopback; run only trusted binaries on a trusted shop computer.

The uploaded hosted site currently stores/displays ingested frames and
does not run the AI inference on the hosted ingest route. This update does
NOT deploy the cloud AI runtime or change PWA push notification behavior.
AI alerts are not proof of theft and need human review.

VALIDATION
Run ".venv\Scripts\python.exe" -m unittest -v test_connector from this folder.
21 offline regression tests passed in the build environment (including a
real loopback HTTP request and an actual RTSP OPTIONS response from a
local simulated endpoint; other protocol/media tests use fixtures/mocks).
All Python files compile. Actual Windows GUI, PyAV decoder, ONVIF devices,
DVR-IP engine and live Railway/WebRTC connection could not be tested here
because these dependencies, hardware and a Windows desktop aren't available.
Test one authorized camera in each supported protocol, then several on each
shop; confirm minimize/restore and reconnect before relying on the feeds.
