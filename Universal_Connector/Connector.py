"""SmartRetailGuard direct camera connector. Windows Tkinter application."""
import math
import os
from pathlib import Path
import json
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from PIL import Image,ImageDraw,ImageTk
from urllib.parse import urlsplit
from discovery import adapters,discover,inspect_ports,local_ip,PORTS
from cameras import get_cameras,MODES
from onvif_media import LoginRejected
from native_bridge import NativeBridge
from cloud_share import Share,website_host

BG='#101b2c';PANEL='#1a2a40';TEXT='#eaf2fe';MUTED='#a7bbd6';BLUE='#2368df';MINT='#79e4c1'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')

class App:
    def __init__(self,root):
        self.r=root;root.title('SmartRetailGuard | Universal CCTV Connector');root.geometry('1330x820');root.minsize(1050,720);root.configure(bg=BG)
        self.events=queue.Queue();self.busy=None;self.devices={};self.ports={};self.port_host=None;self.cams={};self.share=None;self.last_share_failure=None
        self.bridge=NativeBridge();self.page=0;self.selected=None;self.closed=False;self.img=None
        self.adapters=adapters();self.status=tk.StringVar(value='Scan your authorized shop network or enter a DVR address.')
        self.device_labels={};self.port_labels={};self.jobs=[]
        style=ttk.Style(root);style.theme_use('clam');style.configure('Treeview',rowheight=28,background='#f3f7fc',fieldbackground='#f3f7fc',foreground='#15253d')
        style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'))
        heading=tk.Frame(root,bg=BG);heading.pack(fill='x',padx=20,pady=(15,7))
        tk.Label(heading,text='SmartRetailGuard',font=('Segoe UI',23,'bold'),bg=BG,fg=TEXT).pack(side='left')
        tk.Label(heading,text='  /  Universal Connector',font=('Segoe UI',14),bg=BG,fg=MINT).pack(side='left')
        tk.Label(root,textvariable=self.status,bg=BG,fg=MINT,anchor='w',wraplength=1200).pack(fill='x',padx=20)
        outer=tk.Frame(root,bg=BG);outer.pack(fill='both',expand=True,padx=16,pady=12)
        left=tk.Frame(outer,bg=PANEL,padx=13,pady=8,width=325);left.pack(side='left',fill='y');left.pack_propagate(False)
        right=tk.Frame(outer,bg=BG);right.pack(side='right',fill='both',expand=True,padx=(14,0))
        # Scrollable controls on smaller laptops.
        canvas=tk.Canvas(left,bg=PANEL,highlightthickness=0);scroll=ttk.Scrollbar(left,command=canvas.yview);canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        controls=tk.Frame(canvas,bg=PANEL);window=canvas.create_window((0,0),window=controls,anchor='nw')
        controls.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        def label(parent,text):
            tk.Label(parent,text=text,bg=PANEL,fg=TEXT,anchor='w',font=('Segoe UI',10)).pack(fill='x',pady=(7,2))
        def entry(parent,var=None,secret=False):
            w=ttk.Entry(parent,textvariable=var,show='•' if secret else '');w.pack(fill='x');return w
        def button(parent,text,cmd,primary=False):
            return tk.Button(parent,text=text,command=cmd,bg=BLUE if primary else '#324967',fg='white',activebackground='#3688f5',activeforeground='white',relief='flat',font=('Segoe UI',10,'bold'),pady=5,cursor='hand2')
        self.button=button
        label(controls,'Shop network')
        self.adapt=ttk.Combobox(controls,state='readonly',values=[a.label() for a in self.adapters]);self.adapt.pack(fill='x')
        if self.adapters:self.adapt.current(0)
        self.scanbtn=button(controls,'Find CCTV IP addresses',self.scan,True);self.scanbtn.pack(fill='x',pady=(5,3))
        label(controls,'DVR IP address / discovered devices')
        self.ip=tk.StringVar();self.ipbox=ttk.Combobox(controls,textvariable=self.ip);self.ipbox.pack(fill='x')
        self.ipbox.bind('<<ComboboxSelected>>',self.choose_device)
        self.probebtn=button(controls,'Detect ports on selected DVR',self.find_ports);self.probebtn.pack(fill='x',pady=4)
        label(controls,'Client / streaming port')
        self.port=tk.StringVar(value='Auto (detected ports)');self.portbox=ttk.Combobox(controls,textvariable=self.port,values=['Auto (detected ports)']);self.portbox.pack(fill='x')
        label(controls,'Connection method')
        self.mode=ttk.Combobox(controls,state='readonly',values=MODES);self.mode.current(0);self.mode.pack(fill='x')
        label(controls,'DVR username');self.user=tk.StringVar(value='admin');entry(controls,self.user)
        label(controls,'DVR password');self.password=tk.StringVar();entry(controls,self.password,True)
        label(controls,'Preferred stream')
        self.quality=ttk.Combobox(controls,state='readonly',values=['Main stream','Sub stream']);self.quality.current(1);self.quality.pack(fill='x')
        label(controls,'Channel count / scan limit (ONVIF auto-detects)')
        self.limit=ttk.Spinbox(controls,from_=1,to=256);self.limit.set('8');self.limit.pack(fill='x')
        self.addbtn=button(controls,'Detect and connect cameras',self.connect,True);self.addbtn.pack(fill='x',pady=(9,4))
        self.cancelbtn=button(controls,'Cancel current detection',self.cancel);self.cancelbtn.pack(fill='x',pady=3);self.cancelbtn.configure(state='disabled')
        button(controls,'Copy discovery report',self.copy_report).pack(fill='x',pady=3)
        tk.Label(controls,text='Open ports are candidates, not verified video.\nOnly scan networks you are authorized to manage.',bg=PANEL,fg=MUTED,wraplength=270,justify='left').pack(fill='x',pady=6)
        ttk.Separator(controls).pack(fill='x',pady=5)
        label(controls,'Website hostname (HTTPS)')
        self.host=tk.StringVar(value='smartretailguard-production.up.railway.app');entry(controls,self.host)
        label(controls,'Website device token')
        self.token=tk.StringVar();entry(controls,self.token,True)
        self.ai_enabled=tk.BooleanVar(value=True)
        ttk.Checkbutton(controls,text='Native Adaptive AI (GPU)',variable=self.ai_enabled).pack(anchor='w',pady=4)
        self.ai_status=tk.StringVar(value='AI idle')
        tk.Label(controls,textvariable=self.ai_status,bg=PANEL,fg=MINT,wraplength=270,justify='left').pack(fill='x')
        def open_ai_log():
            path=Path(__file__).resolve().parent/'diagnostics'/'native_adaptive_live.log'
            if not path.is_file():messagebox.showinfo('AI log','Start AI sharing to create the log.');return
            os.startfile(str(path))
        button(controls,'Open AI diagnostic log',open_ai_log).pack(fill='x',pady=2)
        self.ai_debug=tk.BooleanVar(value=False)
        ttk.Checkbutton(controls,text='Local AI diagnostic view (test only)',variable=self.ai_debug).pack(anchor='w',pady=2)
        def open_ai_view():
            path=Path(__file__).resolve().parent/'diagnostics'/'live_ai_diagnostics.html'
            if not self.active_share() or not getattr(self.share,'ai_debug',False) or not path.is_file():
                messagebox.showinfo('AI diagnostic view','Enable the local AI diagnostic view before sharing, then wait for the AI worker to initialize.');return
            os.startfile(str(path))
        button(controls,'Open live AI diagnostic view',open_ai_view).pack(fill='x',pady=2)
        def open_stream_log():
            path=Path(__file__).resolve().parent/'diagnostics'/'live_transport.log'
            if not path.is_file():messagebox.showinfo('Stream log','Start camera sharing to create the log.');return
            os.startfile(str(path))
        button(controls,'Open stream diagnostic log',open_stream_log).pack(fill='x',pady=2)
        self.sharebtn=button(controls,'Share enabled cameras to website',self.toggle_share,True);self.sharebtn.pack(fill='x',pady=(9,3))
        button(controls,'Disconnect all cameras',self.disconnect).pack(fill='x',pady=3)
        tk.Label(controls,text='Minimize this window safely. Keep the PC powered and online; closing stops sharing.',bg=PANEL,fg=MUTED,wraplength=270,justify='left').pack(fill='x',pady=6)
        tools=tk.Frame(right,bg=BG);tools.pack(fill='x',pady=(0,6))
        self.summary=tk.StringVar(value='0 cameras')
        tk.Label(tools,textvariable=self.summary,bg=BG,fg=TEXT,font=('Segoe UI',13,'bold')).pack(side='left')
        button(tools,'All cameras',self.all_view).pack(side='right',padx=3)
        button(tools,'Next page',lambda:self.change_page(1)).pack(side='right',padx=3)
        button(tools,'Previous',lambda:self.change_page(-1)).pack(side='right',padx=3)
        self.preview=tk.Label(right,text='No live video yet',bg='#060c16',fg=MUTED,font=('Segoe UI',15));self.preview.pack(fill='both',expand=True)
        treearea=tk.Frame(right,bg=BG);treearea.pack(fill='x',pady=8)
        self.table=ttk.Treeview(treearea,columns=('id','name','mode','stream','state','share','frames'),show='headings',height=8,selectmode='browse')
        for key,title,width in [('id','Camera ID',140),('name','Camera name',120),('mode','Adapter',110),('stream','Stream',85),('state','Video status',150),('share','Website',110),('frames','Snapshots',82)]:
            self.table.heading(key,text=title);self.table.column(key,width=width,minwidth=50,stretch=True)
        ys=ttk.Scrollbar(treearea,orient='vertical',command=self.table.yview);xs=ttk.Scrollbar(treearea,orient='horizontal',command=self.table.xview)
        self.table.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
        xs.pack(side='bottom',fill='x');ys.pack(side='right',fill='y');self.table.pack(side='left',fill='x',expand=True);self.table.bind('<<TreeviewSelect>>',self.select)
        self.table.bind('<Double-1>',lambda e:self.rename())
        bar=tk.Frame(right,bg=BG);bar.pack(fill='x')
        for label_,fn in [('Rename',self.rename),('Camera ID',self.change_id),('Main / sub',self.change_quality),('Enable / disable',self.enable),('Remove',self.remove)]:
            button(bar,label_,fn).pack(side='left',padx=(0,4))
        root.protocol('WM_DELETE_WINDOW',self.close);root.after(150,self.poll)

    def working(self,kind,fn):
        if self.busy is not None:return
        stop=threading.Event();self.busy=stop
        for btn in (self.scanbtn,self.probebtn,self.addbtn):btn.configure(state='disabled')
        self.cancelbtn.configure(state='normal')
        def run():
            try:
                result=fn(stop,lambda msg:self.events.put((stop,'progress',msg)))
                self.events.put((stop,kind,result))
            except LoginRejected as e:self.events.put((stop,'error',str(e)))
            except Exception as e:
                # Only known safe local messages; never echo an arbitrary URL/error.
                msg=str(e) if type(e) in (ValueError,RuntimeError) and not any(x in str(e) for x in ('://','@','Bearer')) else type(e).__name__
                self.events.put((stop,'error',msg))
        t=threading.Thread(target=run,daemon=True);self.jobs.append(t);t.start()

    def done(self):
        self.busy=None
        for btn in (self.scanbtn,self.probebtn,self.addbtn):btn.configure(state='normal')
        self.cancelbtn.configure(state='disabled')
    def cancel(self):
        if self.busy:self.busy.set();self.status.set('Canceling… waiting for current network operation to finish.')
    def scan(self):
        i=self.adapt.current()
        if i<0:return messagebox.showerror('Network','No private LAN adapter detected. Enter the DVR address manually.')
        a=self.adapters[i]
        if not messagebox.askyesno('Authorized LAN scan',f'Scan {a.network} for common CCTV TCP ports and ONVIF advertisements? Only proceed on a network you have permission to manage.'):return
        self.status.set('Discovering candidate DVR addresses…')
        self.working('scan',lambda stop,report:discover(a,stop,lambda n,total:report(f'Scanning authorized subnet… {n}/{total} addresses')))
    def current_ip(self):
        return local_ip(self.device_labels.get(self.ip.get(),self.ip.get()))
    def choose_device(self,_=None):
        ip=self.device_labels.get(self.ip.get(),self.ip.get());self.ip.set(ip)
        self.find_ports()
    def find_ports(self):
        try:host=self.current_ip()
        except ValueError as e:return messagebox.showerror('DVR address',str(e))
        self.ip.set(host)
        extra=[]
        p=self.port_labels.get(self.port.get())
        if p is None and self.port.get().strip().isdigit():p=int(self.port.get())
        if p is not None:
            if not 1<=p<=65535:return messagebox.showerror('Port','Enter a port between 1 and 65535.')
            extra.append(p)
        advertised=self.devices.get(host,{}).get('onvif',[])
        self.status.set('Checking common ports on '+host+'…')
        self.working('ports',lambda stop,report:(host,inspect_ports(host,stop,extra,advertised)))
    def copy_report(self):
        # Report never includes account fields, camera names, token or RTSP URLs.
        report={'selected_dvr':self.port_host,'open_ports':self.ports,
          'candidate_devices':{ip:{'ports':row['ports'],'onvif_detected':bool(row['onvif'])} for ip,row in self.devices.items()},
          'camera_status':[{'adapter':c.detail,'stream':c.quality,'status':c.status,'website':c.relay_status,'frames_sent':c.sent} for c in self.cams.values()]}
        self.r.clipboard_clear();self.r.clipboard_append(json.dumps(report,indent=2))
        self.status.set('Discovery report copied (no passwords or device token).')
    def active_share(self):return self.share is not None and not self.share.stop.is_set()
    def editable(self):
        if self.share and self.share.thread and self.share.thread.is_alive():
            messagebox.showinfo('Website sharing','Stop sharing and wait for the sender to finish before changing camera settings.');return False
        if self.busy is not None:
            messagebox.showinfo('Detection','Wait for the current detection to finish.');return False
        return True

    def connect(self):
        if not self.editable():return
        try:
            host=self.current_ip()
            port=self.port_labels.get(self.port.get())
            if port is None and not self.port.get().startswith('Auto'):port=int(self.port.get().strip())
            if port is not None and not 1<=port<=65535:raise ValueError('Port must be 1–65535.')
            mode=self.mode.get();user=self.user.get();password=self.password.get();quality=self.quality.get();limit=int(self.limit.get())
            if not user.strip():raise ValueError('Enter the authorized DVR username.')
            if not 1<=limit<=256:raise ValueError('Channel scan limit must be between 1 and 256.')
        except ValueError as e:return messagebox.showerror('Connection settings',str(e))
        custom=None
        if mode=='Custom RTSP URL':
            custom=simpledialog.askstring('RTSP URL','Enter the exact RTSP URL without credentials:',parent=self.r)
            if not custom:return
        advertised=self.devices.get(host,{}).get('onvif',[])
        snapshot=self.ports.copy() if host==self.port_host else {}
        self.status.set('Connecting to the selected DVR…')
        def task(stop,report):
            found=snapshot or inspect_ports(host,stop,([port] if port else []),advertised)
            if stop.is_set():return []
            self.events.put((stop,'ports_interim',(host,found)))
            if mode=='Custom RTSP URL':
                return get_cameras(host,port or 554,mode,user,password,quality,limit,stop,report,custom_uri=custom)
            # Select only verified RTSP or known candidate services. Do not send
            # credentials to every open port or a different IP.
            if port is not None:
                order=[port]
            elif mode=='ONVIF':
                order=list(dict.fromkeys([int(urlsplit(u).port or (443 if u.startswith('https:') else 80)) for u in advertised]+[p for p in (80,8899,8080,85,443) if p in found]))
            elif mode=='Legacy NetViewer-compatible (9000)':
                order=[9000] if 9000 in found else []
            elif mode=='DVR-IP / XMEye (optional engine)':
                order=[34567] if 34567 in found else []
            elif mode=='Automatic':
                onvif_ports=[urlsplit(u).port or (443 if u.startswith('https:') else 80) for u in advertised]
                order=list(dict.fromkeys(onvif_ports+[p for p,v in found.items() if v=='RTSP verified']+[p for p in (554,8554,10554,9000,80,8899,8080,85,443,34567) if p in found]))
            else:order=[p for p,v in found.items() if v=='RTSP verified' or p in (554,8554,10554)]
            if not order:
                native=[p for p in found if p in (9000,18004,8000,37777)]
                if native:raise RuntimeError('Native port(s) '+', '.join(map(str,native))+' detected; no supported direct video service verified. Select a compatible native-to-RTSP bridge or provide an RTSP/ONVIF endpoint.')
                raise RuntimeError('No relevant camera service found. Select an open port or enter a custom port.')
            for p in order:
                if stop.is_set():break
                report(f'Trying selected DVR on port {p}…')
                endpoint=next((u for u in advertised if (urlsplit(u).port or (443 if u.startswith('https:') else 80))==p),None)
                actual=mode
                if mode=='Automatic' and found.get(p)=='RTSP verified':endpoint=None;actual='RTSP auto'
                # Avoid treating an advertised ONVIF endpoint as a generic native port.
                if mode=='Automatic' and endpoint:actual='ONVIF'
                try:
                    result=get_cameras(host,p,actual,user,password,quality,limit,stop,report,onvif_url=endpoint,bridge=self.bridge)
                    if result:return result
                except LoginRejected:raise
                except RuntimeError:
                    if port is not None or mode!='Automatic':raise
            native=[p for p in found if p in (9000,18004,8000,37777)]
            if native and not stop.is_set():raise RuntimeError('Native port(s) '+', '.join(map(str,native))+' detected, but no compatible stream was decoded. This build cannot decode unknown NetViewer protocols.')
            return []
        self.working('connected',task)

    def setup_ports(self,host,ports,preserve=False):
        prior=self.port_labels.get(self.port.get())
        if prior is None and self.port.get().strip().isdigit():prior=int(self.port.get())
        self.ports=ports;self.port_host=host
        self.port_labels={f'{p} — {label}':p for p,label in ports.items()}
        self.portbox.configure(values=['Auto (detected ports)']+list(self.port_labels))
        self.port.set(next((label for label,p in self.port_labels.items() if preserve and p==prior), 'Auto (detected ports)' if len(ports)!=1 else next(iter(self.port_labels))))
        self.status.set(f'{host}: {len(ports)} open candidate port(s). Select one or leave Auto.' if ports else f'{host}: no common open ports detected. Enter a custom TCP port if known.')

    def select(self,_=None):
        ids=self.table.selection()
        if ids:self.selected=ids[0]
    def all_view(self):self.selected=None
    def change_page(self,step):
        self.selected=None;self.page=max(0,min(max(0,(len(self.cams)-1)//9),self.page+step))
    def current(self):
        return self.cams.get(self.selected)
    def rename(self):
        if not self.editable() or not self.current():return
        c=self.current();s=simpledialog.askstring('Camera name','Enter camera location or name',initialvalue=c.name,parent=self.r)
        if s and s.strip():c.name=s.strip()[:120]
    def change_id(self):
        if not self.editable() or not self.current():return
        c=self.current();old=c.id
        new=simpledialog.askstring('Website camera ID','Reuse an existing website camera ID to preserve its zones/configuration, or keep this ID.',initialvalue=old,parent=self.r)
        if not new or new==old:return
        if not ID.fullmatch(new) or new in self.cams:return messagebox.showerror('Camera ID','Choose a unique ID, 1–64 letters/numbers/_/-.')
        self.cams.pop(old);self.table.delete(old);c.id=new;self.cams[new]=c;self.selected=new
    def enable(self):
        if not self.editable() or not self.current():return
        c=self.current();c.enabled=not c.enabled
        if c.enabled:c.start()
        else:c.stop();c.status='Disabled'
    def remove(self):
        if not self.editable() or not self.current():return
        c=self.current();c.stop();self.cams.pop(c.id);self.table.delete(c.id);self.selected=None
    def change_quality(self):
        if not self.editable() or not self.current():return
        c=self.current();other='Main stream' if c.quality=='Sub stream' else 'Sub stream'
        if other not in c.streams:return messagebox.showinfo('Stream','This device did not advertise that stream.')
        c.quality=other
        if c.enabled:c.start()
    def stop_share(self):
        if self.share:self.share.stop.set()
        self.ai_status.set('AI stopped')
        self.sharebtn.configure(text='Share enabled cameras to website')
    def toggle_share(self):
        if self.active_share():
            self.stop_share();self.status.set('Website sharing stopped. Local cameras remain connected.');return
        if not self.editable():return
        enabled={i:c for i,c in self.cams.items() if c.enabled}
        if len(enabled)>5:return messagebox.showinfo('Five camera limit','Maximum five enabled cameras. Disable extra feeds before website sharing.')
        if not enabled:return messagebox.showinfo('Cameras','Connect and enable cameras first.')
        if not any(c.buffer.read()[0] is not None and time.monotonic()-c.buffer.read()[1]<3 for c in enabled.values()):return messagebox.showinfo('Cameras','Wait for a visible live camera frame before sharing.')
        try:host=website_host(self.host.get())
        except ValueError as e:return messagebox.showerror('Website',str(e))
        token=self.token.get().strip()
        if not token:return messagebox.showerror('Device token','Paste the device token from your SmartRetailGuard website.')
        if not messagebox.askyesno('Confirm authorized sharing',f'Share {len(enabled)} enabled camera(s) with {host}? Only proceed with the store owner’s authorization.'):return
        self.last_share_failure=None
        self.ai_status.set('AI waiting for registration' if self.ai_enabled.get() else 'AI disabled')
        self.share=Share(host,token,enabled,lambda msg:self.events.put((None,'share',msg)),ai=self.ai_enabled.get(),ai_debug=self.ai_debug.get(),ai_report=lambda msg:self.events.put((None,'ai',msg)))
        self.share.start();self.token.set('');self.sharebtn.configure(text='Stop website sharing');self.status.set('Registering cameras with your website…')
    def disconnect(self):
        if self.busy is not None:self.cancel()
        self.stop_share()
        for c in self.cams.values():c.stop()
        self.cams.clear()
        for i in self.table.get_children():self.table.delete(i)
        self.selected=None
        self.status.set('Disconnected. No camera frames will be shared.')
    def close(self):
        self.closed=True;self.disconnect()
        # Stop network clients before exiting; native process is owned by this GUI.
        self.bridge.close();self.r.destroy()
    def paint(self):
        if self.r.state()=='iconic':return # preview rendering pauses; readers/sharing do not
        w=max(100,self.preview.winfo_width()-4);h=max(100,self.preview.winfo_height()-4)
        cameras=list(self.cams.values())
        if not cameras:
            self.preview.configure(image='',text='No live video yet');self.img=None;return
        if self.selected in self.cams:visible=[self.cams[self.selected]]
        else:
            self.page=max(0,min(self.page,(len(cameras)-1)//9));visible=cameras[self.page*9:self.page*9+9]
        cols=min(3,math.ceil(math.sqrt(len(visible))));rows=math.ceil(len(visible)/cols)
        tw=max(1,w//cols);th=max(1,h//rows);out=Image.new('RGB',(w,h),'#060c16');d=ImageDraw.Draw(out)
        for n,c in enumerate(visible):
            r,col=divmod(n,cols);x=col*tw;y=r*th
            d.rectangle((x+2,y+2,x+tw-2,y+th-2),fill='#17283f')
            im,stamp=c.buffer.read()
            if im is not None and time.monotonic()-stamp<3 and c.enabled:
                im=im.copy();im.thumbnail((max(1,tw-8),max(1,th-25)));out.paste(im,(x+(tw-im.width)//2,y+3+(th-25-im.height)//2))
            else:d.text((x+10,y+20),c.status.encode('ascii','replace').decode(),fill='#a9bdd5')
            d.rectangle((x+3,y+th-23,x+tw-3,y+th-3),fill='#101b2c')
            d.text((x+8,y+th-20),c.name[:50].encode('ascii','replace').decode(),fill='#eaf2fe')
        self.img=ImageTk.PhotoImage(out);self.preview.configure(image=self.img,text='')
    def poll(self):
        if self.closed:return
        while not self.events.empty():
            stop,kind,val=self.events.get_nowait()
            if stop is None:
                if kind=='share' and not (self.share and self.share.failure):self.status.set(val)
                if kind=='ai' and self.active_share():self.ai_status.set(val)
                continue
            if stop is not self.busy:continue
            if kind=='ports_interim':
                if not stop.is_set():self.setup_ports(*val,preserve=True)
                continue
            if kind=='progress':
                if not stop.is_set():self.status.set(val)
                continue
            self.done()
            if stop.is_set():self.status.set('Detection canceled.');continue
            if kind=='error':self.status.set(val);messagebox.showwarning('Connection result',val,parent=self.r)
            elif kind=='scan':
                self.devices=val
                self.device_labels={f'{ip}   |   '+('ONVIF · ' if row['onvif'] else '')+', '.join(map(str,row['ports'])):ip for ip,row in val.items()}
                self.ipbox.configure(values=list(self.device_labels))
                self.status.set(f'Found {len(val)} candidate device(s). Choose the DVR from the IP dropdown. Not all candidates are CCTV.')
                if len(val)==1:
                    ip=next(iter(val));self.ip.set(ip);self.find_ports()
            elif kind=='ports':self.setup_ports(*val)
            elif kind=='connected':
                added=0
                for c in val:
                    if c.id in self.cams:continue
                    self.cams[c.id]=c;c.start();added+=1
                self.status.set(f'{added} source(s) added. Confirm live video in preview before sharing.' if added else 'No new usable camera streams detected. Check port, permissions, stream format and channel scan range.')
        if not self.active_share():
            self.sharebtn.configure(text='Share enabled cameras to website')
            if self.share and self.share.failure and self.last_share_failure!=self.share.failure:
                self.last_share_failure=self.share.failure
                self.status.set(self.share.failure)
                messagebox.showerror('Website sharing failed',self.share.failure,parent=self.r)
        live=0
        for ident,c in self.cams.items():
            _,stamp=c.buffer.read()
            if c.enabled and time.monotonic()-stamp<3:live+=1
            values=(ident,c.name,c.detail,c.quality,c.status if c.enabled else 'Disabled',c.relay_status if self.active_share() or (self.share and self.share.failure) else ('Stopped' if c.sent else '—'),c.sent)
            if self.table.exists(ident):self.table.item(ident,values=values)
            else:self.table.insert('','end',iid=ident,values=values)
        self.summary.set(f'{len(self.cams)} cameras · {live} live · page {self.page+1}/{max(1,math.ceil(len(self.cams)/9))}')
        if not self.closed:self.paint();self.r.after(200,self.poll)

if __name__=='__main__':
    try:
        import av
        av.logging.set_level(av.logging.PANIC)
    except ImportError:pass
    root=tk.Tk();app=App(root);root.mainloop()
