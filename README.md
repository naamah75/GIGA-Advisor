# GIGA Advisor | NAAMAH Systems

Consulenza in italiano su una vista PixInsight per Windows. La versione **0.4.0** suggerisce il prossimo processo in base ai pixel, alla cronologia attiva e agli strumenti rilevati in PixInsight. È un'anteprima senza firma CPD. Legge i campioni e i processi applicati senza modificare la vista. Non richiede GIGA, Node o un servizio online per la diagnosi locale.

## Aggiornamento dalle versioni precedenti

Se hai già registrato il repository, usa **Resources → Updates → Check for Updates** con una sola istanza aperta. Seleziona GIGA Advisor 0.4.0 e segui le indicazioni di PixInsight per riavviare. Riutilizza l'ambiente Python esistente. Chiudi le vecchie finestre Advisor e riapri lo script dopo l'aggiornamento.

## Come usare la 0.4.0

- In **Diagnosi** leggi il processo proposto, il motivo, la prova su copia e come decidere se tenerla. Advisor usa regole locali. I parametri sono punti di partenza e nessuna operazione viene applicata. Il rilevamento dei processi non verifica le licenze.
- Controlla **Fase**. Se la cronologia è incompleta, scegli **Lineare** o **Stretch applicato** in base a come hai elaborato la vista. Aggiorna la scelta manuale quando cambi fase. Una STF attiva da sola non equivale a uno stretch dei pixel.
- Attiva **Consigli live · vista fissata** per controllare la cronologia della vista scelta ogni dieci secondi circa, fino a quattro ore. Quando cambia, Advisor rilegge i pixel e aggiorna la proposta senza interpellare Codex. Per monitorare anche le altre viste attiva la registrazione completa. Il confronto richiede la stessa vista, geometria e regioni, con una sequenza compatibile di nuovi processi. Se applichi più processi tra le letture, il confronto riguarda il loro effetto complessivo.
- Per esempio, se la grana prevale in un canale RGB, Advisor cerca conferme in altre zone scure (fino a tre, in **Misure**). Prima di filtrare un singolo canale controlla che la maschera protegga stelle e nebulosità debole. Il segnale astronomico può influenzare le misure.

- In **Campo** trascina Fondo, Debole, Bordo e Nucleo per il nome o per il riquadro. Usa l’angolo inferiore destro per ridimensionare oppure Esc per annullare il trascinamento. Al rilascio l’analisi si aggiorna. Le coordinate numeriche restano disponibili a richiesta.
- **Analisi locale** interpreta la domanda sul prossimo passo e i temi specifici tramite parole chiave e funziona anche offline. Per una domanda personalizzata premi **Nuova domanda**, scrivi liberamente e scegli **Chiedi a Codex**. Controlla il testo esatto, le misure e la cronologia filtrata. Solo **Invia una volta** avvia la richiesta. Gli esempi sono facoltativi.
- **Misure** apre la tabella e una legenda. **Origine e STF** riassume vista, maschera e visualizzazione. **Dati tecnici** mostra le proprietà complete disponibili. Nella scheda Session Recorder seleziona **Mostra parametri ed espressioni** per espandere i dettagli.

## Session Recorder

1. Apri **Script → NAAMAH Systems → GIGA Advisor** e scegli la vista. **Analizza** legge subito la cronologia già disponibile. Puoi cominciare anche a metà elaborazione.
2. Nella scheda **Session Recorder**, **Leggi ora** elenca le viste principali aperte nell'istanza. **Registra tutte le viste** ripete questa lettura ogni 10 secondi circa, durante i periodi di inattività di Advisor, per un massimo di quattro ore. **Ferma** o la chiusura della finestra interrompono le richieste. Ogni lettura può lasciare una riga nella console PI. Il timer di Advisor è esterno e non rimane uno script in esecuzione in PixInsight.
3. La registrazione periodica legge la cronologia senza copiare continuamente i pixel. Con i consigli live disattivati, se la cronologia della vista fissata cambia, la scheda evidenzia i nuovi passaggi e la diagnosi precedente viene segnalata come storica. **Aggiorna da PI** rilegge pixel e processi e ricalcola la diagnosi. **Analizza vista** sceglie un'altra vista dell'elenco. Controlla sempre le regioni quando cambi soggetto.
4. Scrivi il nome del progetto e attiva **Salva diario** per conservare le variazioni in un archivio locale. **Archivio** mostra le letture precedenti con data, istanza e revisione. **Elimina** rimuove il diario di quel nome dopo conferma. La memoria delle note in Associazioni rimane indipendente. I diari sono file JSONL in chiaro nella cartella utente di Advisor e possono contenere nomi di viste, maschere ed espressioni PixelMath. Chi ha accesso al PC potrebbe leggerli. Il salvataggio è disattivato inizialmente.

La scheda usa `View.processing`, `historyIndex`, `uniqueId` e il contenitore dei processi di PJSR. Per ogni passaggio mostra, se disponibili, orario UTC, durata, maschera, parametri numerici, espressioni PixelMath, matrici di HistogramTransformation e punti delle curve. Le stringhe del processo vengono lette come dati senza eseguire il sorgente. I dettagli disponibili dipendono dal modulo. Per esempio, un NoiseXTerminator attivo seguito da uno stretch induce Advisor a suggerire un confronto del fondo prima e dopo lo stretch prima di ripetere il filtro.

**Limiti.** Il Recorder vede i passaggi che PixInsight mantiene nella cronologia. Aprire un processo senza applicarlo non genera una voce. Undo e Redo vengono dedotti dalla posizione nella sequenza. Un'operazione annullata e sostituita tra due letture può andare persa. Non sono ricostruibili automaticamente passaggi cancellati, operazioni interne degli script, tutti i parametri proprietari o l'origine di copie prive di cronologia. Una corrispondenza di nome in PixelMath è un indizio. La diagnosi considera solo i passaggi attivi della vista analizzata. Le altre viste, la cronologia della madre di una preview e gli archivi storici rimangono separati. Se la vista viene chiusa o PI non risponde, la registrazione si interrompe. Riapri Advisor dalla nuova vista o riprova dopo la fine del processo in corso.

## Installazione

1. In PixInsight 1.9.6 x64 apri **Resources → Updates → Manage Repositories → Add** e inserisci la cartella con la barra finale.

   `https://raw.githubusercontent.com/naamah75/GIGA-Advisor/main/updates/`

2. Usa **Resources → Updates → Check for Updates**. Verifica le modifiche proposte e segui le indicazioni di PixInsight per riavviare. Se la firma è richiesta, mantieni i controlli attivi. Per l'avvio da sorgente puoi scaricare ed estrarre il repository e usare **Script → Execute Script File** con `GIGAAdvisor.js` se consentito dalla tua configurazione.
3. Una volta per utente, con Python 3.14 x64, Tk e pip disponibili, apri PowerShell nella cartella dello script (normalmente `C:\Program Files\PixInsight\src\scripts\GIGAAdvisor`) ed esegui `.\setup.ps1`. Lo script installa NumPy e Pillow nel solo ambiente utente di Advisor e avvia i test. Se l'esecuzione di script PowerShell è limitata, usa i comandi Python qui sotto.
4. Apri **Script → NAAMAH Systems → GIGA Advisor** con una vista disponibile. Per la versione sorgente evita di registrare una seconda copia.

```powershell
$runtime = Join-Path $env:LOCALAPPDATA 'GIGA-Advisor\runtime'
python -m venv --without-pip $runtime
$python = Join-Path $runtime 'Scripts\python.exe'
python -m pip --python $python install --only-binary=:all: -r requirements.txt
& $python -B -m unittest -v test_advisor
```

## Leggere il risultato

Seleziona vista e preview oppure campo intero. **Fissa** ricorda la selezione nell'istanza. **Analizza** apre una finestra Windows indipendente. Puoi proseguire in PI. **Aggiorna da PI** confronta i dati con l'ultima lettura. **Analisi locale** nella finestra ricalcola l'istantanea e richiede nuovi dati se il Recorder ha rilevato una variazione della cronologia.

Verifica le quattro zone iniziali, stimate da luminosità e posizione. Le coordinate partono dall’angolo superiore sinistro della selezione. Per una preview somma gli offset x,y in **Origine e STF** per ottenere le coordinate nel campo. Ricalcola dopo ogni modifica. Il selettore mostra campo e ritagli 1:1 trascinabili, tutti con la stessa curva radice quadrata collegata sui percentili 0,2 e 99,9. Il campo è ridotto ulteriormente per adattarsi al pannello.

- Fine = 255 × 1,4826 × MAD delle differenze orizzontali adiacenti / √2. Il valore è un indice, soprattutto con campioni correlati.
- Scala 16 = 255 × 1,4826 × MAD delle medie di blocchi completi 16 × 16 con almeno metà dei pixel validi. Può includere gradienti ed emissione. Contrasto = P90 meno P10.
- Canali nominali K o RGB. Esclusione dei pixel con almeno un canale ≥ 1. Sul fondo si escludono anche picchi oltre mediana + 5 sigma con raggio 2 e celle luminose in almeno una banda rispetto alla regione o al campo. Copertura sotto il 25%, meno di 512 coppie o meno di quattro celle valide richiedono un'altra selezione. La maschera è euristica e non garantisce l'esclusione di aloni o segnale esteso.
- **Origine e STF** riporta formato, maschera, proprietà selezionate, ricetta SHORGBAIP e frammenti FITS HISTORY. STF modifica la visualizzazione. La linearità dei dati resta incerta. Solo coefficienti non nulli documentano contributi della matrice. Ricette dinamiche e cronologia non esposta richiedono verifica manuale in History Explorer. In **Associazioni** annota sorgenti, formula PixelMath e reinserimento delle stelle, con data e origine delle prove. Le note non costituiscono rilevamenti automatici.

## Dati e permessi

Lo script trasferisce localmente campioni Float64 (8 byte per pixel per canale) e contesto in `%LOCALAPPDATA%\GIGA-Advisor\istanza-pid\timestamp`. Python li elimina dopo la lettura. In caso di interruzione controlla i residui in questa cartella. Restano pin, identificativo, revisione e impronta SHA-256 dei campioni nominali. La memoria facoltativa conserva solo note per nome di progetto, in chiaro. **Cancella** rimuove le note per quel nome. Nessun watcher in PI.

Codex CLI è facoltativo. **Rivedi invio a Codex** mostra fase, strumenti rilevati, eventuale confronto, misure, domanda libera (fino a 3000 caratteri) e una sintesi ordinata dei passaggi attivi. Solo processi riconosciuti, presenza della maschera e una selezione di valori numerici e booleani. I processi sconosciuti compaiono come «altro». Le cinque immagini PNG sono facoltative e disattivate inizialmente. Esamina anche il contenuto visivo. Advisor non allega automaticamente nomi di viste, espressioni, percorsi, note, ricette, header o FITS. La domanda viene inviata così come scritta. Alcuni percorsi, URL e credenziali sono bloccati, ma verifica sempre il testo prima di confermare. Ogni invio richiede conferma e usa la quota del login ChatGPT locale. La CLI lavora in cartella temporanea, effimera, in sola lettura, con shell, plugin, app, ricerca e subagenti disabilitati. La risposta testuale è validata in quattro campi (risposta, evidenza, limiti e verifica). Non viene eseguito codice generato. Il monitor distingue token nulli e zero. Nessuna conversione della quota in denaro.

**Annulla** ferma la richiesta o scarta il calcolo locale al controllo successivo. Acquisizione limitata a 60 s, operazioni esterne a 120 s con controlli cooperativi. Il processo locale può terminare la funzione numerica in corso. Ripeti Analizza se necessario. Annullare non ritira dati già trasmessi.

## Architettura e prove

- `regions.py` gestisce le etichette e la conversione tra coordinate del mouse e pixel della vista. Le etichette sono disegnate solo nella finestra, non vengono aggiunte ai campioni o alle immagini condivise.
- Collaudo 0.4.0 in PixInsight su una vista RGB sintetica con PixelMath e due applicazioni di HistogramTransformation. Verificati aggiornamento live, confronto e rilevamento dei processi. Ripetuto il test Tk con Codex simulato.
- Collaudo 0.3.0 su dati sintetici con Tk, trascinamento e ridimensionamento, anteprima di invio e risposta Codex simulata. Nessuna chiamata a pagamento nei test.

- `Session.jsh` estrae cronologia e campioni. `RecorderRead.js` risponde alle richieste puntuali via `--execute` di PI. `recorder.py` verifica il processo, slot, UUID e identificativo richiesta e gestisce i confronti. `session_ui.py` gestisce interfaccia e archivio. Scadenza di 20 s per la storia e 65 s per la lettura completa.
- Prova in PI su viste sintetiche RGB e mono, con PixelMath, Convolution, Undo, Redo, sostituzione del secondo processo con HistogramTransformation mascherata, rinomina e cambio vista. Verificati anche la lettura periodica e l'archivio. I casi NoiseXTerminator in diagnosi sono simulati. Nessun trattamento su dati privati per il collaudo della 0.2.0.

- `GIGAAdvisor.js` acquisisce la vista con PJSR V8. `advisor.py` gestisce Tk e il lavoro in background, `metrics.py` le stime e `provider.py` il consenso lato dati e il protocollo CLI.
- `test_advisor.py` genera fixture in memoria con seme 42. `compare.py` è un controllo offline facoltativo per due copie note, già allineate, RGB Float32 XISF non compresse, senza ricampionamento. Esempio: `& $python compare.py prima.xisf dopo.xisf 100,200 500,400`. Usa riquadri 320 × 320 senza esclusioni. Non determina la registrazione né l'origine delle copie. Nessuna trasformazione sperimentale viene eseguita.
- Compatibilità verificata con Windows 11 Pro, PI 1.9.6 build 1727, Python 3.14.8, Tk 9, NumPy 2.6.0 e Pillow 13.0.0. Codex CLI 0.180.0-alpha.5.1 verificato per login e opzioni. Risposte e contatori testati con fixture, senza invio reale. Il pacchetto è riproducibile con `python package.py` dai sorgenti.
- Riferimenti di progetto: [GIGA-PixInsight](https://github.com/naamah75/GIGA-PixInsight/tree/98d33c38274115c19b774ee9a522f8c360ee19ed), MIT © 2026 Alain Escaffre. Esaminati GIGAControlCenter.js, Explorer.jsh, Intake.jsh, agents/osc/preflight.mjs, agents/llm/engine-codex.mjs, codex-cli.mjs e scripts/windows/Monitor.cs. Implementazione separata senza incorporarne il codice, le configurazioni o le cartelle di lavoro. Formato matrice osservato nel produttore SHORGB-AIP installato. Nessun componente di terzi ridistribuito. NumPy (BSD) e Pillow (HPND) vengono installati da pip con le rispettive licenze.

## Disinstallazione

Chiudi le finestre Advisor. Rimuovi l'URL da Manage Repositories. A PixInsight chiuso rimuovi esclusivamente la cartella `src\scripts\GIGAAdvisor` se installata e, se non vuoi conservare ambiente e note, `%LOCALAPPDATA%\GIGA-Advisor`. Per una copia sorgente rimuovi la sua eventuale registrazione in Feature Scripts e la cartella estratta. Nessuna modifica a GIGA è necessaria.
