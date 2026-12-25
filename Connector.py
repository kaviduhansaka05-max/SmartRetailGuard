"""SmartRetailGuard legacy viewer capture. Windows, Pillow 11.2.1+, Tk.
Captures an owner-approved video grid; does not decode proprietary DVR protocols.
"""
import base64
import os
import ctypes as C, http.client, io, json, queue, re, threading, time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from PIL import Image, ImageGrab, ImageTk, ImageStat
from rtc_connector import LatestGrid, relay

BG='#0b1424'; PANEL='#14243a'; INK='#ecf4ff'; MINT='#65e1ca'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')

def windows():
    from ctypes import wintypes as W
    u=C.windll.user32
    result={}
    @C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def visit(h,_):
        s=C.create_unicode_buffer(512)
        if u.IsWindowVisible(W.HWND(h)) and u.GetWindowTextW(W.HWND(h),s,512):
            result[f'{s.value} [{h}]']=h
        return True
    u.EnumWindows(visit,0)
    return result

def capture(h,title):
    from ctypes import wintypes as W
    u=C.windll.user32
    buf=C.create_unicode_buffer(512)
    hwnd=W.HWND(h)
    if (not u.IsWindow(hwnd) or not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd)
        or not u.GetWindowTextW(hwnd,buf,512) or f'{buf.value} [{h}]'!=title):
        raise RuntimeError('Viewer closed, minimized or changed. Restore it and reconnect.')
    img=ImageGrab.grab(window=h).convert('RGB')
    if min(img.size)<100: raise RuntimeError('Viewer window too small.')
    return img

def tiles(box,rows,cols,count):
    x,y,X,Y=box
    for i in range(count):
        r,c=divmod(i,cols)
        a,b=round(x+(X-x)*c/cols),round(y+(Y-y)*r/rows)
        d,e=round(x+(X-x)*(c+1)/cols),round(y+(Y-y)*(r+1)/rows)
        # Remove narrow borders and common channel label strip.
        yield (a+2,b+max(2,round((e-b)*.055)),d-2,e-2)

def blank(im):
    # A timestamp on an otherwise black panel is not usable CCTV.
    im=im.convert('L').resize((64,48))
    pixels=list(im.getdata())
    return sum(v>24 for v in pixels)<len(pixels)*.035 or ImageStat.Stat(im).stddev[0]<3

def detect_grid(image,rows,cols):
    """Search equally spaced dark separator lines, not hardcoded viewer coordinates.
    Proposals are always subject to local visual confirmation."""
    if rows==cols==1: return None
    w,h=image.size
    small=image.convert('L')
    small.thumbnail((640,480))
    W,H=small.size
    p=list(small.getdata())
    dark=lambda a: a<36
    vx=[sum(dark(p[y*W+x]) for y in range(H))/H for x in range(W)]
    hy=[sum(dark(p[y*W+x]) for x in range(W))/W for y in range(H)]
    def axes(scores,n):
        L=len(scores)
        # Best line within a few pixels, allowing for scaled thin borders.
        sm=[max(scores[max(0,i-2):min(L,i+3)]) for i in range(L)]
        groups=[]
        for i,v in enumerate(scores):
            if v>=.39:
                if groups and i==groups[-1][-1]+1:groups[-1].append(i)
                else:groups.append([i])
        pts=set()
        for g in groups:
            pts.update((g[0],g[-1],g[len(g)//2],max(g,key=lambda z:scores[z])))
        pts.update((0,L-1))
        pts=sorted(pts)
        options=[]
        for a in pts:
            for b in pts:
                if b-a<L*.43 or b-a<L*.09*n:continue
                step=(b-a)/n
                interior=[sm[round(a+step*k)] for k in range(1,n)]
                central=min(interior,default=1)
                if central<.38:continue
                score=(sum(interior)/max(1,n-1))*.7+(sm[a]+sm[b])*.12+(b-a)/L*.06
                options.append((score,a,b))
        return sorted(options,reverse=True)[:20]
    best=None
    for sx,a,b in axes(vx,cols):
        for sy,c,d in axes(hy,rows):
            aspect=((b-a)/cols)/max(1,(d-c)/rows)
            if not .95<=aspect<=2.3:continue
            # Score grid separators over the proposed local rectangle.
            scores=[]
            for i in range(1,cols):
                x=round(a+(b-a)*i/cols)
                scores.append(max(sum(dark(p[y*W+xx]) for y in range(c,d))/max(1,d-c) for xx in range(max(0,x-2),min(W,x+3))))
            for i in range(1,rows):
                y=round(c+(d-c)*i/rows)
                scores.append(max(sum(dark(p[yy*W+x]) for x in range(a,b))/max(1,b-a) for yy in range(max(0,y-2),min(H,y+3))))
            if not scores or min(scores)<.65:continue
            score=sum(scores)/len(scores)+.15*(sx+sy)+.15*(b-a)*(d-c)/(W*H)
            rect=(round(a*w/W),round(c*h/H),round(b*w/W),round(d*h/H))
            if best is None or score>best[0]:best=(score,rect)
    return best[1] if best else None

def request(host,token,path,body,mime):
    cls=http.client.HTTPConnection if host=='127.0.0.1:8766' else http.client.HTTPSConnection
    connection=cls(host,timeout=8)
    try:
        connection.request('POST',path,body,{'Content-Type':mime,'Authorization':'Bearer '+token})
        r=connection.getresponse()
        if not 200<=r.status<300:raise RuntimeError('HTTP '+str(r.status))
    finally:connection.close()

class App:
    def __init__(self,r):
        self.r=r;r.title('SmartRetailGuard | Legacy multi-camera connector');r.geometry('1140x740');r.minsize(940,650);r.configure(bg=BG)
        self.stop=threading.Event();self.stop.set();self.sharestop=threading.Event();self.sharestop.set()
        self.events=queue.Queue();self.latest=queue.Queue(1);self.sources={};self.image=None;self.rect=None;self.selected=None
        self.grid=LatestGrid();self.next_blank=0;self.counts={};self.status=tk.StringVar(value='Choose a live DVR viewer.')
        tk.Label(r,text='SmartRetailGuard / Legacy connector',font=('Segoe UI',20,'bold'),bg=BG,fg=INK).pack(anchor='w',padx=18,pady=12)
        tk.Label(r,textvariable=self.status,bg=BG,fg=MINT,wraplength=1080).pack(anchor='w',padx=18)
        left=tk.Frame(r,bg=PANEL,padx=14,pady=12);left.pack(side='left',fill='y',padx=14,pady=12)
        right=tk.Frame(r,bg=BG);right.pack(side='right',fill='both',expand=True,padx=(0,14),pady=12)
        def label(parent,t):tk.Label(parent,text=t,bg=PANEL,fg=INK,anchor='w').pack(fill='x',pady=(9,3))
        def btn(parent,t,fn):return tk.Button(parent,text=t,command=fn,bg='#2359ba',fg='white',relief='flat',pady=7)
        label(left,'Live viewer window')
        self.combo=ttk.Combobox(left,state='readonly',width=34);self.combo.pack(fill='x')
        btn(left,'Refresh windows',self.refresh).pack(fill='x',pady=4)
        label(left,'Viewer grid')
        self.layout=ttk.Combobox(left,values=['1 × 1','2 × 2','3 × 3','4 × 4'],state='readonly');self.layout.set('3 × 3');self.layout.pack(fill='x')
        label(left,'Number of DVR channels')
        self.num=ttk.Spinbox(left,from_=1,to=16,width=10);self.num.set('8');self.num.pack(fill='x')
        label(left,'Unique camera ID prefix')
        self.prefix=ttk.Entry(left);self.prefix.insert(0,'legacy');self.prefix.pack(fill='x')
        btn(left,'Detect and connect cameras',self.detect).pack(fill='x',pady=(15,4))
        btn(left,'Adjust video grid',self.adjust).pack(fill='x',pady=4)
        btn(left,'Disconnect',self.disconnect).pack(fill='x',pady=4)
        self.share=btn(left,'Share all enabled cameras',self.toggle);self.share.pack(fill='x',pady=(15,4))
        tk.Label(left,text='Keep the viewer open in its grid layout.\nOnly approved video tiles are shared.',bg=PANEL,fg=MINT,justify='left',wraplength=245).pack(fill='x',pady=10)
        self.preview=tk.Label(right,bg='#050b14',fg=INK,text='Select a viewer and detect its grid.');self.preview.pack(fill='both',expand=True)
        self.table=ttk.Treeview(right,columns=('id','name','state','sent'),show='headings',height=9,selectmode='browse')
        for key,title,width in [('id','Camera ID',110),('name','Display name',180),('state','Video / relay status',180),('sent','Frames sent',75)]:
            self.table.heading(key,text=title);self.table.column(key,width=width)
        self.table.pack(fill='x',pady=6);self.table.bind('<<TreeviewSelect>>',self.select)
        bar=tk.Frame(right,bg=BG);bar.pack(fill='x')
        btn(bar,'Rename selected',self.rename).pack(side='left',padx=2)
        btn(bar,'Enable / disable selected',self.enable).pack(side='left',padx=2)
        btn(bar,'Preview all',self.allpreview).pack(side='left',padx=2)
        self.refresh();self.r.after(75,self.poll)
    def refresh(self):
        try:self.windows=windows()
        except Exception:self.windows={}
        self.combo['values']=list(self.windows)
        preferred=next((s for s in self.windows if re.search(r'netviewer|surveillanceclient',s,re.I)),None)
        self.combo.set(preferred or '')
    def disconnect(self):
        self.stop.set();self.stop_share();self.sources={};self.rect=None;self.image=None;self.selected=None
        for i in self.table.get_children():self.table.delete(i)
        self.preview.configure(image='',text='No camera connected');self.preview.image=None
        self.status.set('Disconnected.')
    def detect(self):
        self.disconnect()
        try:
            title=self.combo.get();handle=self.windows[title]
            rows=cols=int(self.layout.get()[0]);count=int(self.num.get())
            prefix=self.prefix.get().strip()
            if not 1<=count<=rows*cols or not ID.fullmatch(prefix+str(count)):raise ValueError('Choose a grid large enough and a valid camera ID prefix.')
            im=capture(handle,title)
        except Exception as e:messagebox.showerror('Connection issue',str(e),parent=self.r);return
        self.handle,self.title,self.rows,self.cols,self.count,self.base=handle,title,rows,cols,count,prefix
        self.image=im
        self.calibrate(im,detect_grid(im,rows,cols))
    def adjust(self):
        if self.image is None:messagebox.showinfo('Grid','Detect a viewer first.');return
        self.stop.set();self.stop_share()
        try:im=capture(self.handle,self.title)
        except Exception as e:messagebox.showerror('Viewer',str(e));return
        self.calibrate(im,self.rect if im.size==self.image.size else None)
    def calibrate(self,im,proposal):
        win=tk.Toplevel(self.r);win.title('Confirm video grid');win.transient(self.r);win.grab_set()
        tk.Label(win,text='Confirm the highlighted video grid. If needed, drag around video tiles only (exclude menus and controls).',wraplength=850).pack(padx=10,pady=8)
        disp=im.copy();disp.thumbnail((min(1000,self.r.winfo_screenwidth()-100),min(650,self.r.winfo_screenheight()-200)))
        W,H=disp.size;w,h=im.size
        canvas=tk.Canvas(win,width=W,height=H,highlightthickness=0);canvas.pack()
        pic=ImageTk.PhotoImage(disp);canvas.image=pic;canvas.create_image(0,0,image=pic,anchor='nw')
        state={'box':proposal,'start':None}
        def paint():
            canvas.delete('grid')
            if not state['box']:return
            box=state['box']
            for n,(a,b,c,d) in enumerate(tiles(box,self.rows,self.cols,self.count),1):
                a,b,c,d=a*W/w,b*H/h,c*W/w,d*H/h
                canvas.create_rectangle(a,b,c,d,outline='#50ffba',width=2,tags='grid')
                canvas.create_text(a+5,b+5,anchor='nw',text=str(n),fill='#50ffba',font=('Arial',13,'bold'),tags='grid')
        def down(e):state['start']=(e.x,e.y)
        def move(e):
            if state['start'] is None:return
            x,y=state['start'];X,Y=max(0,min(W,e.x)),max(0,min(H,e.y))
            if abs(X-x)>15 and abs(Y-y)>15:
                state['box']=(round(min(x,X)*w/W),round(min(y,Y)*h/H),round(max(x,X)*w/W),round(max(y,Y)*h/H));paint()
        def confirm():
            box=state['box']
            if not box or box[2]-box[0]<self.cols*64 or box[3]-box[1]<self.rows*64:
                messagebox.showwarning('Video area','Select a larger video grid.',parent=win);return
            win.destroy();self.begin(im,box)
        canvas.bind('<Button-1>',down);canvas.bind('<B1-Motion>',move);canvas.bind('<ButtonRelease-1>',move)
        paint()
        tk.Label(win,text='Automatic proposal found — review locally.' if proposal else 'No reliable grid detected. Drag around the video grid once on this screen.').pack(pady=4)
        tk.Button(win,text='Confirm grid and connect',command=confirm).pack(pady=10)
    def begin(self,im,box):
        self.image=im;self.rect=box;self.selected=None;self.stop=stop=threading.Event();self.latest=latest=queue.Queue(1)
        self.sources={};self.grid=grid=LatestGrid();grid.publish(im);self.next_blank=0
        for i in self.table.get_children():self.table.delete(i)
        rects=list(tiles(box,self.rows,self.cols,self.count))
        for n,rect in enumerate(rects,1):
            ident=self.base+str(n);b=blank(im.crop(rect))
            self.sources[ident]={'name':f'Camera {n}','rect':rect,'enabled':not b,'blank':b,'sent':0,'relay':''}
            self.table.insert('', 'end',iid=ident,values=(ident,f'Camera {n}','No video · disabled' if b else 'Video available',0))
        self.status.set(f'{self.count} camera slots separated. Select a row to preview; black tiles are disabled initially.')
        size=im.size;handle=self.handle;title=self.title
        def run():
            try:
                while not stop.is_set():
                    frame=capture(handle,title)
                    if frame.size!=size:raise RuntimeError('Viewer size changed. Detect and confirm the video grid again.')
                    if stop.is_set():break
                    grid.publish(frame)
                    if latest.full():
                        try:latest.get_nowait()
                        except queue.Empty:pass
                    latest.put_nowait(frame)
                    stop.wait(.025)
            except Exception as e:self.events.put((stop,'capture_error',str(e)))
        threading.Thread(target=run,daemon=True).start()
    def select(self,_=None):
        sel=self.table.selection()
        if sel:self.selected=sel[0]
    def allpreview(self):self.selected=None
    def rename(self):
        if self.selected not in self.sources:return
        s=self.sources[self.selected];name=simpledialog.askstring('Display name','Camera name',initialvalue=s['name'],parent=self.r)
        if name:s['name']=name.strip()[:120]
    def enable(self):
        if self.selected not in self.sources:return
        if not self.sharestop.is_set():
            messagebox.showinfo('Sharing','Stop sharing before changing enabled cameras.');return
        s=self.sources[self.selected];s['enabled']=not s['enabled']
    def stop_share(self):
        self.sharestop.set();self.share.configure(text='Share all enabled cameras')
        self.queues={}
    def toggle(self):
        if not self.sharestop.is_set():self.stop_share();self.status.set('Sharing stopped. Local preview remains active.');return
        enabled={i:s for i,s in self.sources.items() if s['enabled']}
        if self.stop.is_set() or not enabled:messagebox.showinfo('No source','Connect cameras and enable at least one channel.');return
        host=simpledialog.askstring('Website receiver','Trusted HTTPS hostname or local address',initialvalue='127.0.0.1:8766',parent=self.r)
        if not host:return
        if host!='127.0.0.1:8766' and not re.fullmatch(r'[A-Za-z0-9.-]+',host):messagebox.showerror('Address','Use hostname without scheme or path.');return
        token=simpledialog.askstring('Device token','Enter your website device token',show='*',parent=self.r)
        if not token:return
        if not messagebox.askyesno('Confirm sharing',f'Send {len(enabled)} approved camera feeds to {host}? Only proceed with owner permission.',parent=self.r):return
        self.sharestop=stop=threading.Event();self.queues={}
        self.share.configure(text='Stop sharing');self.status.set('Connecting enabled cameras to the website…')
        for i,s in enabled.items():
            s['relay']='Connecting';s['sent']=0
        grid=self.grid
        crops={i:s['rect'] for i,s in enabled.items()}
        names={i:s['name'] for i,s in enabled.items()}
        def send():
            counts={i:0 for i in names}
            mirror=host!='127.0.0.1:8766' and os.getenv('SRG_LOCAL_AI')=='1'
            mirror_registered=False
            mirror_retry=0
            try:
                for i,name in names.items():
                    if stop.is_set():return
                    request(host,token,'/api/register',json.dumps({'camera_id':i,'display_name':name}).encode(),'application/json')
                    self.events.put((stop,'relay',(i,'Registered',0)))
                if stop.is_set():return
                threading.Thread(target=relay,args=(host,token,grid,crops,stop,lambda msg:self.events.put((stop,'rtc',msg))),daemon=True).start()
                last_stamp=0
                while not stop.is_set():
                    tick=time.monotonic()
                    frame,stamp=grid.read()
                    if frame is None or tick-stamp>1 or stamp==last_stamp:
                        stop.wait(.05);continue
                    last_stamp=stamp
                    batch={}
                    for i,rect in crops.items():
                        img=frame.crop(rect)
                        if blank(img):continue
                        data=io.BytesIO();img.thumbnail((960,540));img.save(data,'JPEG',quality=75)
                        batch[i]=base64.b64encode(data.getvalue()).decode('ascii')
                    if not batch:
                        stop.wait(.15);continue
                    if stop.is_set():return
                    request(host,token,'/api/ingest-batch',json.dumps({'frames':batch},separators=(',',':')).encode(),'application/json')
                    if mirror and time.monotonic()>=mirror_retry:
                        try:
                            if not mirror_registered:
                                for i,name in names.items():
                                    request('127.0.0.1:8766',token,'/api/register',json.dumps({'camera_id':i,'display_name':name}).encode(),'application/json')
                                mirror_registered=True
                            request('127.0.0.1:8766',token,'/api/ingest-batch',json.dumps({'frames':batch},separators=(',',':')).encode(),'application/json')
                        except Exception:
                            mirror_registered=False;mirror_retry=time.monotonic()+10
                            self.events.put((stop,'rtc','Local AI receiver unavailable; remote sharing continues.'))
                    for i in batch:
                        counts[i]+=1;self.events.put((stop,'relay',(i,'Sharing',counts[i])))
                    stop.wait(max(0,.25-(time.monotonic()-tick)))
            except Exception as e:
                for i in names:self.events.put((stop,'relay',(i,'Failed: '+type(e).__name__+(' '+str(e) if type(e)==RuntimeError else ''),-1)))
        threading.Thread(target=send,daemon=True).start()
    def poll(self):
        while not self.events.empty():
            token,kind,value=self.events.get()
            if token.is_set():continue
            if kind=='capture_error':
                self.stop.set();self.stop_share();self.status.set(value);self.preview.configure(image='',text=value);self.preview.image=None
            elif kind=='rtc':self.status.set(value)
            elif kind=='relay':
                ident,msg,n=value
                if ident in self.sources:
                    self.sources[ident]['relay']=msg
                    if n>=0:self.sources[ident]['sent']=n
        try:
            self.image=self.latest.get_nowait()
            if not self.stop.is_set():
                if time.monotonic()>=self.next_blank:
                    self.next_blank=time.monotonic()+1
                    for ident,s in self.sources.items():
                        s['blank']=blank(self.image.crop(s['rect']))
                view=self.image.crop(self.sources[self.selected]['rect']) if self.selected in self.sources else self.image.crop(self.rect)
                view.thumbnail((max(1,self.preview.winfo_width()),max(1,self.preview.winfo_height())))
                self.preview.image=ImageTk.PhotoImage(view);self.preview.configure(image=self.preview.image,text='')
        except queue.Empty:pass
        for ident,s in self.sources.items():
            state='No video' if s['blank'] else 'Available'
            if not s['enabled']:state+=' · disabled'
            elif self.stop.is_set():state='Disconnected'
            elif not self.sharestop.is_set() and s['relay']:state+=' · '+s['relay']
            self.table.item(ident,values=(ident,s['name'],state,s['sent']))
        self.r.after(80,self.poll)

if __name__=='__main__':
    r=tk.Tk();app=App(r)
    def close():app.disconnect();r.destroy()
    r.protocol('WM_DELETE_WINDOW',close);r.mainloop()
