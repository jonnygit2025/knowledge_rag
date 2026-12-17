# Knowledge RAG

Applicazione personale per archiviare trascrizioni YouTube e fonti collegate, cercare nei contenuti e consultarne i grafi con evidenze. PostgreSQL conserva i dati canonici; Qdrant contiene un indice ricostruibile. Prima versione locale, con demo completa senza chiavi API.

## Avvio rapido su Windows / PowerShell

Prerequisiti: Git e Docker Desktop avviato con container Linux e Docker Compose v2. Non serve installare Python sul PC per avviare l’app via Docker.

```powershell
git clone https://github.com/jonnygit2025/knowledge_rag.git
cd knowledge_rag
Copy-Item .env.example .env
Copy-Item config.example.yaml config.yaml
docker compose up -d --build
docker compose logs -f init worker
```

Dopo la migrazione e l’indicizzazione dei tre documenti sintetici, aprire **http://localhost:8501**. `Ctrl+C` interrompe solo la visualizzazione dei log. La demo è marcata `DEMO`, usa URL di esempio e non rappresenta video reali.

Provare:

1. **Archivio:** testo originale, testo normalizzato, versioni, segmenti temporali e Markdown scaricabile.
2. **Grafo:** mappa delle fonti ufficiali divisa in aree (colori), con i consigli pratici; ogni nodo e collegamento mostra la citazione e, per i video, il minuto. Va prima costruito (vedi "Grafo della conoscenza").
3. **Chat:** chiedere «Come vengono usati PostgreSQL e Qdrant?». Senza LLM vengono restituiti passaggi citati; non una risposta generata.
4. **Elaborazioni:** verificare gli eventi dell’outbox con stato `done`.
5. Riavviare `docker compose restart worker ui`: archivio e indici devono persistere.

Il primo build scarica dipendenze e immagini. Gli export si trovano in `data/exports`; gli originali e gli audit restano nel database. Con la configurazione iniziale non vengono fatte chiamate YouTube o provider a pagamento. Il worker si avvia separatamente dalla UI: un refresh Streamlit non crea aggiornamenti automatici duplicati.

## Radar delle novità (v2, fase 1)

La direzione v2 è descritta in [docs/SPECIFICA_V2.md](docs/SPECIFICA_V2.md). La fase 1 aggiunge:

- **Fonti**: canali YouTube con data minima per canale (`since`), feed RSS/Atom (newsletter come AlphaSignal; fonti primarie come i blog di OpenAI, Google, AWS, Hugging Face e Mistral, Hugging Face Daily Papers, le release GitHub dei progetti seguiti), numeri di newsletter divisi in singole notizie (`format: tldr`), biblioteca personale di note `.md`/`.txt` e PDF.
- **Feed con solo il titolo** (es. blog di Hugging Face): con `fetch_article: true` l'articolo originale viene scaricato una volta, quando la notizia è nuova, così può essere analizzato.
- **Elementi** (`items`): l'unità di notizia (video, articolo, notizia di newsletter). La biblioteca è solo riferimento: ricercabile, mai inviata all'LLM.
- **PDF della biblioteca**: testo estratto in locale pagina per pagina (`pypdf`, fino a 2 milioni di caratteri per file). Un PDF già importato con la stessa dimensione e data di modifica non viene riletto; le scansioni senza testo vengono segnalate nel log. La prima importazione di molti libri richiede alcuni minuti.
- **Arricchimento** con LLM (Anthropic o endpoint OpenAI-compatible): riassunto in italiano, tipo di novità, argomenti, entità, rilevanza rispetto agli interessi. Le interpretazioni sono separate dal testo della fonte.
- **Budget in euro**: ogni chiamata è prenotata con una stima prudente prima dell'invio e poi registrata con i token dichiarati dal provider. Superato il tetto mensile l'arricchimento si ferma; gli elementi restano in coda.
- **Embedding locali** (es. Qwen3-Embedding con Ollama): gratuiti, non contano nel budget.
- Pagina **Radar** nella UI e comandi `radar`, `enrich`, `library`, `costs`, `reset-items`.

Eventi, digest settimanale ed email sono la fase 2 (sotto); server MCP e avvisi immediati le fasi successive.

### Configurazione su Windows

1. **Embedding locali** — installare [Ollama](https://ollama.com/download) per Windows, poi in PowerShell:

   ```powershell
   ollama pull qwen3-embedding:0.6b
   ```

   Il container raggiunge Ollama su `host.docker.internal:11434`. Se il nome del modello o la sua dimensione sono diversi, adeguare `EMBEDDING_MODEL` ed `EMBEDDING_DIMENSIONS`: l'app rifiuta vettori di dimensione diversa.

2. **`.env`** — aggiungere o modificare (vedi `.env.example`):

   ```dotenv
   DEMO_MODE=false
   YOUTUBE_API_KEY=la_tua_chiave
   EMBEDDING_PROVIDER=local
   EMBEDDING_BASE_URL=http://host.docker.internal:11434/v1
   EMBEDDING_MODEL=qwen3-embedding:0.6b
   EMBEDDING_DIMENSIONS=1024
   LLM_PROVIDER=anthropic
   LLM_MODEL=claude-haiku-5-5
   ANTHROPIC_API_KEY=la_tua_chiave
   MONTHLY_BUDGET_EUR=20
   USD_TO_EUR=1.0
   LIBRARY_HOST_DIR=C:/Users/NOME/Desktop/knowledge_youtube_paper/libri
   ```

   Il tetto è una protezione locale: il credito reale resta quello dell'account Anthropic. Con `USD_TO_EUR=1.0` la spesa è sovrastimata di proposito.

3. **`config.yaml`** — canali, feed, biblioteca e interessi; vedere `config.example.yaml`. `interests.keywords` è un filtro gratuito prima dell'LLM: le notizie che non contengono nessuna parola non vengono analizzate (i video sì).

4. **Applicare**:

   ```powershell
   git pull --ff-only origin main
   docker compose up -d --build
   docker compose exec worker knowledge-rag reconcile
   docker compose exec worker knowledge-rag sync
   docker compose logs -f worker
   ```

   `reconcile` indicizza i documenti esistenti nel nuovo namespace degli embedding. Il worker poi acquisisce le fonti, importa la biblioteca e arricchisce gli elementi nuovi a piccoli lotti.

5. **Controllare**:

   ```powershell
   docker compose exec worker knowledge-rag radar --days 7
   docker compose exec worker knowledge-rag costs
   ```

   oppure aprire **http://localhost:8501 → Radar**. Dopo aver cambiato gli interessi: `knowledge-rag reset-items` rimette in coda gli elementi filtrati.

### Test della fase 1

```powershell
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests" worker sh -c "uv sync --frozen && env -i PATH=/app/.venv/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp pytest -q"
```

`env -i` avvia i test senza le variabili del tuo `.env`: nessuna chiave reale può essere usata. I test usano SQLite come doppio di test e HTTP simulato. I test PostgreSQL si attivano con `TEST_DATABASE_URL` come descritto sotto.

## Radar settimanale: eventi, digest ed email (v2, fase 2)

Ogni lunedì il radar raccoglie le notizie analizzate della settimana precedente e:

1. le **raggruppa in eventi** (più fonti sulla stessa novità = un evento; un evento che continua nelle settimane successive mantiene lo stesso nome);
2. scarica le **fonti primarie** (README GitHub, articolo originale) e scrive per ogni evento una **spiegazione** con citazioni: cos'è, cosa c'è di nuovo, come iniziare, perché può interessare, limiti;
3. scrive i file Markdown nella cartella **`radar/`** del repository:

   ```
   radar/README.md                      indice dei digest
   radar/digests/2026-W48.md            le novità della settimana
   radar/events/<evento>/EVENT.md       spiegazione + fonti numerate
   radar/events/<evento>/sources/*.md   testi delle fonti (trascrizioni, README, articoli)
   ```

4. invia un'**email** con i punti principali e i link agli `EVENT.md`.

Chi clona il repository legge i file o chiede a Claude Code, ad esempio: _«leggi radar/events/glm-5-4/EVENT.md e dimmi come provarlo»_.

### Comandi

```powershell
docker compose exec worker knowledge-rag digest                    # settimana precedente
docker compose exec worker knowledge-rag digest --week 2026-W48    # settimana a scelta
docker compose exec worker knowledge-rag events --week 2026-W48    # eventi in ordine
docker compose exec worker knowledge-rag send-digest --week 2026-W48
docker compose exec worker knowledge-rag export-radar              # riscrive i file dal DB
```

Rigenerare la stessa settimana con gli stessi dati non costa nulla: le chiamate identiche sono in cache e le spiegazioni già scritte non vengono rifatte. Costo misurato sulla settimana 48 con `claude-haiku-5-5`: circa 0,01 € per raggruppamento e 10 spiegazioni (ragionamento disattivato); l'analisi delle singole notizie costa circa 0,5 millesimi di euro l'una (452 notizie ≈ 0,21 €). Parametri in `config.yaml` → `digest` (vedi `config.example.yaml`).

Con `claude-haiku-5-5` impostare `ANTHROPIC_THINKING=disabled` nel `.env`: senza, il modello spende la maggior parte dei token di output in ragionamento e le spiegazioni lunghe vengono troncate.

### Email

Nel `.env`: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `MAIL_TO` (più destinatari separati da virgola) e `RADAR_PUBLIC_URL` (es. `https://github.com/<utente>/<repo>/blob/main/radar`) per i link. Con Gmail: `smtp.gmail.com`, porta 587, verifica in due passaggi attiva e una **password per le app** come `SMTP_PASSWORD`. Ogni destinatario riceve il digest di una settimana una sola volta (`--force` per rinviarlo).

**Email con il report PDF (facoltativa, spenta di default).** Con `report: {email_pdf: true}` in `config.yaml` l'email diventa un'introduzione breve in HTML (testata "Radar AI · settimana N", i tre numeri della settimana come nel PDF, in breve, elenco degli eventi con una riga ciascuno, link al digest completo) con il report PDF in allegato (`Radar-<settimana>.pdf`, generato in memoria e mai salvato). Se il PDF non si genera l'email parte comunque senza allegato: l'errore finisce nel log e nel campo "ultimo errore" dell'invio. Con `email_pdf: false` l'email resta quella di sempre. Per vedere l'email senza inviarla:

```powershell
docker compose exec worker knowledge-rag email-preview --week 2026-W50 --with-pdf
# scrive in data/reports/: 2026-W50-email.html, 2026-W50-email.txt, Radar-2026-W50.pdf
```

### Esecuzione automatica (Pianificatore attività di Windows)

`scripts/weekly-radar.ps1` esegue in ordine: digest → commit e push della sola cartella `radar/` → email (così i link funzionano già). Log in `data/weekly-radar.log`.

```powershell
$action  = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$PWD\scripts\weekly-radar.ps1`"" -WorkingDirectory $PWD
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 7am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName "Knowledge RAG - radar settimanale" -Action $action -Trigger $trigger -Settings $settings
```

`-StartWhenAvailable` recupera l'esecuzione se alle 7:00 il PC era spento. Se Docker Desktop non è attivo lo script lo avvia e aspetta fino a 3 minuti. Serve che l'utente abbia fatto l'accesso a Windows e che git possa fare push senza chiedere la password.

Nella UI la pagina **Digest** mostra per ogni settimana gli eventi con spiegazione e fonti, il testo del digest e quante email sono state inviate.

## Problematiche e miglioramenti (stato del lavoro)

Problemi aperti, passi da fare e lavoro già chiuso stanno in `docs/backlog.yaml`: per ogni voce
descrizione dettagliata di cosa fare, tipo, priorità, difficoltà, stato (aperto, in corso, chiuso)
e date di inizio e chiusura. Il file è nel repository, quindi dopo un `git pull` lo stato è lo
stesso su ogni computer.

- **Dal sito:** pagina "Problematiche e miglioramenti" (http://localhost:8501), con filtri,
  nuova voce e modifica. Cambiando lo stato le date si compilano da sole. Le modifiche vanno poi
  committate.
- **Da Claude Code, in una nuova chat:** "leggi docs/backlog.yaml e dimmi a che punto siamo e
  cosa manca".
- **A mano:** il file è YAML leggibile; i valori ammessi sono elencati in cima.

## Servizi (Docker)

| Servizio | Cosa fa | Aggiornare solo lui |
|---|---|---|
| `postgres`, `qdrant` | dati e indice vettoriale | (immagini ufficiali) |
| `init` | migrazioni all'avvio, poi si ferma | — |
| `worker` | esegue i lavori in coda: trascrizioni, chunk, embedding, analisi, indicizzazione, export | `docker compose up -d --build worker` |
| `scheduler` | solo il lavoro periodico: accoda la sincronizzazione dei canali | `… --build scheduler` |
| `ui` | pagine Streamlit | `… --build ui` |
| `mcp` | server MCP di sola lettura per Claude Code (ricerca, documenti, grafo) | `… --build mcp` |
| `transcriber` | Whisper sulla GPU (profilo `whisper`) | `… --build transcriber` |

Un solo Dockerfile e un solo `uv.lock`: ogni servizio porta solo ciò che gli serve
(`UV_EXTRAS` in `compose.yaml`: Streamlit solo nella UI, l'SDK MCP solo in `mcp`, CUDA solo nel
transcriber). Il codice è un unico pacchetto Python: i servizi condividono database e moduli, non
si parlano per rete. Lo scheduler non fa lavoro: se ne può fare a meno con un'esecuzione
pianificata di `knowledge-rag scheduler --once`.

### Server MCP per Claude Code

Il servizio `mcp` ascolta solo su `127.0.0.1:8765` e non scrive nulla (nessuno strumento
modifica, ritira, accoda o spende). Collegarlo una volta:

```powershell
claude mcp add --transport http knowledge http://localhost:8765/mcp
```

Strumenti: `graph_related` (problema → argomenti, consigli con minuto e citazione, fonti),
`graph_node`, `graph_advice`, `graph_path`, `graph_areas`, `graph_area`, `graph_stats`,
`search` (passaggi citati), `get_document` (testo intero a pezzi), `get_weekly_digest`.
Senza HTTP: `docker compose run --rm -T mcp knowledge-rag mcp --stdio`.

## Aggiornare il codice già clonato

```powershell
git pull --ff-only origin main
docker compose up -d --build
```

L’inizializzazione applica le migrazioni pendenti. Configurazione e dati locali non sono in Git. `docker compose down` arresta i servizi mantenendo i volumi. Non usare `down -v` durante aggiornamenti normali: rimuove i dati persistenti. Un clone/pull su un altro PC trasferisce il codice, non i database.

## Canali YouTube reali

Nel file `.env` configurare `YOUTUBE_API_KEY`, ottenuta da un progetto Google con **YouTube Data API v3** abilitata. In `config.yaml` inserire canali realmente scelti dall’utente:

```yaml
channels:
  - reference: "@handle_del_canale"
    enabled: true
languages: [it, en]
initial_days: 30
initial_max_videos: 10
include_live: false
fetch_external: false
max_external_links: 5
glossary: {}
```

Sono supportati `@handle` e ID `UC...`. Al primo aggiornamento vengono acquisiti al massimo 10 video degli ultimi 30 giorni; usare `initial_max_videos: 0` per eliminare il limite numerico. Gli aggiornamenti successivi scorrono la playlist degli upload con paginazione, confrontano gli ID nel database e coprono anche un periodo offline più lungo della finestra iniziale. La finestra resta configurabile. Shorts inclusi; live e anteprime ancora in corso esclusi salvo `include_live: true`.

Dopo una modifica a `.env`:

```powershell
docker compose up -d --force-recreate worker ui
docker compose exec worker knowledge-rag sync
```

Il worker aggiorna i canali al suo avvio e, per default, ogni 60 minuti mentre rimane in esecuzione. Disabilitare con `STARTUP_SYNC=false`. Il pulsante **Aggiorna fonti** e la CLI condividono una deduplicazione per intervallo: un job già completato nello stesso intervallo viene riutilizzato. Per un nuovo tentativo usare **Elaborazioni → Ritenta** oppure `knowledge-rag retry ID_JOB`.

YouTube Premium non sblocca l’accesso API alle trascrizioni. L’adapter `youtube-transcript-api` è non ufficiale e può subire blocchi. Gli stati `no_transcript`, `disabled`, `blocked`, `unavailable` e `temporary_error` restano distinti. Gli errori temporanei usano backoff. Nessun testo viene inventato.

### Video bloccati da YouTube e trascrizione locale con Whisper

YouTube può bloccare per ore o giorni le richieste di sottotitoli dal proprio IP ("YouTube blocked this IP/request"). Il video entra comunque nel radar con titolo e descrizione, e poi:

1. **Riprovi automatici** (`transcript_retry` in `config.yaml`): a ogni aggiornamento si riprovano pochi video bloccati (5, a 90 secondi l'uno dall'altro), con attesa crescente per video (6, 12, 24, 48 ore, massimo 6 tentativi) e una pausa di 3 ore per tutti dopo l'ultimo blocco. Quando la trascrizione arriva il video viene rianalizzato sul testo completo.
2. **Whisper in locale** (opzionale, serve una scheda NVIDIA): dopo 2 tentativi falliti, o se il video non ha sottotitoli, il servizio `transcriber` scarica solo l'audio con yt-dlp, lo trascrive con faster-whisper (`large-v3-turbo`, int8) e lo cancella. La trascrizione è salvata con `track_type: whisper`. Il worker normale non esegue mai questi job. Al massimo `whisper.batch` job (30) aspettano insieme, per non scaricare tanti audio di fila; se YouTube blocca anche i download audio (controllo anti-bot, "try again later"), il transcriber si ferma per la stessa pausa dei sottotitoli (3 ore): gli altri job aspettano senza consumare tentativi, quello bloccato usa uno dei suoi (dopo l'ultimo riparte il giorno dopo, al massimo 3 volte). Un blocco dei soli sottotitoli invece non ferma Whisper. I job Whisper li esegue solo il servizio `transcriber`: se aspettano da più di un'ora senza partire, la pagina Elaborazioni lo segnala. Con `whisper.enabled: false` il transcriber non esegue più nulla (i job già in coda aspettano). Se gli ultimi 5 job Whisper sono tutti falliti (per esempio la scheda video non è vista dal container, o yt-dlp va aggiornato), parte un solo job di prova alla volta, che non consuma i tentativi del video, finché uno non riesce; anche questo è segnalato in Elaborazioni. Un video in diretta, senza file audio o con un errore di download viene ricontrollato una volta al giorno, per al massimo 14 giorni, senza consumare i suoi 3 giri; 5 errori di download di fila contano però come Whisper non funzionante (job di prova).

Un video ritirato dall'Archivio non viene più chiesto né trascritto in automatico. **Elaborazioni → Ritenta** su un job di trascrizione chiede subito i sottotitoli, anche durante la pausa e anche per un video già trascritto: il nuovo testo sostituisce il vecchio solo se non è peggiore (sottotitoli automatici < Whisper < sottotitoli scritti dall'autore); un testo importato a mano non viene mai sostituito. `transcript_retry: false` e `whisper: true` valgono come `enabled: false` / `enabled: true`.

Attivare Whisper:

```powershell
# .env
COMPOSE_PROFILES=whisper
# config.yaml
whisper:
  enabled: true
```

poi `docker compose up -d --build`. La prima volta il modello (circa 1,6 GB) viene scaricato in `data/whisper-models`. Docker Desktop deve vedere la GPU (`docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi`). Senza scheda NVIDIA: `device: cpu` in `config.yaml` e, nel `.env`, `COMPOSE_FILE=compose.yaml;compose.whisper-cpu.yaml` (su Linux/macOS `:` al posto di `;`), che toglie la richiesta della GPU al servizio; molto più lento. L'immagine del transcriber contiene anche `deno`: yt-dlp lo usa per leggere i formati audio di YouTube.

```powershell
docker compose exec worker knowledge-rag transcripts              # video per stato, prossimo riprovo, job Whisper
docker compose exec worker knowledge-rag transcripts --retry-now  # accoda subito i riprovi dovuti
docker compose logs -f transcriber                                # avanzamento di Whisper
```

### Aggiungere singoli video (fuori dai canali seguiti)

Per studiare un video preciso senza seguire tutto il suo canale: **Archivio → Aggiungi video YouTube** (un link per riga, anche Shorts), oppure

```powershell
docker compose exec worker knowledge-rag add-video https://youtu.be/ID1 https://youtube.com/shorts/ID2
docker compose exec worker knowledge-rag add-video --whisper https://youtu.be/ID1   # testo più leggibile
```

Il video segue lo stesso percorso degli altri: sottotitoli (o Whisper se bloccati), analisi nel Radar, indicizzazione per la Chat. Il canale viene registrato ma non seguito. Con `--whisper` (o la casella nella pagina) il video viene trascritto anche in locale: punteggiatura e nomi migliori dei sottotitoli automatici, che vengono sostituiti; i sottotitoli scritti dall'autore e i testi importati restano. `whisper.vocabulary` in `config.yaml` elenca i nomi da scrivere giusti (default: Claude, Claude Code, Anthropic, Obsidian, LangChain...). Per rifare una trascrizione Whisper (ad esempio dopo aver cambiato il vocabolario): **Elaborazioni → Ritenta** sul job `whisper`.

Il testo di ogni documento è in `data/exports/<document_id>.md` (diviso in paragrafi), il percorso che `add-video` stampa. Per far studiare un argomento a Claude Code:

```powershell
docker compose exec worker knowledge-rag ask "come si costruisce un second brain con Claude Code?"   # passaggi citati
rg -l "Obsidian" data/exports    # poi leggere i file trovati
```

Per sostituire un testo mancante, usare **Archivio → Importa** e inserire l’ID del video nel campo apposito, oppure:

```powershell
# Copiare prima il file in data/imports sul PC.
docker compose exec worker knowledge-rag import /app/data/imports/sottotitoli.srt --youtube-video-id ID_VIDEO
```

Se il video è già stato scoperto, l’import ne conserva ID interno, titolo, canale e data di pubblicazione. Supportati TXT, MD, SRT, VTT e JSON strutturato; massimo 5 MB. Il nome del file è l’identità predefinita per import manuali. `--source-key manual:mia-fonte` permette di mantenerla esplicita. Il JSON di `tests/fixtures/demo.json` documenta il formato: ogni import JSON contiene **un oggetto documento**, mentre la fixture demo è un elenco caricato dal comando `demo`.


## Grafo della conoscenza

Il grafo collega argomenti (strumenti, librerie, modelli, aziende, persone, concetti, metodi) e
**consigli pratici** estratti dalle fonti ufficiali: video dei canali seguiti e video aggiunti a
mano, blog e feed ufficiali, pagine primarie, biblioteca. Newsletter e aggregatori (TLDR,
AlphaSignal, Medium) non diventano nodi: compaiono come *segnalazioni* sul nodo di cui parlano.
Ogni nodo e collegamento ha una citazione copiata dalla fonte (quelle non verificabili sono
scartate) e, per i video, il link al minuto esatto. Le aree sono di due tipi: quelle dichiarate
in `graph.areas` e quelle trovate sui collegamenti (Louvain), battezzate dal modello.

```powershell
docker compose exec worker knowledge-rag graph build --youtube <link> --dry-run   # stima
docker compose exec worker knowledge-rag graph build --youtube <link>             # estrae (Haiku)
docker compose exec worker knowledge-rag graph build --all --limit 50            # fonti ufficiali
docker compose exec worker knowledge-rag graph build --all --tipo video --max-chars 60000 --paralleli 4 --dry-run
docker compose exec worker knowledge-rag graph cerca "come dare memoria a Claude Code"
docker compose exec worker knowledge-rag graph nodo Graphify
docker compose exec worker knowledge-rag graph consigli --testo obsidian
docker compose exec worker knowledge-rag graph percorso Obsidian LangGraph
docker compose exec worker knowledge-rag graph aree [--ricalcola]
docker compose exec worker knowledge-rag graph stato
```

`graph aree --ricalcola` rifà le aree trovate e le fa battezzare dal modello. Diventano aree
solo i gruppi con almeno `graph.min_area_size` nodi (predefinito 12): i nodi dei gruppi più
piccoli e quelli senza collegamenti restano senza area (`area_trovata` nullo, grigi nella
mappa) e non costano chiamate. Il battesimo ha due fasi:

1. il modello battezza ogni gruppo da solo (una chiamata per gruppo), con un titolo specifico
   che nomina i prodotti o i temi che lo distinguono, non uno generico come "Agenti AI";
2. una sola chiamata riceve l'elenco dei gruppi battezzati (titolo, nodi, 8 nodi principali) e
   indica i gruppi doppi, che parlano della stessa cosa specifica (due gruppi di strumenti OCR
   poco collegati tra loro), non modelli di aziende diverse, prodotti diversi della stessa
   azienda o gruppi che hanno in comune solo parole larghe (agenti, AI, Google, AWS). Per
   ogni insieme il modello scrive anche il tema comune.

Il modello della fase 2 è `graph.area_join_model` (predefinito: quello del grafo, cioè
`LLM_MODEL`). Serve un modello capace: sul grafo completo `claude-haiku-5-5` unisce troppo
(Gemini con Claude, Mistral con OpenAI), `claude-sonnet-5-5` ha unito solo i due gruppi OCR,
per circa 2 centesimi a ricalcolo. Questa chiamata non manda `ANTHROPIC_THINKING` (Sonnet 5.5
rifiuta `disabled`) e accetta una spiegazione prima o dopo il JSON.

I gruppi indicati diventano una sola area, con i nodi uniti e titolo e riassunto del più
grande. Un'area unita non supera mai la taglia del gruppo più grande trovato da Louvain: si
parte dal gruppo più grande e si aggiungono gli altri finché ci stanno, quelli che non ci
stanno restano aree a sé. Se due aree hanno ancora lo stesso titolo (a meno di maiuscole,
accenti, spazi e punteggiatura) non vengono unite: la seconda prende anche il nome del suo nodo
principale. Senza modello, o con una risposta non valida, nessun gruppo viene unito. Costo: una
chiamata per gruppo più una. `graph.resolution` (predefinito 1.0) regola quanto sono fini le
aree. A parità di grafo il risultato è sempre lo stesso (le risposte già avute vengono dalla
cache; quelle non valide no, e vengono richieste al ricalcolo dopo); quando il grafo cresce le
aree possono cambiare anche molto.

L'output è JSON: Claude Code può usarlo direttamente da terminale. Un documento già estratto non
viene ripagato (salvo `--force`); se ne esce una nuova versione si rifà.

`graph build` va nello stesso ordine di `graph pro-export` (prima i video, poi blog e pagine, per
ultima la biblioteca; i più nuovi prima) e ha gli stessi filtri, misurati allo stesso modo:

- `--tipo video|blog|pagina|biblioteca` (ripetibile): solo quei tipi di fonte;
- `--min-chars N` / `--max-chars N` (0 = nessun limite): salta i documenti più piccoli o più
  grandi;
- `--limit N`: al massimo N documenti da estrarre. Già estratti, vuoti, troppo grandi o troppo
  piccoli non contano, quindi il giro dopo riparte da dove si era fermato;
- `--dry-run`: con gli stessi filtri e lo stesso `--limit` dice documenti, finestre (= chiamate
  al modello), caratteri, token circa, quanti per tipo, quanti già estratti e l'elenco dei
  saltati con titolo e caratteri. Non chiama il modello;
- `--paralleli N` (da 1 a 10, predefinito 1): chiede al modello N documenti alla volta; il
  salvataggio nel grafo resta uno alla volta. Più paralleli significa più richieste al minuto:
  con un account API dai limiti bassi arrivano errori 429, che il giro ritenta da solo (sotto).

Un errore su un documento (anche mentre se ne preparano le finestre) non ferma gli altri. Il giro
smette invece di mandare documenti nuovi, e chiude e salva quelli già in corso, quando:

- si arriva al tetto di spesa (`tetto_raggiunto`, documenti in `fermati_dal_tetto`);
- il provider rifiuta la richiesta stessa con HTTP 400, 401, 403 o 404 (chiave, modello o
  parametro sbagliati): ogni altro documento fallirebbe allo stesso modo (`fermato_per_errori`).
  Una richiesta rifiutata così non è elaborata né pagata: non resta bloccata (costo 0) e al giro
  dopo, sistemata la configurazione, viene rimandata;
- arrivano 5 errori di fila (`fermato_per_errori`). Non contano, e non azzerano il conto, le
  risposte non JSON e le chiamate già fallite o rimaste in sospeso in un giro precedente, che
  riguardano un solo documento;
- arrivano 10 risposte non valide (non JSON) senza nessun documento salvato in mezzo
  (`fermato_per_errori`): un modello che non risponde mai nel formato pagherebbe una chiamata
  per documento senza salvare nulla. Gli altri errori non contano e non azzerano il conto.

I documenti non mandati non sono errori: il giro dopo riparte da loro. Una finestra respinta con
429, 529 o un errore 5xx (non elaborata e non pagata) viene rimandata fino a 3 volte, dopo 15,
45 e 90 secondi; le finestre già risposte dello stesso documento non si richiedono. Se fallisce
anche l'ultimo tentativo il documento finisce negli errori e si riprova da solo al giro dopo.

Alla fine stampa un riepilogo JSON: documenti estratti, errori (con titolo e motivo), saltati,
spesa del giro in euro (`spesa_eur`: le chiamate del grafo prenotate durante il giro, comprese
quelle pagate ma da rifare; non le altre spese del worker, anche a cavallo di inizio mese) e, se
qualcosa è entrato nel grafo, le aree ricalcolate con la loro spesa (`spesa_aree_eur`). Un
documento finito in timeout di lettura resta bloccato (la chiamata potrebbe essere stata pagata)
finché non si controlla `provider_calls`. I documenti ritirati
dall'Archivio spariscono dal grafo. La pagina **Grafo** dell'app mostra la stessa cosa: mappa
interattiva, ricerca per problema, scheda del nodo, consigli, aree, percorso tra due nodi.

## Fonti esterne e correzioni

Gli URL nelle descrizioni sono sempre conservati come riferimenti. Con `fetch_external: true` il worker acquisisce al massimo `max_external_links` fonti per video. Repository GitHub in forma `https://github.com/owner/repo`: viene letto il README alla SHA risolta e vengono conservati path e commit. Altre pagine: HTML leggibile tramite Trafilatura, testo o Markdown, massimo 1 MB. Nessun crawling ricorsivo e nessuna autenticazione a repository privati nella prima versione.

Redirect e indirizzi DNS sono validati; la richiesta usa l’IP pubblico validato, con Host/TLS SNI originali. Query URL conservate, frammenti rimossi. Un errore non elimina il riferimento. Contenuti acquisiti e loro istruzioni sono trattati come dati, senza accesso a strumenti.

La normalizzazione è deterministica. Le correzioni del glossario sono sostituzioni esatte, approvate tramite `config.yaml`, e conservano audit per segmento. Il glossario iniziale è vuoto. **Non sono implementate correzioni LLM automatiche**, né estrazione LLM libera di relazioni: i grafi live contengono menzioni di un piccolo catalogo con identità esplicite; gli import strutturati possono aggiungere relazioni con citazioni testuali validate. Una revisione del glossario/chunker crea una nuova versione quando si riacquisisce/reimporta la fonte.

## Ricerca semantica e generazione opzionali

La demo usa feature hashing deterministico a 256 dimensioni: serve a verificare indicizzazione, filtri e citazioni. **Non equivale a un modello semantico multilingue**.

Per un endpoint OpenAI-compatible, modificare `.env`:

```dotenv
EMBEDDING_PROVIDER=openai-compatible
PROVIDER_BASE_URL=https://api.openai.com/v1
PROVIDER_API_KEY=chiave_locale
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
MAX_PAID_CALLS_PER_DAY=20
# Opzionale: nome di un modello chat disponibile sul proprio provider.
LLM_MODEL=
```

Il provider deve supportare `/embeddings`, il parametro `dimensions` e, se abilitato, `/chat/completions`. Sono esempi di configurazione, non integrazioni live già collaudate sul tuo account. Il limite predefinito è **zero chiamate a pagamento**; quello sopra è un limite di chiamate, non di euro. Vengono conservati cache, stato delle richieste e token dichiarati dal provider. Errori e richieste dall’esito incerto non vengono ritentati automaticamente: controllare `provider_calls` prima di intervenire sul relativo record.

Cambiare modello, endpoint, dimensione o chunker crea un namespace separato. Riavviare i servizi e richiedere la reindicizzazione dei documenti attivi:

```powershell
docker compose up -d --force-recreate worker ui
docker compose exec worker knowledge-rag reconcile
```

La chat rilegge testo e versione attiva da PostgreSQL dopo il recupero Qdrant; scarta documenti ritirati e versioni precedenti. Applica filtri per canale, tag e data. Con un LLM valida anche i numeri delle citazioni, ma questo controllo non garantisce da solo che ogni frase sia corretta: i passaggi sono sempre mostrati per la verifica.

## CLI e recupero degli errori

```powershell
docker compose exec worker knowledge-rag status
docker compose exec worker knowledge-rag ask "Come funziona l'outbox?"
docker compose exec worker knowledge-rag export
docker compose exec worker knowledge-rag retry ID_JOB
docker compose exec worker knowledge-rag retry-index ID_EVENTO
docker compose exec worker knowledge-rag reconcile
docker compose exec worker knowledge-rag withdraw ID_DOCUMENTO
```

Acquisizione e indicizzazione hanno stati separati. Un guasto Qdrant lascia gli originali salvati. Il worker aggiorna l’outbox in modo idempotente e ritenta gli errori con backoff fino al limite. Job interrotti vengono ripresi alla scadenza del lease; heartbeat e token impediscono a un vecchio worker di confermare un job assegnato a un altro. Le versioni precedenti e le evidenze rimangono nell’archivio, ma il loro contributo viene ritirato dalla ricerca corrente.

`reconcile` confronta gli ID attesi con i punti presenti nel namespace corrente e accoda i punti mancanti; inoltre ritira le proiezioni note di versioni inattive. Le vecchie collezioni di modelli diversi sono conservate e vanno eventualmente gestite separatamente, dopo averne verificato l’uso. Il ritiro di un documento non elimina le evidenze di altre fonti sulla stessa relazione.

## Sviluppo e test

Con Python 3.12/3.13 e uv:

```powershell
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

Senza server i test rapidi usano SQLite **solo come doppio di test** e Qdrant locale in memoria. L’applicazione e le migrazioni richiedono PostgreSQL. I test PostgreSQL sono saltati se `TEST_DATABASE_URL` non è impostato.

Per integrazione, creare un **database di test separato**:

```powershell
docker compose exec postgres createdb -U knowledge knowledge_test
$env:TEST_DATABASE_URL="postgresql+psycopg://knowledge:knowledge@localhost:5432/knowledge_test"
$env:TEST_QDRANT_URL="http://localhost:6333"
uv run pytest -q
```

Adattare la password se modificata. Ogni test PostgreSQL crea e rimuove uno schema isolato. La CI verifica anche migrazioni, immutabilità delle revisioni, Qdrant server, build Docker e salute Streamlit. I test YouTube e provider usano fixture e HTTP simulato; il collaudo sui canali reali e sulle chiavi dell’utente resta separato.

## Backup

PostgreSQL contiene originali, configurazioni di elaborazione, versioni ed evidenze: è il backup indispensabile. Con Python sul PC:

```powershell
python scripts/backup.py
```

Il dump binario viene scritto in `backups/` senza passare dalla redirezione testuale PowerShell. Salvare anche `.env` e `config.yaml` in un luogo privato. Per provare il ripristino in un **database nuovo**, senza sovrascrivere quello in uso:

```powershell
python scripts/restore.py backups/NOME_BACKUP.dump --database knowledge_restore
```

Per snapshot Qdrant vedere la documentazione ufficiale nelle note tecniche. In alternativa Qdrant è ricostruibile dal database con `reconcile`; un modello embedding a pagamento può richiedere chiamate aggiuntive se manca la cache.

## Stato e documentazione

- Implementati: base locale, acquisizione/import, versionamento e audit, outbox, Qdrant, grafi SQL con evidenze, UI e retrieval citato; provider esterni configurabili.
- **LightRAG non integrato.** È implementata l’alternativa prevista dalla specifica: Qdrant con espansione del grafo canonico SQL. La prova di compatibilità LightRAG e il mapping dei suoi storage restano un incremento separato; non viene richiesta Apache AGE.
- Ancora da collaudare localmente con l’utente: canali reali, blocchi trascrizioni, provider embedding/chat e costi effettivi.
- Incrementi successivi: patch LLM con revisione, classificazioni/riassunti, tassonomie normalizzate, file documentali GitHub selezionati, LightRAG, hosting e autenticazione remota.

La UI è pensata per uso locale; le porte pubblicate sono limitate a `127.0.0.1`. Codice in `src/knowledge_rag`, schema/migrazioni in `migrations`, fixture e test in `tests`. La specifica originale è in [docs/SPECIFICA.md](docs/SPECIFICA.md); decisioni e query dello schema implementato in [docs/ARCHITETTURA.md](docs/ARCHITETTURA.md).
