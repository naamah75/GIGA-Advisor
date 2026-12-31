import hashlib
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk,scrolledtext,messagebox

from recorder import request,target,changes,describe

class SessionPanel:
    def __init__(self,app,loader):
        self.app,self.loader=app,loader
        self.snapshot=app.m['sessionState']
        self.live=None
        self.timeline=[]
        self.until=0
        self.waiting=False
        self.out=queue.Queue()
        self.cancel=threading.Event()
        self.auto=tk.BooleanVar()
        self.follow=tk.BooleanVar()
        self.unavailable=False
        self.persist=tk.BooleanVar()
        self.project=tk.StringVar()
        self.status=tk.StringVar(value='Cronologia acquisita con i pixel. Registrazione continua spenta.')
        self.tab=ttk.Frame(app.book,padding=6)
        app.book.insert(1,self.tab,text='Session Recorder')
        row=ttk.Frame(self.tab);row.pack(fill='x')
        ttk.Checkbutton(row,text='Registra tutte le viste · 10 s',variable=self.auto,command=self.toggle).pack(side='left')
        ttk.Button(row,text='Leggi ora',command=lambda:self.read(False)).pack(side='left')
        ttk.Button(row,text='Ferma',command=self.stop).pack(side='right')
        ttk.Label(self.tab,textvariable=self.status,wraplength=550,foreground='#135f69').pack(anchor='w',pady=4)
        views=ttk.Frame(self.tab);views.pack(fill='x')
        self.views=ttk.Combobox(views,state='readonly')
        self.views.pack(side='left',expand=True,fill='x')
        ttk.Button(views,text='Analizza vista',command=self.switch).pack(side='left')
        line=ttk.Frame(self.tab);line.pack(fill='x')
        ttk.Checkbutton(line,text='Salva diario',variable=self.persist,command=self.storage).pack(side='left')
        self.name=ttk.Entry(line,textvariable=self.project,width=17);self.name.pack(side='left',expand=True,fill='x')
        ttk.Button(line,text='Archivio',command=self.archive).pack(side='left')
        ttk.Button(line,text='Elimina',command=self.erase).pack(side='left')
        self.details=tk.BooleanVar(value=False)
        ttk.Checkbutton(self.tab,text='Mostra parametri ed espressioni',variable=self.details,command=self.display).pack(anchor='w',pady=3)
        self.text=scrolledtext.ScrolledText(self.tab,wrap='word',font=('Consolas',10),width=62,height=18,padx=10,pady=8)
        self.text.pack(fill='both',expand=True,pady=5)
        self.accept(self.snapshot)
        app.root.after(200,self.poll)

    def file(self):
        key=self.project.get().strip()
        if not key:raise ValueError('Inserisci prima il nome del progetto.')
        return self.app.session.parent/('session-'+hashlib.sha256(key.encode()).hexdigest()+'.jsonl')

    def storage(self):
        if self.persist.get():
            try:
                self.file()
                for row in self.live['rows']:
                    self.save(dict(when=self.live['when'],origin=self.app.session.name,row=row,event='Inizio salvataggio'))
            except (OSError,ValueError) as e:
                self.persist.set(False);self.status.set(str(e))
        self.name.configure(state='disabled' if self.persist.get() else 'normal')

    def save(self,event):
        with self.file().open('a',encoding='utf8') as f:
            f.write(json.dumps(event,ensure_ascii=False)+'\n')

    def erase(self):
        try:
            p=self.file()
            if messagebox.askyesno('Archivio','Eliminare il diario locale di questo progetto? Le viste resteranno invariate.'):
                self.persist.set(False);self.storage()
                p.unlink(missing_ok=True)
                self.status.set('Archivio eliminato. Salvataggio disattivato.')
        except (ValueError,OSError) as e:self.status.set(str(e))

    def archive(self):
        try:
            with self.file().open(encoding='utf8') as f:
                events=[json.loads(line) for line in f if line.strip()]
            if not events:raise ValueError('Nessuna registrazione.')
            win=tk.Toplevel(self.app.root);win.title('Archivio locale · solo consultazione')
            select=ttk.Combobox(win,state='readonly',width=94,values=[
                f"{i+1} · {time.strftime('%d/%m/%Y %H:%M:%S',time.localtime(e['when']/1000))} · {e['origin']} · {e['row']['name']} · rev {e['row']['index']}"
                for i,e in enumerate(events)])
            select.pack(fill='x')
            box=scrolledtext.ScrolledText(win,width=92,height=30,wrap='word');box.pack(fill='both',expand=True)
            def show(*args):
                e=events[select.current()]
                s=dict(when=e['when'],target=e['row']['uid'],rows=[e['row']])
                box.configure(state='normal');box.delete('1.0','end')
                box.insert('end','STORICO · non usato per la diagnosi corrente\n'+e['event']+'\n'+describe(s))
                box.configure(state='disabled')
            select.bind('<<ComboboxSelected>>',show);select.current(len(events)-1);show()
        except (ValueError,OSError,KeyError,TypeError) as e:self.status.set('Archivio non disponibile. '+str(e))

    def accept(self,state):
        before=self.live
        self.live=state
        self.views.configure(values=[r['name'] for r in state['rows']])
        self.views.current(state['rows'].index(target(state)))
        changed=changes(before,state) if before else ['Prima lettura della vista']
        if not changed and before['rows']==state['rows'] and before['target']==state['target']:return
        for row in state['rows']:
            if before and row in before['rows']:continue
            event=dict(when=state['when'],origin=self.app.session.name,row=row,event=' / '.join(changed))
            self.timeline.append(event)
            if self.persist.get():
                try:self.save(event)
                except OSError as e:
                    self.persist.set(False);self.storage();self.status.set(str(e))
        self.timeline=self.timeline[-100:]
        if target(self.snapshot)!=target(state):
            self.app.notice.set('Cronologia cambiata. Misure precedenti. Premi Aggiorna da PI per rileggere i pixel.')
        elif before and target(before)!=target(state):
            self.app.notice.set('Cronologia coerente con la lettura. Usa Aggiorna da PI per verificare anche i pixel.')
        self.display()

    def display(self):
        state=self.live
        log=[]
        for e in reversed(self.timeline[-10:]):
            line=time.strftime('%H:%M:%S',time.localtime(e['when']/1000))+'  '+e['event']
            if line not in log:log.append(line)
        s='\n'.join(log)+'\n\n'+describe(state,self.details.get())
        self.text.configure(state='normal');self.text.delete('1.0','end')
        self.text.insert('end',s);self.text.configure(state='disabled')

    def toggle(self):
        if self.auto.get() or self.follow.get():
            self.until=time.monotonic()+4*3600
            self.next=0
            self.read(False,selected_only=not self.auto.get())
        else:self.stop()

    def stop(self):
        self.auto.set(False);self.follow.set(False)
        self.cancel.set()
        self.status.set('Registrazione ferma. Ultima lettura conservata nella finestra.')

    def switch(self):
        i=self.views.current()
        if i>=0:self.read(True,self.live['rows'][i]['uid'])

    def read(self,pixels,uid=None,selected_only=False):
        if self.waiting or self.app.busy:
            self.app.status.set('Lettura o analisi in corso. Riprova a breve.')
            return
        self.waiting=True
        self.cancel=threading.Event()
        m=self.app.m
        if uid:
            m=dict(m,sessionState=dict(m['sessionState'],target=uid))
        self.status.set('Lettura pixel e cronologia…' if pixels else 'Lettura cronologia…')
        if pixels:self.app.status.set('Aggiornamento dalla vista fissata…')
        def worker():
            try:
                data=request(self.app.session,m,pixels,self.cancel,self.loader,selected_only=selected_only)
                self.out.put((pixels,data,None))
            except Exception as exc:self.out.put((pixels,None,exc))
        threading.Thread(target=worker,daemon=True).start()

    def poll(self):
        self.app.root.after(200,self.poll)
        now=time.monotonic()
        enabled=self.auto.get() or self.follow.get()
        if enabled and now>=self.until:
            self.stop();return
        if not self.waiting:
            if (enabled and now>=self.next and not self.app.busy and self.app.overlay.drag is None
                    and self.app.root.grab_current() is None):
                self.read(False,selected_only=not self.auto.get())
            return
        try:pixels,data,error=self.out.get_nowait()
        except queue.Empty:return
        self.waiting=False
        self.next=now+10
        if self.cancel.is_set():return
        if error:
            self.unavailable=True
            self.app.notice.set('Collegamento interrotto. Diagnosi storica. Riprova Aggiorna da PI.')
            self.stop();self.status.set(str(error));self.app.log(str(error))
            return
        self.unavailable=False
        self.status.set(time.strftime('%H:%M:%S')+(' · registrazione attiva' if enabled else ' · lettura completata'))
        if pixels:
            self.snapshot=data[0]['sessionState']
            # A pixel refresh covers only the target. Other views have not necessarily closed.
            ids={r['uid'] for r in self.snapshot['rows']}
            others=[r for r in self.live['rows'] if r['uid'] not in ids]
            self.accept(dict(self.snapshot,rows=self.snapshot['rows']+others))
            self.app.reload(data)
        else:
            self.accept(data)
            if self.follow.get() and target(self.snapshot)!=target(data):
                self.read(True)
