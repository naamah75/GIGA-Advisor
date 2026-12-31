import json, hashlib, math


import numpy as np
from PIL import Image, ImageFilter

ROLES=['Fondo','Debole','Bordo','Nucleo']
def identity(m, data):
    return [m[k] for k in ('instance','pid','view','revision','parentRevision','x','y','width','height')]+[hashlib.sha256(data).hexdigest()]

def recipe(s):
    if not s:
        return 'Ricetta assente. Collega manualmente mix, canali e stelle.'
    try:
        r=json.loads(s)['recipe']
        ids,mat=r['ids'],r['matrix']
        assert isinstance(ids,list) and len(mat)==3
        lines=[]
        for c,row in zip('RGB',mat):
            assert len(row)==len(ids)
            terms=[]
            for name,k in zip(ids,row):
                assert math.isfinite(k)
                if k: terms.append(f'{k:g} × {name or "?"}')
            lines.append(c+' = '+(' + '.join(terms) or '0'))
        return '\n'.join(lines)+'\nPrima di offset, compensazioni e finitura.'
    except Exception:
        return 'Matrice non interpretabile. Verifica la ricetta originale.'

def validate(rect,w,h):
    x,y,a,b=rect
    if min(x,y)<0 or min(a,b)<2 or x+a>w or y+b>h:
        raise ValueError(f'Regione fuori campo o troppo piccola ({w} × {h})')
    return np.s_[y:y+b,x:x+a]

def mad(x):
    return float(np.median(np.abs(x-np.median(x)))) if x.size else None

def fine(x,mask=None):
    diff=np.diff(x,axis=1)
    if mask is not None: diff=diff[mask[:,1:] & mask[:,:-1]]
    return 255*1.4826*mad(diff)/math.sqrt(2) if diff.size else None

def defaults(data):
    h,w,_=data.shape
    n=min(256,w,h,max(2,min(w,h)//3))

    cells=[]
    for y in np.linspace(0,h-n,6,dtype=int):
        for x in np.linspace(0,w-n,6,dtype=int):
            cells.append((np.median(data[y:y+n:5,x:x+n:5].max(2)),int(x),int(y)))
    cells.sort()
    return [[x,y,n,n] for _,x,y in [cells[1],cells[15],min(cells,key=lambda t:t[1]+abs(t[2]-h/2)),cells[-1]]]

def field_stats(data,sample):
    # Compare low percentiles in matching strips across the field.
    # A coherent change is a warning, not a classification of astrophysical signal.
    plane=sample.mean(axis=2)
    result={'pixel':int(data.shape[0]*data.shape[1]),
            'neri':int(np.count_nonzero((data<=0).any(2))),
            'saturi':int(np.count_nonzero((data>=1).any(2))),
            'p50':float(np.median(plane)),'p99':float(np.percentile(plane,99))}
    if min(plane.shape)>=80:
        grid=np.array([[np.percentile(tile,20) for tile in np.array_split(row,5,axis=1)]
                       for row in np.array_split(plane,5)])
        for label,lines in [('orizzontale',grid),('verticale',grid.T)]:
            delta=lines[:,-1]-lines[:,0]
            slope=float(np.median(delta))
            agree=(np.sign(np.diff(lines,axis=1))==np.sign(slope)).sum(axis=1)
            if (agree>=3).sum()>=4 and abs(slope)>abs(result.get('dislivello',0)):
                result.update(asse=label,dislivello=slope)
    return result

def measure(data,rects):
    h,w,n=data.shape
    names='RGB' if n==3 else 'K'
    sample=data[::max(1,h//512),::max(1,w//512)]
    baseline=np.percentile(sample,35,axis=(0,1))
    result={'campo':field_stats(data,sample),'statistiche_min_mediana_max':{c:[float(x.min()),float(np.median(x)),float(x.max())] for c,x in zip(names,data.transpose(2,0,1))},'regioni':{}}
    for role,rect in zip(ROLES,rects,strict=True):
        result['regioni'][role]=region_stats(data,rect,role,baseline,names)
    # Independently corroborate the dominant band on disjoint dark patches.
    if n==3 and min(w,h)>=192:
        x,y,rw,rh=rects[0]
        size=min(128,w//2,h//2)
        candidates=[]
        for yy in np.linspace(0,h-size,5,dtype=int):
            for xx in np.linspace(0,w-size,5,dtype=int):
                if xx<x+rw and x<xx+size and yy<y+rh and y<yy+size:continue
                level=np.median(data[yy:yy+size:4,xx:xx+size:4].max(2))
                candidates.append((level,int(xx),int(yy)))
        controls=[]
        for _,xx,yy in sorted(candidates)[:10]:
            if any(abs(xx-c['xywh'][0])<size and abs(yy-c['xywh'][1])<size for c in controls):continue
            zone=region_stats(data,[xx,yy,size,size],'Fondo',baseline,names)
            if not zone['insufficiente']:
                controls.append(dict(xywh=zone['xywh'],copertura=zone['copertura'],fine={k:zone[k]['fine'] for k in names}))
            if len(controls)>=3:break
        result['controlli']=controls
    return result

def region_stats(data,rect,role,baseline,names):
    h,w,_=data.shape
    a=data[validate(rect,w,h)]
    med=np.median(a,axis=(0,1))
    sigma=np.maximum(1e-8,np.array([fine(x)/255 for x in a.transpose(2,0,1)]))
    peak=((a>=1)|(a>med+5*sigma)).any(2)
    stars=np.asarray(Image.fromarray(peak.astype('uint8')).filter(ImageFilter.MaxFilter(5)))>0
    mask=~stars if role=='Fondo' else (a<1).all(2)
    if role=='Fondo':
        # Exclude bright patches independently in each band, including red-only signal.
        for y in range(0,len(a),16):
            for x in range(0,a.shape[1],16):
                sl=np.s_[y:y+16,x:x+16]
                if (np.median(a[sl],axis=(0,1))>np.minimum(med+.5*sigma,baseline+1.5*sigma)).any():
                    mask[sl]=False
    count=int(mask.sum())
    pairs=int((mask[:,1:]&mask[:,:-1]).sum())
    block=16
    bh,bw=np.array(mask.shape)//block
    def tiles(z):
        return z[:bh*block,:bw*block].reshape(bh,block,bw,block).sum((1,3))
    weights=tiles(mask)
    ok=weights>=128
    region={'xywh':rect,'copertura':round(count/mask.size,4),'coppie':pairs,
            'saturi':int((a>=1).any(2).sum()),'insufficiente':pairs<512 or count<.25*mask.size or int(ok.sum())<4}
    for c,z in zip(names,a.transpose(2,0,1)):
        values=z[mask]
        means=tiles(z*mask)[ok]/weights[ok]
        region[c]={'mediana':float(np.median(values)) if count else None,
                   'contrasto90_10':float(np.ptp(np.percentile(values,[10,90]))) if count else None,
                   'fine':fine(z,mask),'verticale':fine(z.T,mask.T),
                   'scala16':255*1.4826*mad(means) if means.size else None}
    return region

def render(data,rects):
    # Linked display curve, never applied to the source samples.
    lo,hi=np.percentile(data[::5,::5],[.2,99.9])
    hi=max(hi,lo+1e-6)
    def frame(a):
        u=np.clip((a.astype('float32')-lo)/(hi-lo),0,1)
        return Image.fromarray((255*np.sqrt(u)).astype('uint8').squeeze()).convert('RGB')
    h,w,_=data.shape
    stride=max(1,math.ceil(max(w,h)/1100))
    field=frame(data[::stride,::stride])
    crops=[frame(data[validate(r,w,h)]) for r in rects]
    return [field]+crops,f'√ lineare normalizzata [{lo:.6g}, {hi:.6g}], RGB collegati · campo 1:{stride}, ritagli 1:1'

def diagnose(result,tools):
    bg=result['regioni']['Fondo']
    channels=[k for k in 'RGBK' if k in bg]
    if bg['insufficiente']:
        return 'Fiducia bassa. Fondo insufficiente. Sposta o amplia la regione prima di intervenire. Rischio di includere emissione diffusa. Confronta la copertura in due zone.'
    c=max(channels,key=lambda k:bg[k]['fine'])
    f=bg[c]['fine']
    if f<1e-6: return 'Grana orizzontale non rilevata. Nessun filtro consigliato. Verifica a 1:1 una seconda zona e possibili bande verticali.'
    coarse=bg[c]['scala16']
    if coarse>4*f:
        return (f'In {c} le variazioni a 16 px superano di oltre quattro volte la grana fine. '
                'Possibile gradiente o emissione diffusa. Fiducia bassa nella stima del rumore. '
                'Prima di filtrare, confronta due fondi più uniformi con la stessa STF.')
    dominant=len(channels)>1 and f>1.3*np.median([bg[k]['fine'] for k in channels])
    why=(f'{c} prevale. Un guadagno del canale potrebbe amplificare la grana.' if dominant else 'Grana rilevabile, senza chiara prevalenza di un canale.')
    why+=(' Variazioni a 16 px importanti. Possibile segnale diffuso o gradiente. Rivedi il fondo.' if coarse>f*.35 else ' Le medie a 16 px variano meno della grana fine.')
    why+=' Fiducia media sul confronto, bassa sulla causa. STF e correlazioni possono cambiare la percezione.'
    if not tools.get('Convolution'): return why+' Convolution non rilevato. Limita la prova al confronto delle regioni.'
    target='solo '+c+' estratto su copia, mantenendo gli altri canali identici' if dominant else 'una preview su copia'
    return why+f'\nProva manuale su {target}. Convolution parametrica, sigma 0,7 px, shape 2, aspect ratio 1. Maschera bianca solo sul cielo verificato, nera su stelle, aloni, nucleo e filamenti anche solo SII. Evita un secondo denoise automatico.\nRischio di perdere trama e colore. Confronta con originale a 1:1 con stessa STF. Controlla differenza RGB nel nucleo, contrasto e mediane sulle zone deboli, nessuna nuova saturazione. Scarta se spariscono dettagli.'
