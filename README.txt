SMARTRETAILGUARD — LEGACY MULTI-CAMERA CONNECTOR
Windows, Python 3, Tk and Pillow 11.2.1 or later.

1. Open your DVR's compatible viewer (e.g. NetViewer), log in locally, show
   all live channels in a grid, keep it open and at a fixed window size.
2. Run Start.cmd; open the connector, select the viewer window, choose its
   grid (3×3 for 8-channel NetViewer), enter channel count and a unique ID
   prefix (e.g. legacy for the first recorder).
3. Detect and connect cameras. Review the proposed grid on your own PC.
   If it is incorrect or absent, drag around just the CCTV grid in the
   built-in preview, then confirm. Nothing is sent during this local step.
4. Each tile gets a distinct ID (legacy1, legacy2, etc.). Initially black
   tiles are disabled. Select individual rows to preview, rename or enable.
5. Check that every selected tile shows the intended video and only video.
   Click Share all enabled cameras. Enter your trusted website hostname
   (127.0.0.1:8766 for the same PC) and existing device token.
   Cameras register automatically with the backend; existing camera names
   and zones in the database are retained.
6. On the website, configure camera names, zones and analysis modes.
   Keep NetViewer and the connector running. Do not resize, switch layouts,
   open viewer menus, or minimize it while sharing. Stop sharing first.

This is a viewer-window capture fallback, not a proprietary DVR decoder.
The source is limited to the resolution of each displayed tile, not a
native full-resolution stream. A 3×3 grid reduces pixels per camera.
The connector does not guarantee video detection or analysis performance.
Tested channel split, grid proposal on supplied example and distinct local
register/ingest requests. Windows live capture and eight concurrent AI
detectors have not been tested here. Do not treat AI alerts as proof of theft.
