# GIGA Advisor | NAAMAH Systems

Consulenza in italiano su una vista PixInsight per Windows. La versione 0.1.0 è un'anteprima senza firma CPD. Legge i campioni senza applicare processi. Non richiede GIGA, Node o un servizio online per la diagnosi locale.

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

Seleziona vista e preview oppure campo intero. **Fissa** ricorda la selezione nell'istanza. **Analizza** apre una finestra Windows indipendente. Puoi proseguire in PI. Rilancia lo script dopo una modifica per aggiornare i dati e confrontare l'impronta con l'ultima lettura. Ogni finestra rappresenta un'istantanea. Il pulsante nella finestra ricalcola solo quella istantanea.

La domanda predefinita riguarda grana e colore. Il testo viene ricondotto a uno dei cinque temi proposti. Non è una chat generica. Verifica le quattro zone iniziali, stimate da luminosità e posizione. Specifica X, Y, larghezza e altezza in pixel dall'angolo superiore sinistro della selezione. Per una preview somma gli offset x,y in **Origine e STF** per ottenere le coordinate nel campo. Ricalcola dopo ogni modifica. Il selettore mostra campo e ritagli 1:1 trascinabili, tutti con la stessa curva radice quadrata collegata sui percentili 0,2 e 99,9. Il campo è ridotto ulteriormente per adattarsi al pannello.

- Fine = 255 × 1,4826 × MAD delle differenze orizzontali adiacenti / √2. Il valore è un indice, soprattutto con campioni correlati.
- Scala 16 = 255 × 1,4826 × MAD delle medie di blocchi completi 16 × 16 con almeno metà dei pixel validi. Può includere gradienti ed emissione. Contrasto = P90 meno P10.
- Canali nominali K o RGB. Esclusione dei pixel con almeno un canale ≥ 1. Sul fondo si escludono anche picchi oltre mediana + 5 sigma con raggio 2 e celle luminose in almeno una banda rispetto alla regione o al campo. Copertura sotto il 25%, meno di 512 coppie o meno di quattro celle valide richiedono un'altra selezione. La maschera è euristica e non garantisce l'esclusione di aloni o segnale esteso.
- **Origine e STF** riporta formato, maschera, proprietà selezionate, ricetta SHORGBAIP e frammenti FITS HISTORY. STF modifica la visualizzazione. La linearità dei dati resta incerta. Solo coefficienti non nulli documentano contributi della matrice. Ricette dinamiche e cronologia non esposta richiedono verifica manuale in History Explorer. In **Associazioni** annota sorgenti, formula PixelMath e reinserimento delle stelle, con data e origine delle prove. Le note non costituiscono rilevamenti automatici.

## Dati e permessi

Lo script trasferisce localmente campioni Float64 (8 byte per pixel per canale) e contesto in `%LOCALAPPDATA%\GIGA-Advisor\istanza-pid\timestamp`. Python li elimina dopo la lettura. In caso di interruzione controlla i residui in questa cartella. Restano pin, identificativo, revisione e impronta SHA-256 dei campioni nominali. La memoria facoltativa conserva solo note per nome di progetto, in chiaro. **Cancella** rimuove le note per quel nome. Nessun watcher in PI.

Codex CLI è facoltativo. **Rivedi invio a Codex** mostra le misure e la domanda normalizzata. Le cinque immagini PNG sono facoltative e disattivate inizialmente. Esamina anche il contenuto visivo. Nessun nome vista, percorso, nota, ricetta, header o FITS viene aggiunto al messaggio. Ogni invio richiede conferma e usa la quota del login ChatGPT locale. La CLI lavora in cartella temporanea, effimera, in sola lettura, con shell, plugin, app, ricerca e subagenti disabilitati. Solo classificazioni da un elenco chiuso superano la validazione. Non viene eseguito codice generato. Il monitor distingue token nulli e zero. Nessuna conversione della quota in denaro.

**Annulla** ferma la richiesta o scarta il calcolo locale al controllo successivo. Acquisizione limitata a 60 s, operazioni esterne a 120 s con controlli cooperativi. Il processo locale può terminare la funzione numerica in corso. Ripeti Analizza se necessario. Annullare non ritira dati già trasmessi.

## Architettura e prove

- `GIGAAdvisor.js` acquisisce la vista con PJSR V8. `advisor.py` gestisce Tk e il lavoro in background, `metrics.py` le stime e `provider.py` il consenso lato dati e il protocollo CLI.
- `test_advisor.py` genera fixture in memoria con seme 42. `compare.py` è un controllo offline facoltativo per due copie note, già allineate, RGB Float32 XISF non compresse, senza ricampionamento. Esempio: `& $python compare.py prima.xisf dopo.xisf 100,200 500,400`. Usa riquadri 320 × 320 senza esclusioni. Non determina la registrazione né l'origine delle copie. Nessuna trasformazione sperimentale viene eseguita.
- Compatibilità verificata con Windows 11 Pro, PI 1.9.6 build 1727, Python 3.14.8, Tk 9, NumPy 2.6.0 e Pillow 13.0.0. Codex CLI 0.180.0-alpha.5.1 verificato per login e opzioni. Risposte e contatori testati con fixture, senza invio reale. Il pacchetto è riproducibile con `python package.py` dai sorgenti.
- Riferimenti di progetto: [GIGA-PixInsight](https://github.com/naamah75/GIGA-PixInsight/tree/98d33c38274115c19b774ee9a522f8c360ee19ed), MIT © 2026 Alain Escaffre. Esaminati GIGAControlCenter.js, Explorer.jsh, Intake.jsh, agents/osc/preflight.mjs, agents/llm/engine-codex.mjs, codex-cli.mjs e scripts/windows/Monitor.cs. Implementazione separata senza incorporarne il codice, le configurazioni o le cartelle di lavoro. Formato matrice osservato nel produttore SHORGB-AIP installato. Nessun componente di terzi ridistribuito. NumPy (BSD) e Pillow (HPND) vengono installati da pip con le rispettive licenze.

## Disinstallazione

Chiudi le finestre Advisor. Rimuovi l'URL da Manage Repositories. A PixInsight chiuso rimuovi esclusivamente la cartella `src\scripts\GIGAAdvisor` se installata e, se non vuoi conservare ambiente e note, `%LOCALAPPDATA%\GIGA-Advisor`. Per una copia sorgente rimuovi la sua eventuale registrazione in Feature Scripts e la cartella estratta. Nessuna modifica a GIGA è necessaria.
