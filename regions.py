"""Interactive overlay. Annotation pixels never enter the measured data."""
from tkinter import font
from PIL import ImageTk
from metrics import ROLES

COLORS=('#57eee0','#ffcf69','#98baff','#ff9bc3')

def moved(rect,dx,dy,w,h,resize=False):
    x,y,a,b=rect
    if resize:
        return [x,y,min(w-x,max(2,a+dx)),min(h-y,max(2,b+dy))]
    return [min(w-a,max(0,x+dx)),min(h-b,max(0,y+dy)),a,b]

def label_box(x,y,width,height,used):
    w=min(70,width)
    x=max(0,min(width-w,x))
    y=max(0,min(height-21,y-22))
    for k in range(1+len(used)*2):
        top=y+((k+1)//2)*23*(1 if k%2 else -1)
        if top<0 or top+21>height:continue
        if all(x+w<=a or x>=c or top+21<=b or top>=d for a,b,c,d in used):
            return (x,top,x+w,top+21)
    return (x,y,x+w,y+21)

class Overlay:
    def __init__(self,app):
        self.app=app
        self.c=c=app.canvas
        self.drag=None
        self.font=font.Font(family='Segoe UI',size=-13,weight='bold')
        c.bind('<Configure>',lambda e:self.draw())
        c.bind('<Button-1>',self.press)
        c.bind('<B1-Motion>',self.move)
        c.bind('<ButtonRelease-1>',self.release)
        c.bind('<Motion>',self.hover)
        c.bind('<Escape>',self.cancel)

    def draw(self):
        a,c=self.app,self.c
        if not a.report:return
        self.drag=None
        i=a.choice.current()
        im=a.pics[i].copy()
        w,h=max(1,c.winfo_width()),max(1,c.winfo_height())
        if not i:
            # Fit using the source aspect ratio, including letterbox padding.
            H,W=a.a.shape[:2]
            scale=min(w/W,h/H)
            im=im.resize((max(1,round(W*scale)),max(1,round(H*scale))))
            self.sx,self.sy=im.width/W,im.height/H
        self.photo=ImageTk.PhotoImage(im)
        self.x0,self.y0=max(0,(w-im.width)//2),max(0,(h-im.height)//2)
        c.delete('all')
        c.config(scrollregion=(0,0,max(w,im.width),max(h,im.height)),cursor='arrow')
        c.xview_moveto(0);c.yview_moveto(0)
        c.create_image(self.x0,self.y0,image=self.photo,anchor='nw')
        self.boxes=[];self.labels=[]
        if not i:self.paint(a.rects)

    def paint(self,rects):
        c=self.c
        c.delete('zone')
        self.boxes=[];self.labels=[]
        for i,(x,y,w,h) in enumerate(rects):
            x=self.x0+x*self.sx;y=self.y0+y*self.sy
            r=x+w*self.sx;b=y+h*self.sy
            self.boxes.append((x,y,r,b))
            c.create_rectangle(x,y,r,b,outline='#101a27',width=4,tags='zone')
            c.create_rectangle(x,y,r,b,outline=COLORS[i],width=2,tags='zone')
            c.create_rectangle(r-7,b-7,r,b,fill=COLORS[i],outline='#101a27',tags='zone')
        for i,(x,y,r,b) in enumerate(self.boxes):
            label=label_box(x,y,c.winfo_width(),c.winfo_height(),self.labels)
            self.labels.append(label)
            l,t,u,v=label
            c.create_line(x,y,l+4,v-2,fill=COLORS[i],tags='zone')
            c.create_rectangle(*label,fill=COLORS[i],outline='#101a27',tags='zone')
            c.create_text((l+u)/2,(t+v)/2,text=ROLES[i],fill='#101a27',font=self.font,tags='zone')

    def hit(self,e):
        if not self.app.report or self.app.choice.current():return None
        for i,(x,y,r,b) in enumerate(self.labels):
            if x<=e.x<=r and y<=e.y<=b:return (i,False)
        for i in reversed(range(len(self.boxes))):
            x,y,r,b=self.boxes[i]
            if r-9<=e.x<=r+4 and b-9<=e.y<=b+4:return (i,True)
            if x-3<=e.x<=r+3 and y-3<=e.y<=b+3:return (i,False)
        return None

    def hover(self,e):
        hit=self.hit(e)
        self.c.configure(cursor=('size_nw_se' if hit[1] else 'fleur') if hit else 'arrow')

    def press(self,e):
        if self.app.choice.current():
            self.c.scan_mark(e.x,e.y)
            return
        hit=self.hit(e)
        if hit and not self.app.busy and not self.app.rec.waiting:
            self.c.focus_set()
            self.drag=(*hit,e.x,e.y)

    def move(self,e):
        if self.app.choice.current():
            self.c.scan_dragto(e.x,e.y,gain=1)
            return
        if self.drag is None:return
        i,resize,x,y=self.drag
        cur=self.app.rects.copy()
        h,w=self.app.a.shape[:2]
        cur[i]=moved(cur[i],round((e.x-x)/self.sx),round((e.y-y)/self.sy),w,h,resize)
        self.app.set_box(i,cur[i])
        self.paint(cur)

    def cancel(self,e):
        if self.drag is not None:
            i=self.drag[0]
            self.app.set_box(i,self.app.rects[i])
            self.drag=None
            self.paint(self.app.rects)

    def release(self,e):
        if self.drag is None:return
        self.move(e)
        self.drag=None
        self.app.analyze()
