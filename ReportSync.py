from Connector import post
import tkinter as tk
from tkinter import filedialog,simpledialog
import threading,queue,re,json
from pathlib import Path
root=tk.Tk()
root.title('SmartRetailGuard • Report sync')
root.withdraw()
folder=filedialog.askdirectory(title='Select a dedicated detector output folder. Existing reports will also upload.')
if not folder:quit()
host=simpledialog.askstring('Destination','Local default or your trusted HTTPS hostname',initialvalue='127.0.0.1:8766')
if not host or (host!='127.0.0.1:8766' and not re.fullmatch('[a-zA-Z0-9.-]+',host)):quit()
token=simpledialog.askstring('Authorise upload','Send event metadata from all reports in this folder and subfolders to '+host+'? Enter device token.',show='*')
if not token:quit()
q=queue.Queue()
def sync():
    seen={}
    while True:
        errors=[]
        try:
            for p in Path(folder).rglob('*.json'):
                if p.name.lower() not in ('cashier_report.json','final_summary.json'):continue
                try:
                    stamp=p.stat().st_mtime_ns
                    if seen.get(p)==stamp:continue
                    d=json.loads(p.read_text(encoding='utf-8-sig'))
                    data={k:d[k] for k in ('camera_id','events','sbs_threshold_review') if k in d}
                    data['source_video']=Path(d.get('source_video') or p.parent.name).name
                    post(host,'/api/events',token,json.dumps(data).encode(),'application/json')
                    seen[p]=stamp
                except Exception as e:errors.append(str(e) if type(e)==RuntimeError else type(e).__name__)
        except OSError:errors.append('Cannot read folder')
        q.put(f'{len(seen)} reports synced. '+('Retrying '+errors[0] if errors else 'Watching for changes…'))
        threading.Event().wait(10)
root.deiconify()
label=tk.Label(root,text='Starting…',padx=36,pady=28)
label.pack()
tk.Label(root,text='Close to stop monitoring '+folder,wraplength=480).pack()
def poll():
    while not q.empty():label.config(text=q.get())
    root.after(500,poll)
threading.Thread(target=sync,daemon=True).start()
poll()
root.mainloop()
