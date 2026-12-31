from pathlib import Path
import json, sys, time, threading, queue, hashlib
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from metrics import np, ROLES, measure, render, defaults, identity, recipe, diagnose
from PIL import ImageTk
from provider import QUESTIONS, topic, payload, ask, expired
from recorder import advice, target, active, NOISE
from session_ui import SessionPanel

def load(job):
    if (job.resolve().parent.parent != (Path.home()/'AppData/Local/GIGA-Advisor').resolve()
            or not job.name.isdigit()):
        raise ValueError('Cartella di acquisizione non valida')
    raw=job/'pixels.raw'
    meta=job/'context.json'
    try:
        m=json.loads(meta.read_text(encoding='utf-8-sig'))
        a=np.fromfile(raw,dtype='<f8').reshape(m['channels'],m['height'],m['width'])
        if not np.isfinite(a).all(): raise ValueError('Campioni non finiti')
        return m,a.transpose(1,2,0),identity(m,a)
    finally:
        raw.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)

def fmt(x):
    return '—' if x is None else f'{x:.4f}'

def summary(m,r,key):
    lines=['  Zona       Canale    Fine    16 px    Mediana   P90−10    Copertura   Saturi']
    for name,row in r['regioni'].items():
        for c in 'RGBK':
            if c in row:
                b=row[c]
                lines.append(f"{name:>8}         {c}  {fmt(b['fine']):>7}  {fmt(b['scala16']):>7}    {fmt(b['mediana']):>7}   {fmt(b['contrasto90_10']):>7}     {row['copertura']:>6.1%}   {row['saturi']:>6}")
        if row['insufficiente']: lines.append('  ⚠ Pochi campioni affidabili in '+name)
    extra={'grana':'','stelle':'Conta i pixel saturi per zona e controlla i bordi stellari sui ritagli. La maschera del fondo esclude anche i picchi.',
           'stretch':'STF agisce sul display. Non dedurre lo stretch dei pixel dalla sola STF. Controlla History Explorer.',
           'colore':'Confronta le mediane R/G/B delle stesse zone prima e dopo. Su mono il colore non è misurabile.',
           'strutture':'Confronta P90−10 in Debole e Fondo. Un eccesso può indicare emissione. Controlla la continuità a 1:1.'}
    prior=any(s['id'] in NOISE|{'Convolution'} for s in active(target(m['sessionState'])))
    measured=diagnose(r,m['tools'])
    if prior and '\nProva manuale' in measured:
        measured=measured.split('\nProva manuale')[0]+'\nPrima di un altro filtro confronta la versione precedente in History Explorer su copia. Controlla contrasto, colore e struttura debole a 1:1.'
    return QUESTIONS[key]+'\n\n'+advice(m['sessionState'])+'\n'+extra[key]+'\n'+measured+'\n\n'+'\n'.join(lines)+'\n\nFine e 16 px in livelli ×255. Mediana e contrasto in unità campione.\nOrigine locale in alto a sinistra. Maschera stelle + segnale esteso solo nel fondo. Saturi esclusi ovunque.'

class App:
    def __init__(self,root,job):
        self.root=root
        self.job=job
        self.m,self.a,self.ident=load(job)
        m=self.m
        self.events=queue.Queue()
        self.busy=False
        self.report=None
        self.session=job.parent
        self.marker=self.session/'last.json'
        prev=json.loads(self.marker.read_text()) if self.marker.exists() else None
        tmp=job/'last.tmp'
        tmp.write_text(json.dumps(self.ident))
        tmp.replace(self.marker)
        try: job.rmdir()
        except OSError: pass
        root.title('GIGA Advisor  ·  '+m['view']+'  |  NAAMAH Systems')
        root.geometry('1120x790')
        root.minsize(910,630)
        root.option_add('*Font','{Segoe UI} 10')
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('TButton',padding=(10,6))
        style.configure('Go.TButton',background='#135f69',foreground='white')
        style.map('Go.TButton',background=[('active','#207986')])
        self.title=tk.StringVar()
        tk.Label(root,textvariable=self.title,bg='#10203a',fg='#85f0df',font=('Segoe UI',13,'bold'),anchor='w',pady=12).pack(fill='x')
        self.notice=tk.StringVar(value=('Vista o dati cambiati rispetto alla lettura precedente. ' if prev and prev!=self.ident else '')+'Sola lettura. Aggiorna da PI rilegge pixel e cronologia della vista fissata.')
        ttk.Label(root,textvariable=self.notice,foreground='#98451d',padding=5).pack(fill='x')
        bar=ttk.Frame(root,padding=6);bar.pack(fill='x')
        self.question=ttk.Combobox(bar,values=list(QUESTIONS.values()))
        self.question.current(0)
        self.question.pack(side='left',fill='x',expand=True)
        for label,cmd in [('Aggiorna da PI',lambda:self.rec.read(True)),('Analizza',self.analyze),('Rivedi invio a Codex',self.review),('Annulla',self.stop)]:
            ttk.Button(bar,text=label,command=cmd,style='Go.TButton' if label=='Analizza' else 'TButton').pack(side='left',padx=3)
        self.status=tk.StringVar()
        ttk.Label(root,textvariable=self.status,padding=6,foreground='#135f69').pack(side='bottom',fill='x')
        layout=ttk.Panedwindow(root,orient='horizontal');layout.pack(fill='both',expand=True,padx=8)
        left=ttk.Frame(layout);layout.add(left,weight=2)
        self.book=ttk.Notebook(layout);layout.add(self.book,weight=3)
        self.pages=[]
        for title in ['Diagnosi','Origine e STF','Monitor']:
            page=scrolledtext.ScrolledText(self.book,wrap='word',font=('Consolas',10),padx=12,pady=10,width=78,height=26)
            self.book.add(page,text=title);self.pages.append(page)
        self.memory=ttk.Frame(self.book,padding=10)
        self.book.add(self.memory,text='Associazioni')
        self.memory_ui()
        self.choice=ttk.Combobox(left,state='readonly',values=['Campo']+ROLES)
        self.choice.current(0);self.choice.pack(fill='x')
        self.choice.bind('<<ComboboxSelected>>',lambda e:self.draw())
        self.canvas=tk.Canvas(left,width=410,height=320,bg='#0a1321',highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self.draw())
        self.canvas.bind('<Button-1>',lambda e:self.canvas.scan_mark(e.x,e.y))
        self.canvas.bind('<B1-Motion>',lambda e:self.canvas.scan_dragto(e.x,e.y,gain=1))
        self.curve=tk.StringVar()
        ttk.Label(left,textvariable=self.curve,wraplength=390).pack()
        grid=ttk.Frame(left,padding=6);grid.pack()
        self.boxes=[]
        for i,k in enumerate(['Conferma zone','X','Y','Larg.','Alt.']): ttk.Label(grid,text=k).grid(row=0,column=i)
        for i,(name,rect) in enumerate(zip(ROLES,defaults(self.a))):
            ttk.Label(grid,text=f'{i+1}  {name}').grid(row=i+1,column=0,sticky='w')
            row=[]
            for j,value in enumerate(rect):
                e=ttk.Entry(grid,width=7);e.insert(0,value);e.grid(row=i+1,column=j+1,padx=2,pady=2);row.append(e)
            self.boxes.append(row)
        self.rec=SessionPanel(self,load)
        self.header()
        self.log(f"PJSR getSamples · {m['captureMs']} ms · revisione {m['revision']} · {m['channels']} canali · OK")
        self.root.after(200,self.poll)
        self.analyze()

    def header(self):
        m=self.m
        self.root.title('GIGA Advisor 0.2.0  ·  '+m['view']+'  |  NAAMAH Systems')
        self.title.set(f"  GIGA  /  ADVISOR     •     PI {m['instance']}     {m['view']}    {m['width']} × {m['height']}    {'RGB' if m['channels']==3 else 'Mono'}    {m['bits']} bit    rev. {m['revision']}     {self.ident[-1][:12]}")
        details={k:v for k,v in m.items() if k not in ('exe','sessionState')}
        self.write(1,'Linearità incerta. STF di visualizzazione, non prova di stretch applicato.\n'+recipe(m.get('recipe'))+
                   '\nCronologia PJSR nella scheda Session Recorder. HISTORY contiene solo frammenti FITS.\n'+json.dumps(details,indent=2,ensure_ascii=False)+'\nSHA-256 '+self.ident[-1])

    def reload(self,data):
        old=self.a.shape
        self.m,self.a,self.ident=data
        tmp=self.session/('last-'+str(time.time_ns())+'.tmp')
        tmp.write_text(json.dumps(self.ident))
        tmp.replace(self.marker)
        self.report=None
        self.canvas.delete('all')
        self.header()
        self.notice.set('Istantanea aggiornata. Usa Aggiorna da PI per leggere le modifiche successive.')
        if old!=self.a.shape:
            for entries,rect in zip(self.boxes,defaults(self.a)):
                for e,v in zip(entries,rect):
                    e.delete(0,'end');e.insert(0,v)
        self.analyze()

    def memory_ui(self):
        f=self.memory
        self.keep=tk.BooleanVar()
        ttk.Checkbutton(f,text='Abilita memoria locale per nome progetto',variable=self.keep).pack(anchor='w')
        self.project=ttk.Entry(f);self.project.pack(fill='x')
        ttk.Label(f,text='Annota data e origine del progetto salvato, sorgenti associate, matrice, PixelMath e stelle. Queste note restano locali e non attestano la vista corrente.',wraplength=480).pack(pady=8)
        self.notes=tk.Text(f,height=12,width=40,wrap='word');self.notes.pack(fill='both',expand=True)
        def action(op):
            name=self.project.get().strip()
            if not name or (op!='Cancella' and not self.keep.get()):
                return self.status.set('Specifica il progetto e abilita la memoria per leggere o salvare.')
            p=self.session.parent/('memo-'+hashlib.sha256(name.encode()).hexdigest()+'.txt')
            if op=='Salva': p.write_text(self.notes.get('1.0','end-1c'),encoding='utf8')
            else:
                self.notes.delete('1.0','end')
                if op=='Cancella': p.unlink(missing_ok=True)
                elif p.exists(): self.notes.insert('end',p.read_text(encoding='utf8'))
            self.status.set(op+' · memoria locale')
        for k in ['Salva','Carica','Cancella']:
            ttk.Button(f,text=k,command=lambda k=k:action(k)).pack(side='left')

    def write(self,i,s,append=False):
        page=self.pages[i];page.config(state='normal')
        if not append: page.delete('1.0','end')
        page.insert('end',s);page.config(state='disabled')

    def log(self,s):
        self.status.set(s);self.write(2,time.strftime('%H:%M:%S')+'  '+s+'\n\n',True)

    def draw(self):
        if not self.report:return
        i=self.choice.current()
        im=self.pics[i].copy()
        c=self.canvas
        w,h=c.winfo_width(),c.winfo_height()
        if not i: im.thumbnail((max(1,w),max(1,h)))
        self.photo=ImageTk.PhotoImage(im)
        c.delete('all');c.config(scrollregion=(0,0,max(w,im.width),max(h,im.height)))
        c.xview_moveto(0);c.yview_moveto(0)
        c.create_image(max(w,im.width)//2,max(h,im.height)//2,image=self.photo)

    def inputs(self):
        return topic(self.question.get()),[[int(e.get()) for e in row] for row in self.boxes]

    def analyze(self):
        if self.busy or self.rec.waiting:return
        if self.rec.unavailable or target(self.rec.live)!=target(self.rec.snapshot):return self.rec.read(True)
        try: self.key,self.rects=self.inputs()
        except ValueError as ex:return self.log(str(ex))
        self.report=None
        self.canvas.delete('all')
        self.write(0,'Misura delle quattro regioni…')
        self.book.select(0)
        def local():
            r=measure(self.a,self.rects)
            expired(self.clock,self.cancel)
            return r,render(self.a,self.rects)
        self.start('Locale',local)

    def start(self,label,fn):
        self.busy=True
        self.cancel=threading.Event()
        self.clock=time.monotonic()
        self.label=label
        self.log(label+' · '+self.key+' · '+str(self.rects))
        def task():
            try:
                value=fn()
                expired(self.clock,self.cancel)
                self.events.put((value,None))
            except Exception as ex:self.events.put((None,ex))
        threading.Thread(target=task,daemon=True).start()

    def stop(self):
        if self.busy:self.cancel.set()
        self.rec.stop()

    def poll(self):
        self.root.after(250,self.poll)
        try:
            if json.loads(self.marker.read_text())!=self.ident:
                self.notice.set('Attenzione, una nuova acquisizione ha cambiato vista o revisione. Risultato storico.')
        except (ValueError,OSError):pass
        if not self.busy:return
        elapsed=time.monotonic()-self.clock
        self.status.set(f'{self.label} · {elapsed:.1f} s / 120 s')
        try: value,error=self.events.get_nowait()
        except queue.Empty:return
        self.busy=False
        done=f'{self.label} · {elapsed:.2f} s · '
        if error or self.cancel.is_set():
            msg=str(error or 'Annullato')
            if not self.report:self.write(0,msg+' · Correggi le regioni o riprova.')
            return self.log(done+msg+' · token non disponibili')
        if self.label=='Locale':
            self.report,(self.pics,curve)=value
            self.curve.set(curve)
            self.draw()
            self.write(0,summary(self.m,self.report,self.key))
            self.log(done+'OK · MAD 1 px e 16 px · verifica grana e segnale · token 0')
        else:
            answer,usage=value
            if (self.report['regioni']['Fondo']['insufficiente'] or not self.m['tools']['Convolution']
                    or any(s['id'] in NOISE|{'Convolution'} for s in active(target(self.rec.snapshot)))):
                answer['azione']='verifica regioni'
            self.write(0,'\n\nCodex · '+ ' · '.join(k+' '+answer[k] for k in ('ipotesi','fiducia','azione','priorita')),True)
            self.book.select(0)
            self.log(done+'OK · '+str(usage)+' · stima API e addebito non disponibili')

    def review(self):
        if self.busy or self.rec.waiting or not self.report:return self.status.set('Completa prima l’analisi locale.')
        if self.rec.unavailable or target(self.rec.live)!=target(self.rec.snapshot):return self.log('Aggiorna da PI prima di inviare.')
        try:
            if self.inputs()!=(self.key,self.rects):return self.log('Ripeti Analizza dopo le modifiche.')
        except ValueError:return self.log('Verifica domanda e regioni.')
        body=payload(self.m,self.report,self.key)
        dlg=tk.Toplevel(self.root);dlg.title('Consenso per una chiamata Codex · ChatGPT')
        dlg.transient(self.root);dlg.grab_set()
        ttk.Label(dlg,text='Domanda, misure e cronologia filtrata qui sotto. Nessun FITS o nome vista. Consuma quota ChatGPT.').pack(pady=8)
        t=scrolledtext.ScrolledText(dlg,height=23,width=86);t.pack(fill='both',expand=True)
        t.insert('end',json.dumps(body,ensure_ascii=False,indent=2));t.configure(state='disabled')
        attach=tk.BooleanVar()
        ttk.Checkbutton(dlg,text='Includi anche le 5 PNG visibili nel selettore (campo, fondo, debole, bordo, nucleo)',variable=attach).pack()
        def send():
            if self.rec.unavailable or self.rec.waiting or target(self.rec.live)!=target(self.rec.snapshot):
                dlg.destroy()
                return self.log('Verifica la lettura del Recorder e aggiorna prima di inviare.')
            pics=self.pics if attach.get() else []
            dlg.destroy()
            self.start('Codex',lambda:ask(body,pics,self.cancel))
        ttk.Button(dlg,text='Invia una volta',command=send).pack(side='left')
        ttk.Button(dlg,text='Annulla',command=dlg.destroy).pack(side='right')

if __name__=='__main__':
    root=tk.Tk()
    try:
        app=App(root,Path(sys.argv[1]))
        def close():
            app.stop()
            if app.busy or app.rec.waiting:root.after(300,close)
            else:root.destroy()
        root.protocol('WM_DELETE_WINDOW',close)
        root.mainloop()
    except Exception as ex:
        messagebox.showerror('GIGA Advisor',str(ex))
