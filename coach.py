"""Read-only, deterministic next-step recommendations for PixInsight."""
from statistics import median
from recorder import active,target,NOISE,STRETCH

STAGES=('Automatico','Lineare','Stretch applicato')
BANDS={'R':'rosso','G':'verde','B':'blu','K':'mono'}
INVENTORY=["NoiseXTerminator","BlurXTerminator","StarXTerminator","PixelMath","Convolution","HistogramTransformation","CurvesTransformation","ScreenTransferFunction","LocalHistogramEqualization","GradientCorrection","DynamicBackgroundExtraction","ChannelExtraction","ChannelCombination","RangeSelection","StarMask","MultiscaleLinearTransform","ColorSaturation","HDRMultiscaleTransform","SCNR","SpectrophotometricColorCalibration","GeneralizedHyperbolicStretch","MaskedStretch","ArcsinhStretch","Rescale","LinearFit","ExponentialTransformation","UnsharpMask","Deconvolution","DynamicCrop","AutomaticBackgroundExtractor"]

def number(x):
    return f'{x:.3g}'.replace('.',',')

def phase(m):
    if m.get('fase') in STAGES[1:]:return m['fase']
    for step in active(target(m['sessionState'])):
        if step['id']=='HistogramTransformation':
            if any(len(row)==5 and row[1]!=.5 for row in step['params'].get('H',[])[:4]):
                return 'Stretch probabile'
        if step['id'] in {'ArcsinhStretch','MaskedStretch','GeneralizedHyperbolicStretch','StatisticalStretch'}:
            return 'Stretch probabile'
    return 'Fase incerta'

def compare(old,new):
    """Only call after checking view, geometry and history continuity."""
    if not old:return {}
    left,right=old['regioni'],new['regioni']
    if any(left[k]['xywh']!=right[k]['xywh'] for k in right):return {}
    result={k:new['campo'][k]-old['campo'][k] for k in ('saturi','neri')}
    for name,key in [('Fondo','fine'),('Debole','contrasto90_10'),('Nucleo','mediana')]:
        a,b=left[name],right[name]
        if a['insufficiente'] or b['insufficiente'] or abs(a['copertura']-b['copertura'])>.1:continue
        ratios={}
        for band in BANDS:
            if band not in a or band not in b:continue
            u,v=a[band][key],b[band][key]
            if u is not None and v is not None and u>1e-8:ratios[band]=round(100*(v/u-1),1)
        if ratios:result[name]=ratios
    return result

def can_compare(old,m):
    if not old or old['sessionState']['target']!=m['sessionState']['target']:return False
    if any(old.get(k)!=m.get(k) for k in ('x','y','width','height','channels','instance','pid')):return False
    a,b=[active(target(x['sessionState'])) for x in (old,m)]
    if not(len(b)>len(a) and b[:len(a)]==a):return False
    return all(s['id'] in NOISE|STRETCH|{'Convolution','BlurXTerminator','StarXTerminator',
        'LocalHistogramEqualization','GradientCorrection','DynamicBackgroundExtraction','HDRMultiscaleTransform',
        'ColorSaturation','SCNR','UnsharpMask','Deconvolution','ScreenTransferFunction'} for s in b[len(a):])

def delta_text(delta):
    if not delta:return ''
    parts=[]
    for k,label in [('Fondo','Grana'),('Debole','Contrasto debole'),('Nucleo','Luminosità nucleo')]:
        if delta.get(k):
            parts.append(label+'  '+'  ·  '.join(f'{c} {x:+.1f}%' for c,x in delta[k].items()))
    parts.append(f"Pixel a zero o sotto {delta['neri']:+d}   ·   saturi {delta['saturi']:+d}")
    return 'Rispetto alla lettura precedente\n'+'\n'.join(parts)

def plan(m,r,goal='auto',delta=None):
    """Rank diagnostic and processing trials. All thresholds are heuristics."""
    delta=delta or {}
    tools=m['tools']
    steps=active(target(m['sessionState']))
    ids=[s['id'] for s in steps]
    zones=r['regioni']
    bg,weak,core=zones['Fondo'],zones['Debole'],zones['Nucleo']
    field=r['campo']
    bands=[k for k in BANDS if k in bg]
    rgb=len(bands)==3
    stage=phase(m)
    linear=stage=='Lineare'
    stretched=stage.startswith('Stretch')
    faint_scale=field['p50']<.02 and field['p99']<.15
    prior=any(k in NOISE or k=='Convolution' for k in ids)
    noise={k:bg[k]['fine'] or 0 for k in bands}
    band=max(noise,key=noise.get)
    f=noise[band]
    coarse=bg[band]['scala16'] or 0
    dominant=rgb and f>1.5*median(noise.values()) and f>1e-6
    contrast=max((weak[k]['contrasto90_10'] or 0 for k in bands),default=0)
    core_level=max((core[k]['mediana'] or 0 for k in bands),default=0)
    candidates=[]
    def add(score,tool,objective,evidence,trial,check,goals=(),hard=False):
        if tool and not tools.get(tool):return
        weight=score+(90 if goal in goals and not hard else 0)
        candidates.append((weight,tool or '',objective,evidence,trial,check))
    def has(*names):
        return next((name for name in names if tools.get(name)),None)
    hist=has('HistogramTransformation')
    display=has('ScreenTransferFunction')
    stats='Grana nel fondo (×255)  '+'  ·  '.join(f'{k} {number(v)}' for k,v in noise.items())
    controls=r.get('controlli',[])
    if dominant and controls:
        confirmed=sum(c['fine'][band]>1.5*median(c['fine'].values()) for c in controls)
        stats+=f". Il {BANDS[band]} prevale anche in {confirmed} su {len(controls)} zone di controllo."
        if confirmed*2<=len(controls):
            add(181,display,'Verifica se il problema è circoscritto',stats,
                'Ispeziona il canale nelle zone indicate in Misure con la stessa STF. Sposta Fondo fuori da eventuali filamenti.',
                'Evita una correzione globale se la grana prevale in un solo riquadro.',hard=True)
    elif bg['copertura']<.40:
        stats+=f". Solo {bg['copertura']:.0%} del campione è utilizzabile. Conferma in un secondo fondo prima di procedere."
    mask_trial=''
    if tools.get('RangeSelection') and stretched and dominant and not (weak['insufficiente'] or bg['insufficiente']):
        limit=bg[band]['mediana']+2*f/255
        if 0<limit<1 and limit<weak[band]['mediana']:
            mask_trial=(f' Sul canale estratto crea la maschera con RangeSelection, intervallo da 0 a {number(limit)} '
                        '(fondo + due volte la grana stimata). Controllala ed escludi eventuali filamenti residui.')
    if not bg['insufficiente']:
        for k in bands:
            x,y=noise[k],bg[k]['verticale']
            if y is not None and max(x,y)>max(1e-5,3*min(x,y)):
                add(215,display,'Cerca righe o trama orientata prima di filtrare',
                    f'Nel {BANDS[k]} la variazione fra pixel vicini vale {number(x)} in orizzontale e {number(y)} in verticale (×255).',
                    'Usa Auto STF con canali collegati. Sposta Fondo in due aree distanti e controllale a 1:1. Verifica se le bande seguono le righe o le colonne del sensore.',
                    'Se la direzione si ripete, controlla il master calibrato prima di ridurre il rumore. Filamenti reali possono produrre la stessa differenza.',hard=True)
                break
    amplified=[k for k,x in delta.get('Fondo',{}).items() if x>=25 and
               abs(delta.get('Debole',{}).get(k,-999)-x)<15]
    if amplified and ids and ids[-1] in STRETCH:
        add(111,hist,'Confronta uno stretch più dolce',
            'Grana e contrasto debole sono cresciuti in proporzione simile. Può essere un effetto dello stretch.',
            'Riparti dalla copia precedente con STF disattivata. In RGB/K mantieni ombre 0 e luci 1 e avvicina i mezzitoni a 0,50 rispetto alla prova che ha schiarito il fondo.',
            'Scegli lo stretch che mantiene visibili i filamenti senza schiarire troppo il cielo. Non attribuire al sensore la variazione dei valori visualizzati.')
    # New clipping and loss of weak structure take precedence over cosmetic changes.
    if delta.get('saturi',0)>0 or delta.get('neri',0)>0:
        add(300,hist,'Verifica i tagli prima di continuare',
            f"Il conteggio è cambiato di {delta['saturi']:+d} pixel saturi e {delta['neri']:+d} a zero o sotto.",
            'Confronta su copia lo stato precedente e quello attuale. Ispeziona gli estremi per canale. Se il taglio nasce dallo stretch, riparti da prima con ombre 0 e luci 1.',
            'Non tentare di recuperare valori già tagliati con un secondo stretch. Controlla stelle e fondo a 1:1.',hard=True)
    lost=[k for k,x in delta.get('Debole',{}).items() if x<=-15 and delta.get('Fondo',{}).get(k,0)<=-15]
    if lost:
        k=lost[0]
        add(290,display,'Controlla se hai attenuato anche i filamenti',
            f"In {k} la grana è cambiata del {delta['Fondo'][k]:+.1f}% e il contrasto nella zona Debole del {delta['Debole'][k]:+.1f}%.",
            'Blocca la stessa STF sulle due copie. Guarda il residuo a 1:1. Se riconosci una struttura continua, dimezza la forza della prova precedente e proteggi la nebulosa.',
            'Un calo del contrasto può dipendere dal rumore rimosso. Scarta la prova se spariscono filamenti reali.',hard=True)
    if field['saturi'] or field['neri']:
        severe=max(field['neri'],field['saturi'])/field['pixel']>=.005
        add(104 if severe else 35,hist,'Controlla gli estremi dell’istogramma',
            f"Nel campo trovo {field['saturi']} pixel con almeno un canale ≥ 1 e {field['neri']} con almeno un canale ≤ 0.",
            'Controlla separatamente i canali in anteprima. Lascia ombre 0 e luci 1. Se i pixel neri sono solo ai margini, escludi i bordi di registrazione dal confronto.',
            'Verifica se il nucleo o le stelle hanno zone piatte. Le soglie da sole non dimostrano un taglio irreversibile.',('stretch','stelle'))
    if bg['insufficiente']:
        add(115,display,'Trova un campione di cielo più affidabile',
            f"Resta il {bg['copertura']:.0%} del fondo con {bg['coppie']} coppie valide.",
            'Visualizza i canali collegati. Sposta Fondo fuori da stelle e aloni, prova un quadrato di almeno 128 × 128 px se possibile.',
            'Ripeti in due angoli. Se la nebulosa riempie il campo, evita una sottrazione automatica.',('grana','gradiente'))
    slope=field.get('dislivello',0)
    gradient=abs(slope)>max(1.5*f/255,.015*abs(field['p50']),1e-7)
    if gradient or goal=='gradiente' or (not bg['insufficiente'] and coarse>max(1e-5,2*f)):
        why=(f"Nei campioni scuri il dislivello {field['asse']} è {number(abs(slope))} su scala 0–1."
             if gradient else f"Nel fondo la variazione su 16 px vale {number(coarse)}, la grana fine {number(f)}. Non ho conferma di un gradiente globale.")
        if 'GradientCorrection' not in ids and 'DynamicBackgroundExtraction' not in ids and not stretched and tools.get('GradientCorrection'):
            add(94 if gradient else 59,'GradientCorrection','Distingui il gradiente dalla nebulosità',why,
                'Solo sulla copia lineare, prova Protection amount 0,50 e threshold 0,10. Se il modello assorbe emissione, prova 0,75 di protezione. Non sottrarre un modello con filamenti visibili.',
                'Confronta i due lati con STF identica. Una pendenza coerente può essere segnale reale. Controlla Debole e Bordo.',('gradiente',))
        else:
            add(86,display,'Controlla la variazione del fondo',why,
                'Confronta due angoli e il centro con la stessa STF collegata. Cerca una versione lineare precedente prima di sottrarre altro fondo.',
                'Se la variazione segue i filamenti o un solo canale di emissione, preservala.',('gradiente',))
    if not bg['insufficiente'] and f>1e-6:
        if prior:
            last=max(i for i,k in enumerate(ids) if k in NOISE or k=='Convolution')
            later=any(k in STRETCH|{'PixelMath','LocalHistogramEqualization'} for k in ids[last+1:])
            if dominant and tools.get('ChannelExtraction'):
                add(91,'ChannelExtraction','Isola il canale '+BANDS[band]+' prima di filtrare ancora',stats,
                    f'Estrai RGB dalla copia. Confronta {band} con gli altri due canali sulla stessa zona. Verifica prima l’eventuale peso di {band} nel mix.',
                    'Con STF equivalente cerca filamenti presenti solo in quel canale. Proteggili, soprattutto se provengono da SII.',('grana','colore'))
            add(77 if later else 45,display,'Controlla il risultato della riduzione già applicata',stats,
                ('Confronta prima e dopo le regolazioni successive al filtro. Su due copie usa la stessa STF.' if later else
                 'Confronta il fondo filtrato con la versione precedente in History Explorer usando la stessa STF. Non sommare un altro filtro.'),
                'A 1:1 il residuo dovrebbe essere irregolare. Se contiene stelle o trama della nebulosa, riparti da una forza inferiore.',('grana',))
        elif coarse<=max(4*f,1e-6):
            if dominant and tools.get('ChannelExtraction'):
                add(90,'ChannelExtraction','Correggi solo il canale più granuloso',stats,
                    f'Estrai RGB e confronta {band} sugli stessi ritagli.'+mask_trial+' '+(
                    f'Sulla copia di {band} prova Convolution parametrica, sigma 0,7 px, shape 2, aspect ratio 1. Maschera bianca sul solo fondo verificato, nera su stelle e filamenti.' if tools.get('Convolution') else
                    'Confronta con il canale prima della combinazione e verifica il guadagno del mix.'),
                    ('Ricombina in RGB con ChannelCombination lasciando intatti gli altri due canali. ' if tools.get('ChannelCombination') else '')+
                    'Confronta a 1:1 e scarta la prova se cambia la struttura debole.',('grana',))
            if tools.get('NoiseXTerminator') and (f>.15 or goal=='grana' or (linear and f>0)):
                add(73,'NoiseXTerminator','Riduci la grana senza appiattire i dettagli',stats,
                    'Su copia, in Real-Time Preview, confronta Denoise 0,45 e 0,65. Se il modello espone Detail, lascialo a 0,20. Maschera solo il fondo, proteggi stelle e filamenti.',
                    'Scegli il valore minore che pulisce il fondo. Se la zona Debole perde trama o compaiono chiazze, riduci la forza.',('grana',))
            elif f>.15 or goal=='grana':
                add(62,'Convolution','Attenua la grana del fondo',stats,
                    'Su una copia prova la modalità parametrica, sigma 0,7 px, shape 2, aspect ratio 1. Limita la maschera al cielo realmente vuoto.',
                    'Controlla che il colore del fondo e i filamenti non cambino. Evita una sfocatura globale.',('grana',))
    if stretched and goal=='stretch' and not field['saturi']:
        add(66,'CurvesTransformation','Rifinisci i mezzitoni senza un altro stretch globale',
            f"Il livello centrale del campo è {number(field['p50'])}. Verifica la luminosità senza STF.",
            'In RGB/K prova una curva con estremi fissi e un punto da 0,40 a 0,43. Proteggi il fondo e il nucleo con una maschera morbida.',
            'Se il cielo si schiarisce o le stelle si allargano, annulla la prova e restringi la maschera.',('stretch',))
    if linear or (not stretched and faint_scale) or goal=='stretch':
        if not stretched:
            add(97 if faint_scale else 67,'ScreenTransferFunction','Valuta lo stretch senza cambiare i pixel',
                f"Livello centrale {number(field['p50'])} e 99° percentile {number(field['p99'])}. La luminosità da sola non prova la linearità.",
                'Prova Auto STF con canali collegati. Verifica il fondo e il nucleo, poi conferma la fase nel selettore. Per conservare la palette evita lo stretch indipendente per canale.',
                'Disattiva e riattiva STF. Confronta il dettaglio nelle ombre prima di modificare i pixel.',('stretch',))
        if linear and not gradient and tools.get('HistogramTransformation'):
            add(99 if faint_scale else 68,'HistogramTransformation','Prova un primo stretch controllato',
                f"Il 99° percentile del campo è {number(field['p99'])}. Hai indicato dati lineari.",
                'Su copia disattiva STF. Prova RGB/K con ombre 0, luci 1 e mezzitoni 0,35. Controlla il risultato in Real-Time Preview prima di aumentare lo stretch.',
                'Confronta il nucleo e il conteggio dei pixel saturi. Se perdi colore nelle stelle, riavvicina i mezzitoni a 0,50.',('stretch',))
    if stretched and core_level>.72 and 'HDRMultiscaleTransform' not in ids:
        add(89,'HDRMultiscaleTransform','Riduci la compressione visiva del nucleo',
            f"Il canale più luminoso del nucleo ha valore centrale {number(core_level)}.",
            'Prova 6 layers e 1 iterazione sulla copia con maschera morbida del nucleo. Escludi cielo e stelle.',
            'Controlla il passaggio fra Nucleo e Bordo. Scarta se si formano anelli. Le aree già tagliate non sono recuperabili.',('strutture','stretch'))
    if goal=='stelle' and 'StarXTerminator' not in ids:
        add(80,'StarXTerminator','Lavora sulle stelle separatamente',
            f"Nel campo ci sono {field['saturi']} pixel saturi. Il conteggio non misura aloni o dimensioni stellari.",
            'Su copia accendi Generate Star Image. Usa Unscreen Stars solo se ricombinerai in modalità screen dopo lo stretch. Mantieni il livello stelle originale.',
            'Verifica a 1:1 stelle doppie, aloni e piccoli dettagli nella starless. Evita di separare se vengono rimossi nodi della nebulosa.',('stelle',))
    if goal=='nitidezza' and 'BlurXTerminator' not in ids and 'Deconvolution' not in ids and linear:
        add(71,'BlurXTerminator','Valuta la correzione delle stelle su dati lineari',
            'La nitidezza è il tuo obiettivo. Non ho una misura della PSF o del seeing.',
            'Solo dopo aver controllato le stelle a 1:1, confronta su copia Correct Only con PSF automatica. Evita ulteriori aumenti della nitidezza in questa prova.',
            'Controlla centro e angoli. Scarta se compaiono anelli scuri, stelle doppie artificiali o perdita di colore.',('nitidezza',))
    if stretched and not weak['insufficiente'] and contrast>0 and 'LocalHistogramEqualization' not in ids:
        add(71,'LocalHistogramEqualization','Dai rilievo ai filamenti',
            f"Il contrasto P90−P10 più alto nella zona Debole è {number(contrast)}. Verifica che il riquadro contenga davvero emissione.",
            'In una preview più larga di 128 px prova Kernel Radius 64 px, Contrast Limit 1,5 e Amount 0,15. Maschera bianca sulla nebulosa, proteggi cielo e stelle.',
            'Controlla il Bordo a 1:1. Se aumenta la grana o compaiono aloni, dimezza Amount o scarta la prova.',('strutture','nitidezza'))
    if rgb and goal=='colore' and stretched:
        add(78,'CurvesTransformation','Regola la saturazione solo sulla nebulosa',
            'Confronta il colore della zona Debole con il nucleo. Una differenza fra canali può essere intenzionale.',
            'In una copia usa la curva S di saturazione. Come prova moderata mantieni gli estremi e sposta il punto 0,50 a 0,54. Proteggi cielo e stelle con una maschera.',
            'Confronta a STF disattivata. Se la grana diventa colorata o il nucleo perde sfumature, riduci la curva.',('colore',))
    if rgb and (dominant or goal=='colore'):
        add(56,'ChannelExtraction','Verifica il bilanciamento dei canali',stats,
            'Estrai R, G e B su una copia e confronta gli stessi ritagli prima e dopo il mix. Verifica se il canale con più grana ha ricevuto un guadagno maggiore.',
            'Nelle palette a banda stretta proteggi le emissioni presenti in un solo canale. Non neutralizzare automaticamente il fondo.',('colore',))
    if goal=='colore' and not rgb:
        add(155,display,'Seleziona la composizione RGB','Vista monocromatica. Qui non posso valutare la tinta.',
            'Usa la vista composta per giudicare i colori. Controlla intanto la luminanza della singola banda con Auto STF.',
            'Verifica che i canali siano allineati prima di combinarli.')
    if goal in ('nitidezza','strutture','stelle','stretch') and not stretched and not linear:
        add(64,display,'Verifica la fase di elaborazione','Lo stretch dei dati non è confermato.',
            'Controlla l’immagine con STF disattivata e consulta la cronologia. Indica Lineare oppure Stretch applicato prima di scegliere un trattamento di dettaglio.',
            'Evita una seconda deconvoluzione o uno stretch involontario.',('nitidezza','strutture','stretch'))
    add(15,display,'Verifica il campo senza alterarlo',stats if not bg['insufficiente'] else 'Fondo poco rappresentativo.',
        'Confronta due zone a 1:1 con la stessa visualizzazione. Scegli un obiettivo e conferma la fase. Non ci sono dati sufficienti per proporre un filtro specifico.',
        'Sposta Fondo su cielo vuoto e Debole su emissione reale, poi confronta i risultati.')
    candidates.sort(key=lambda t:-t[0])
    _,tool,title,why,trial,check=candidates[0]
    alternative=next((x for x in candidates[1:] if x[1] and x[1]!=tool and x[0]>=50),None)
    if candidates[0][0]>=180 or bg['insufficiente'] or (goal=='auto' and candidates[0][0]>=94):alternative=None
    if dominant and tool=='ChannelExtraction':alternative=None
    if goal=='auto' and tool in ('NoiseXTerminator','Convolution','ChannelExtraction') and alternative and alternative[1]=='LocalHistogramEqualization':
        alternative=None
    if m.get('mask') and m['mask'][1]:
        trial+=' Maschera già attiva'+(' e invertita' if m['mask'][2] else '')+'. Controlla la sovrapposizione prima della prova.'
    return dict(tool=tool,title=title,why=why,trial=trial,check=check,phase=stage,
                alternative=(alternative[1],alternative[2],alternative[4]) if alternative else None)

def present(p,delta=None):
    lines=[p['tool'] or 'Controllo della vista',p['title'],p['why'],'Prova su copia\n'+p['trial'],'Come decidere\n'+p['check']]
    if delta:lines.insert(2,delta_text(delta))
    if p['alternative']:
        name,title,trial=p['alternative']
        lines.append('In alternativa · '+name+'\n'+title+'. '+trial)
    return '\n\n'.join(lines)
