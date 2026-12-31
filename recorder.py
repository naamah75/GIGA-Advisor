"""PixInsight read-only history, with independent timelines per view UUID."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from datetime import datetime

NOISE={'NoiseXTerminator','MultiscaleLinearTransform','TGVDenoise','ACDNR','MultiscaleMedianTransform','GREYCstoration'}
STRETCH={'HistogramTransformation','GeneralizedHyperbolicStretch','ArcsinhStretch','MaskedStretch','AdaptiveStretch','ExponentialTransformation','CurvesTransformation','StatisticalStretch'}
KNOWN=NOISE|STRETCH|{'PixelMath','Convolution','BlurXTerminator','StarXTerminator','StarNet2',
    'DynamicBackgroundExtraction','AutomaticBackgroundExtractor','GradientCorrection','StarMask',
    'ScreenTransferFunction','ColorCalibration','SpectrophotometricColorCalibration','SCNR',
    'ChannelCombination','ChannelExtraction','LocalHistogramEqualization','Deconvolution','Resample','Crop'}
PARAMS={'sigma','shape','aspectRatio','denoise','denoise_color','denoise_detail','detail','amount',
        'denoise_lf','denoise_hf','strength','rescale','truncate','useSingleExpression','createNewImage',
        'iterations','sharpen_stars','sharpen_nonstellar','adjust_star_halos','output_stars','remove_stars',
        'unscreen','auto_nonstellar_psf','correct_only','enable_color_separation','enable_frequency_separation',
        'denoise_intensity','denoise_high_freq','denoise_low_freq','frequency_scale','denoise_intensity_high_freq',
        'denoise_intensity_low_freq','denoise_color_high_freq','denoise_color_low_freq'}

def target(state):
    return next(row for row in state['rows'] if row['uid']==state['target'])

def active(row):
    return [s for s in row['steps'][:max(0,row['index'])] if s.get('enabled') is not False]

def safe_history(state):
    """No UUIDs, names, expressions, timestamps, descriptions or arbitrary parameter keys."""
    row=target(state)
    steps=[]
    for s in active(row):
        steps.append({'processo':s['id'] if s['id'] in KNOWN else 'altro',
                      'maschera':bool(s.get('mask')),
                      'parametri':{k:v for k,v in s['params'].items()
                                   if k in PARAMS and type(v) in (float,int,bool) and abs(v)<=1e10}})
    return {'attivi':steps,'parziale':bool(row.get('incomplete') or any(s.get('partial') for s in active(row)))}

def advice(state):
    row=target(state)
    steps=active(row)
    ids=[s['id'] for s in steps]
    out=[]
    if not ids:
        out.append('Nessun processo attivo leggibile. Una copia può aver perso i passaggi precedenti.')
    else:
        out.append(f"{len(ids)} passaggi attivi · ultimo {ids[-1]}.")
    if row.get('preview'):out.append('Preview. Non attribuisco i passaggi della vista madre alla preview.')
    if row.get('incomplete') or '?' in ids:out.append('Cronologia incompleta. Controlla History Explorer.')
    noise=[i for i,k in enumerate(ids) if k in NOISE]
    if noise:
        i=noise[-1]
        params=', '.join(f'{k}={v}' for k,v in steps[i]['params'].items() if k in PARAMS)
        out.append(f"#{i+1} {ids[i]} {params}. Verifica la riduzione già tentata prima di ripeterla. "
                   "Controlla la maschera e il dettaglio debole a 1:1.")
        later=[k for k in ids[i+1:] if k in STRETCH|{'PixelMath','LocalHistogramEqualization'}]
        if later:out.append('Dopo quel passaggio trovi '+', '.join(later)+'. Potrebbero aver accentuato la grana. Confronta il fondo prima e dopo su una copia.')
    if 'Convolution' in ids:
        step=steps[len(ids)-1-ids[::-1].index('Convolution')]
        sigma=step['params'].get('sigma') if step['params'].get('mode')=='Convolution.Parametric' else None
        out.append('Convolution già presente'+(f' (sigma {sigma} px)' if sigma is not None else '')+'. Prima di filtrare ancora, controlla il contrasto nei filamenti.')
    if any(k in STRETCH for k in ids):
        out.append('Sono presenti trasformazioni tonali. Controlla le alte luci e confronta con STF identica. La linearità resta incerta.')
    if 'HistogramTransformation' in ids:
        table=steps[len(ids)-1-ids[::-1].index('HistogramTransformation')]['params'].get('H',[])
        for channel,values in zip(('R','G','B','RGB/K','Alfa'),table):
            if len(values)==5 and values!=[0,.5,1,0,1]:
                out.append(f'Ultimo istogramma {channel} · ombre {values[0]}, mezzitoni {values[1]}, luci {values[2]}. Verifica il clipping.')
    if 'ScreenTransferFunction' in ids:
        out.append('STF riguarda il display, non dimostra uno stretch applicato.')
    if 'PixelMath' in ids:
        out.append('Verifica in Session Recorder le espressioni PixelMath, i pesi dei canali e la riscalatura.')
    if any(k in ids for k in ('StarXTerminator','StarNet2')):
        out.append('Separazione stelle in cronologia. Verifica gli aloni prima e dopo la ricombinazione.')
    if 'BlurXTerminator' in ids or 'Deconvolution' in ids:
        out.append('Prima di aumentare la nitidezza controlla i bordi stellari e gli anelli scuri.')
    if len(row['steps'])>row['index']:out.append(f"{len(row['steps'])-row['index']} passaggi annullati esclusi.")
    return '\n'.join(out)

def changes(old,new):
    a={row['uid']:row for row in old['rows']}
    b={row['uid']:row for row in new['rows']}
    lines=[]
    for uid,r in b.items():
        name=r['name']
        if uid not in a:
            lines.append(f"{name} · prima osservazione, revisione {r['index']}")
            continue
        prev=a[uid]
        if prev['name']!=name:lines.append(prev['name']+' → '+name)
        if prev['mask']!=r['mask']:lines.append(name+' · cambio maschera')
        before,after=prev['steps'],r['steps']
        i,j=prev['index'],r['index']
        if before==after and i==j:continue
        if before==after:kind='Undo' if j<i else 'Redo'
        elif len(after)>len(before) and after[:len(before)]==before:kind='nuovi passaggi'
        else:kind='ramo cambiato o cronologia sostituita'
        lines.append(f'{name} · {kind} {i} → {j}')
    for uid in a.keys()-b.keys():lines.append(a[uid]['name']+' · non più visibile')
    return lines

def describe(state):
    local=datetime.fromtimestamp(state['when']/1000).isoformat(timespec='seconds')
    lines=['Lettura locale '+local+' · tempi dei processi in UTC']
    names={r['name'] for r in state['rows']}
    for row in sorted(state['rows'],key=lambda r:r['uid']!=state['target']):
        title='VISTA FISSATA' if row['uid']==state['target'] else 'ALTRA VISTA'
        lines.append(f"\n{title}   {row['name']}   {row['index']}/{len(row['steps'])}   ·   {row['uid'][:8]}")
        if row.get('mask'):lines.append('Maschera attuale (nome, attiva, invertita) '+str(row['mask']))
        if row.get('incomplete'):lines.append('Lettura incompleta')
        for n,s in enumerate(row['steps'],1):
            status='annullato' if n>row['index'] else 'disabilitato' if s.get('enabled') is False else 'attivo'
            lines.append(f"\n{n:03}  {s['id']}  ·  {status}   {s.get('time','')}  {s.get('duration','')}")
            if s.get('mask'):lines.append('Maschera '+s['mask']+(' invertita' if s.get('inverted') else ''))
            if s['id']=='PixelMath':
                expr=' '.join(str(v) for k,v in s['params'].items() if k.startswith('expression'))
                refs=set(re.findall(r'\b[A-Za-z_]\w*\b',expr)) & names
                if refs:lines.append('Riferimenti per nome da verificare: '+', '.join(sorted(refs)))
            lines.extend(f'    {k} = {v}' for k,v in s['params'].items())
            if s.get('partial'):lines.append('    Parametri parziali o oscurati')
    return '\n'.join(lines)

def executable(pid):
    """Use only the executable of the live PI process, never an input command."""
    dll=ctypes.WinDLL('kernel32',use_last_error=True)
    dll.OpenProcess.restype=wintypes.HANDLE
    handle=dll.OpenProcess(0x1000,False,int(pid))
    if not handle:raise RuntimeError('Istanza PixInsight non disponibile')
    try:
        buf=ctypes.create_unicode_buffer(32768)
        size=wintypes.DWORD(len(buf))
        if not dll.QueryFullProcessImageNameW(wintypes.HANDLE(handle),0,buf,ctypes.byref(size)):
            raise RuntimeError('Percorso istanza non disponibile')
        return Path(buf.value)
    finally:dll.CloseHandle(wintypes.HANDLE(handle))

def request(folder,m,pixels,cancel,loader):
    import msvcrt
    pid,slot=str(m['pid']),int(m['instance'])
    exe=executable(pid)
    if exe.name.lower()!='pixinsight.exe' or exe!=Path(m['exe']) or folder.name!=f'{slot}-{pid}':
        raise RuntimeError('Istanza cambiata')
    read=Path(__file__).with_name('RecorderRead.js').resolve()
    limit=65 if pixels else 20
    nonce=str(secrets.randbelow(9*10**17)+10**17)
    job=folder/nonce
    q=dict(pid=pid,slot=slot,id=nonce,target=m['sessionState']['target'],pixels=pixels,until=int((time.time()+limit)*1000))
    with (folder/'request.lock').open('a+b') as lock:
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError('Altra lettura in corso nella stessa istanza')
        job.mkdir()
        path=folder/'request.json'
        try:
            tmp=folder/'request.tmp'
            tmp.write_text(json.dumps(q))
            tmp.replace(path)
            if cancel.is_set():raise InterruptedError('Annullato')
            proc=subprocess.Popen([str(exe),f'-x={slot}:{read}'],cwd=exe.parent,creationflags=subprocess.CREATE_NO_WINDOW)
            deadline=time.monotonic()+limit
            result=job/'done.json'
            while not result.exists():
                if cancel.wait(.15):raise InterruptedError('Annullato')
                if time.monotonic()>deadline:raise TimeoutError('PixInsight occupato o non raggiungibile. Riprova.')
                if proc.poll() not in (0,None):raise RuntimeError('Comando PixInsight non riuscito')
            reply=json.loads(result.read_text(encoding='utf-8-sig'))
            if (reply['id'],reply['pid'],reply['slot'])!=(nonce,pid,slot):raise RuntimeError('Risposta di altra sessione')
            if reply.get('closed'):raise RuntimeError('Vista chiusa o sostituita. Riapri Advisor dalla nuova vista.')
            if reply.get('error'):raise RuntimeError(reply['error'])
            data=loader(job) if pixels else reply['state']
            state=data[0]['sessionState'] if pixels else data
            if state['target']!=q['target']:raise RuntimeError('Vista non corrispondente')
            return data
        finally:
            path.unlink(missing_ok=True)
            for name in ('done.json','done.tmp','pixels.raw','context.json'):
                try:(job/name).unlink(missing_ok=True)
                except OSError:pass
            try:job.rmdir()
            except OSError:pass
