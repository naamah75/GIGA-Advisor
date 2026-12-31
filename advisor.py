from pathlib import Path
import json, sys, time, threading, queue, hashlib
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from metrics import np, ROLES, measure, render, defaults, identity, recipe
from regions import Overlay
from provider import QUESTIONS, topic, payload, ask, expired
from recorder import target
from coach import plan,present,compare,can_compare,STAGES,phase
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
    return '—' if x is None else f'{x:.4g}'.replace('.',',')

def measurements(r):
    lines=['  Zona       Canale    Fine    16 px    Mediana   Contrasto   Utili   Saturi']
    for name,row in r['regioni'].items():
        for c in 'RGBK':
            if c in row:
                b=row[c]
                lines.append(f"{name:>8}         {c}  {fmt(b['fine']):>7}  {fmt(b['scala16']):>7}    {fmt(b['mediana']):>7}   {fmt(b['contrasto90_10']):>7}     {row['copertura']:>6.1%}   {row['saturi']:>6}")
        if row['insufficiente']: lines.append('  ⚠ Pochi campioni affidabili in '+name)
    if r.get('controlli'):
        lines.append('\nControlli automatici · posizione, lato e grana fine')
        for c in r['controlli']:
            x,y,w,_=c['xywh']
            lines.append(f'{x},{y} · {w} px · '+ '  '.join(f'{k} {fmt(v)}' for k,v in c['fine'].items()))
    return '\n'.join(lines)+"""

Cosa indicano questi numeri

Fine   Grana stimata tra pixel vicini. Confronta R, G e B nella stessa zona.
16 px   Variazioni su aree più grandi. Possono essere nebulosità o gradienti.
Mediana   Luminosità centrale dei campioni validi.
Contrasto   Distanza tra il 90° e il 10° percentile. Descrive quanto variano i toni.
Utili   Quota di pixel rimasti dopo le esclusioni.
Saturi   Pixel che raggiungono 1 in almeno un canale, prima delle esclusioni.

Fine e 16 px sono espressi in livelli ×255. Mediana e contrasto usano i valori dei pixel originali. R, G e B indicano rosso, verde e blu. K indica una vista monocromatica.
"""

def summary(m,r,key,delta=None):
    text=present(plan(m,r,key,delta),delta)
    if key=='libera':
        text+='\n\nPer la domanda specifica usa “Chiedi a Codex”. Questo consiglio locale è basato sui pixel e sulla cronologia.'
    return text

class App:
    def __init__(self,root,job):
        self.root=root
        self.job=job
        self.m,self.a,self.ident=load(job)
        m=self.m
        self.events=queue.Queue()
        self.busy=False
        self.report=None
        self.previous=None
        self.delta={}
        self.last_answer=''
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
        self.question=tk.Text(bar,height=2,width=28,wrap='word',font=('Segoe UI',11),padx=8,pady=4,undo=True)
        self.question.insert("1.0",QUESTIONS["auto"])
        self.question.pack(side='left',fill='x',expand=True)
        def choose(text):
            self.question.delete('1.0','end');self.question.insert('1.0',text)
            self.question.focus_set()
            if text:self.recommend()
        examples=ttk.Menubutton(bar,text='Esempi')
        menu=tk.Menu(examples,tearoff=False);examples.config(menu=menu)
        for q in QUESTIONS.values():menu.add_command(label=q,command=lambda q=q:choose(q))
        examples.pack(side='left',padx=3)
        ttk.Button(bar,text='Nuova domanda',command=lambda:choose('')).pack(side='left')
        bar=ttk.Frame(root,padding=(6,0,6,6));bar.pack(fill='x')
        for label,cmd in [('Aggiorna da PI',lambda:self.rec.read(True)),('Analisi locale',self.analyze),('Chiedi a Codex',self.review),('Misure',self.show_measures),('Annulla',self.stop)]:
            ttk.Button(bar,text=label,command=cmd,style='Go.TButton' if label=='Chiedi a Codex' else 'TButton').pack(side='left',padx=3)
        ttk.Label(bar,text='Invio solo dopo conferma',foreground='#135f69').pack(side='right',padx=6)
        self.status=tk.StringVar()
        ttk.Label(root,textvariable=self.status,padding=6,foreground='#135f69').pack(side='bottom',fill='x')
        layout=ttk.Panedwindow(root,orient='horizontal');layout.pack(fill='both',expand=True,padx=8)
        left=ttk.Frame(layout);layout.add(left,weight=2)
        self.book=ttk.Notebook(layout);layout.add(self.book,weight=3)
        self.pages=[]
        for title in ['Diagnosi','Origine e STF','Monitor']:
            page=scrolledtext.ScrolledText(self.book,wrap='word',font=('Consolas',10),padx=12,pady=10,width=78,height=26)
            self.book.add(page,text=title);self.pages.append(page)
        self.pages[0].config(font=('Segoe UI',11),spacing2=3,spacing3=5)
        self.memory=ttk.Frame(self.book,padding=10)
        self.book.add(self.memory,text='Associazioni')
        self.memory_ui()
        self.choice=ttk.Combobox(left,state='readonly',values=['Campo']+ROLES)
        self.choice.current(0);self.choice.pack(fill='x')
        self.choice.bind('<<ComboboxSelected>>',lambda e:self.draw())
        self.canvas=tk.Canvas(left,width=410,height=320,bg='#0a1321',highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.overlay=Overlay(self)
        self.curve=tk.StringVar()
        ttk.Label(left,textvariable=self.curve,wraplength=390,padding=4).pack()
        grid=ttk.Frame(left,padding=6)
        def toggle():
            if grid.winfo_manager():grid.pack_forget()
            else:grid.pack()
        ttk.Button(left,text='Coordinate e dimensioni in pixel',command=toggle).pack(pady=3)
        self.boxes=[]
        for i,k in enumerate(['Conferma zone','X','Y','Larg.','Alt.']): ttk.Label(grid,text=k).grid(row=0,column=i)
        for i,(name,rect) in enumerate(zip(ROLES,defaults(self.a))):
            ttk.Label(grid,text=f'{i+1}  {name}').grid(row=i+1,column=0,sticky='w')
            row=[]
            for j,value in enumerate(rect):
                e=ttk.Entry(grid,width=7);e.insert(0,value);e.grid(row=i+1,column=j+1,padx=2,pady=2);row.append(e)
            self.boxes.append(row)
        ttk.Button(grid,text='Applica coordinate',command=self.analyze).grid(row=5,column=0,columnspan=5)
        self.rec=SessionPanel(self,load)
        self.pages[0].tag_configure('tool',foreground='#11635e',font=('Segoe UI',15,'bold'),spacing3=4)
        self.pages[0].tag_configure('heading',foreground='#163956',font=('Segoe UI',11,'bold'),spacing1=5)
        controls=ttk.Frame(root,padding=(8,0,8,5))
        controls.pack(before=layout,fill='x')
        ttk.Label(controls,text='Fase').pack(side='left')
        self.stage=ttk.Combobox(controls,state='readonly',values=STAGES,width=19)
        self.stage.current(0);self.stage.pack(side='left',padx=6)
        self.stage.bind('<<ComboboxSelected>>',lambda e:self.recommend())
        self.phase_label=tk.StringVar()
        ttk.Label(controls,textvariable=self.phase_label,foreground='#135f69').pack(side='left')
        ttk.Checkbutton(controls,text='Consigli live · vista fissata',variable=self.rec.follow,command=self.rec.toggle).pack(side='left',padx=10)
        ttk.Button(controls,text='Ultima risposta Codex',command=self.reopen).pack(side='right')
        self.header()
        self.log(f"PJSR getSamples · {m['captureMs']} ms · revisione {m['revision']} · {m['channels']} canali · OK")
        self.root.after(200,self.poll)
        self.analyze()

    def header(self):
        m=self.m
        self.root.title('GIGA Advisor 0.4.0  ·  '+m['view']+'  |  NAAMAH Systems')
        self.title.set(f"  GIGA  /  ADVISOR     •     PI {m['instance']}     {m['view']}    {m['width']} × {m['height']}    {'RGB' if m['channels']==3 else 'Mono'}    {m['bits']} bit    rev. {m['revision']} ")
        mask=m.get('mask')
        mask_text=(f"{mask[0]} · {'attiva' if mask[1] else 'disattivata'}"+(' · invertita' if mask[2] else '')) if mask else 'nessuna'
        stf=m.get('stfEnabled')
        display='attiva' if stf is True else 'disattivata' if stf is False else 'stato non disponibile'
        self.write(1,f"Vista    {m['view']}    ·    {m['width']} × {m['height']} px\n"
                   f"Origine della selezione    X {m.get('x',0)}   Y {m.get('y',0)}\nMaschera    {mask_text}\n\n"
                   f"STF    {display}\nLa Screen Transfer Function cambia il modo in cui PixInsight mostra l’immagine. I pixel misurati restano gli stessi. La linearità dei dati è incerta.\n\n"
                   "Anteprima di Advisor\nLe quattro zone condividono la stessa curva di visualizzazione. Può apparire diversa da quella di PixInsight.\n\n"
                   "Combinazione dei canali\n"+recipe(m.get('recipe'))+
                   '\n\nStrumenti rilevati\n'+', '.join(k for k,v in m['tools'].items() if v))
        self.technical=ttk.Button(self.pages[1],text='Dati tecnici',command=self.show_technical)
        self.pages[1].config(state='normal')
        self.pages[1].insert('end','\n\n')
        self.pages[1].window_create('end',window=self.technical)
        self.pages[1].config(state='disabled')

    def detail(self,title,text):
        dlg=tk.Toplevel(self.root);dlg.title(title)
        t=scrolledtext.ScrolledText(dlg,width=93,height=31,wrap='word',font=('Consolas',10),padx=14,pady=12)
        t.pack(fill='both',expand=True);t.insert('end',text);t.config(state='disabled')
        ttk.Button(dlg,text='Chiudi',command=dlg.destroy).pack(pady=5)

    def show_measures(self):
        if not self.report:return self.status.set('Completa prima l’analisi locale.')
        self.detail('Misure · '+self.m['view']+' · rev. '+str(self.m['revision']),measurements(self.report))

    def show_technical(self):
        details={k:v for k,v in self.m.items() if k not in ('exe','sessionState')}
        self.detail('Dati tecnici locali',json.dumps(details,indent=2,ensure_ascii=False)+'\nSHA-256 '+self.ident[-1])

    def reopen(self):
        if self.last_answer:self.detail('Codex · risposta storica',self.last_answer)
        else:self.status.set('Nessuna risposta Codex in questa finestra.')

    def recommend(self):
        if self.busy or not self.report:return
        self.m['fase']=self.stage.get()
        self.key=topic(self.question.get('1.0','end-1c'))
        self.phase_label.set(phase(self.m) if self.stage.current()==0 else 'Fase indicata da te')
        self.write(0,summary(self.m,self.report,self.key,self.delta))
        page=self.pages[0]
        page.tag_add('tool','1.0','1.end')
        for head in ('Prova su copia','Come decidere','In alternativa','Rispetto alla lettura precedente'):
            pos=page.search(head,'1.0',stopindex='end')
            if pos:page.tag_add('heading',pos,pos+' lineend')
        page.yview_moveto(0)

    def reload(self,data):
        old=self.a.shape
        if data[0]['sessionState']['target']!=self.m['sessionState']['target']:
            self.stage.current(0)
        if can_compare(self.m,data[0]):self.previous=self.report
        elif self.ident!=data[2]:self.previous=None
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
        self.overlay.draw()
        self.curve.set('Trascina un riquadro o il nome per spostarlo. Trascina l’angolo in basso a destra per ridimensionarlo.' if not self.choice.current() else 'Ritaglio 1:1 · trascina per esplorare. Torna a Campo per spostare i riquadri.')

    def set_box(self,i,rect):
        for e,v in zip(self.boxes[i],rect):
            e.delete(0,'end');e.insert(0,v)

    def inputs(self):
        return topic(self.question.get('1.0','end-1c')),[[int(e.get()) for e in row] for row in self.boxes]

    def analyze(self):
        if self.busy or self.rec.waiting:return
        if self.rec.unavailable or target(self.rec.live)!=target(self.rec.snapshot):return self.rec.read(True)
        try: self.key,self.rects=self.inputs()
        except ValueError as ex:return self.log(str(ex))
        self.report=None
        self.canvas.delete('all')
        self.write(0,'Misura delle quattro regioni…')
        if not self.rec.follow.get():self.book.select(0)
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
            self.draw()
            self.delta=compare(self.previous,self.report)
            self.recommend()
            self.log(done+'OK · MAD 1 px e 16 px · verifica grana e segnale · token 0')
        else:
            answer,usage=value
            self.last_answer=('Codex · '+self.sent_question+'\n\n'+answer['risposta']+'\n\n'+
                       '\n\n'.join(title+'\n'+answer[key] for key,title in
                                   [('evidenza','Cosa emerge dai dati'),('limiti','Limiti e rischi'),('verifica','Come verificare')]))
            self.write(0,self.last_answer)
            self.book.select(0)
            self.log(done+'OK · '+str(usage)+' · stima API e addebito non disponibili')

    def review(self):
        if self.busy or self.rec.waiting or not self.report:return self.status.set('Attendi il completamento delle misure locali.')
        if self.rec.unavailable or target(self.rec.live)!=target(self.rec.snapshot):return self.log('Aggiorna da PI prima di inviare.')
        try:
            if self.inputs()[1]!=self.rects:return self.log('Applica le nuove coordinate prima di inviare.')
            body=payload(self.m,self.report,self.question.get('1.0','end-1c'),self.delta)
        except ValueError as ex:return messagebox.showwarning('Controlla la domanda',str(ex))
        dlg=tk.Toplevel(self.root);dlg.title('Consenso per una chiamata Codex · ChatGPT')
        dlg.transient(self.root);dlg.grab_set()
        ttk.Label(dlg,text='Controlla la tua domanda, le misure e la cronologia filtrata. Rimuovi dati privati. Usa quota ChatGPT.').pack(pady=8)
        t=scrolledtext.ScrolledText(dlg,height=23,width=86);t.pack(fill='both',expand=True)
        t.insert('end',json.dumps(body,ensure_ascii=False,indent=2));t.configure(state='disabled')
        attach=tk.BooleanVar()
        ttk.Checkbutton(dlg,text='Includi anche le 5 PNG visibili nel selettore (campo, fondo, debole, bordo, nucleo)',variable=attach).pack()
        def send():
            if self.rec.unavailable or self.rec.waiting or target(self.rec.live)!=target(self.rec.snapshot):
                dlg.destroy()
                return self.log('Verifica la lettura del Recorder e aggiorna prima di inviare.')
            self.sent_question=body['domanda']
            pics=self.pics if attach.get() else []
            dlg.destroy()
            self.key=topic(self.sent_question)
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
