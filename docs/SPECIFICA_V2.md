# Knowledge RAG v2 — Radar delle novità

Versione: 2.0 · Data: 27 novembre 2026 · Sostituisce la direzione di `SPECIFICA.md` (v1), di cui conserva le regole di provenienza, versionamento e outbox.

Documento di progetto: descrive decisioni e proposte da implementare. Le parti marcate «da verificare» non sono ancora state provate.

## 1. Obiettivo

L'app non è un archivio di trascrizioni: è un **radar delle novità** su AI, ingegneria e robotica, prima per l'utente e poi per il team.

Deve:

1. **Accorgersi da sola** di cosa è uscito (video, newsletter, blog, repository, paper), senza che l'utente lo sappia prima.
2. **Raggruppare** le fonti che parlano della stessa cosa in un unico **evento** (es. «uscito claude-mode»).
3. **Spiegare** ogni evento: cos'è, come si usa, perché può servire, con fonti citate (canale, data, timestamp, link a repository e paper).
4. **Avvisare** quando compare un evento rilevante.
5. Produrre una **scheda settimanale** con le novità e ciò che ci si è persi.
6. Essere **interrogabile da persone e da agenti** (Claude Code, Claude Desktop, agenti del team) tramite un server MCP e file `.md` leggibili.

Esempio guida: «Questa settimana è uscito claude-mode. Non lo sapevo: ricevo un avviso, apro la scheda con spiegazione e fonti (video con timestamp, README, annuncio), oppure dico a un agente "leggi l'evento claude-mode dal radar e spiegami come usarlo in questo progetto".»

## 2. Cosa resta della v1

Restano invariati: PostgreSQL come fonte autorevole, Qdrant come indice ricostruibile, versioni immutabili, segmenti con timestamp, chunk, outbox transazionale, job riprendibili, distinzione fra contenuto della fonte e interpretazione del modello, export Markdown rigenerabili.

Cambia la priorità: l'unità principale per l'utente diventa l'**evento**, non il singolo video. LightRAG è sospeso: lo strato eventi + grafo SQL copre il bisogno.

## 3. Fonti

Un modello generico `source_feeds` sostituisce l'idea di soli «canali YouTube». Ogni feed ha tipo, riferimento, stato, ultimo controllo e argomenti attesi.

| Fonte | Tipo | Metodo | Stato |
| --- | --- | --- | --- |
| @dariofontanel | YouTube | Data API + trascrizioni | Da configurare |
| @michelecottiai | YouTube | Data API + trascrizioni | Da configurare |
| @giovannibeggiato | YouTube | Data API + trascrizioni | Da configurare |
| @riccardobellicontarini | YouTube | Data API + trascrizioni | Da configurare |
| Simone Rizzo (`UCbMlkb79E12CwveGAtdFj-A`, canale del video `f-NSGgGsTLo`) | YouTube | Data API + trascrizioni, **solo video dal 1/1/2026** | Deciso |
| TLDR AI | Newsletter | RSS `https://tldr.tech/api/rss/ai` (da verificare) | Da configurare |
| TLDR (Tech) | Newsletter | Pagina web/archivio; RSS dedicato non confermato | Da verificare |
| AlphaSignal | Newsletter | RSS `https://alphasignal.ai/feed.xml` dichiarato in `alphasignal.ai/llms.txt` (da verificare) | Da configurare |
| Medium | RSS per tag (fase 1); Daily Digest via casella dedicata (fase 4) | `medium.com/feed/tag/artificial-intelligence` | Fase 1 |
| Cartella `libri` | 175 file in ~30 cartelle per argomento: 115 `.md`, 55 PDF (libri e paper), pochi altri | **Biblioteca di riferimento**, non novità: import e indicizzazione con embedding locali, nessuna chiamata LLM di default; collegata agli eventi pertinenti | Analizzata |
| Release GitHub, arXiv, blog ufficiali | Fonti primarie | RSS/Atom | Incremento successivo |

Note:

- La playlist `WL` (Guarda più tardi) è privata: non è leggibile con una semplice chiave API.
- Ogni feed può avere una data minima propria (`since`), che prevale sulla finestra iniziale globale.
- Una newsletter è un **documento contenitore**: ogni notizia/link al suo interno diventa un **item** separato, collegato all'uscita della newsletter. Gli item sono la materia prima degli eventi.
- Le newsletter sono testo: non hanno il problema dei blocchi sulle trascrizioni YouTube.
- Contenuti delle fonti trattati sempre come dati, mai come istruzioni.

### Import della cartella `libri`

- La cartella di primo livello (e sottocartella) diventa tag/argomento.
- 19 `.md` hanno un'intestazione `data GG/MM/AAAA` e 14 una riga `link : URL` (YouTube, GitHub, siti): vanno lette come data e URL della fonte. Gli altri `.md` sono in gran parte copie di README/documentazione: data «non nota», mai usata come data di pubblicazione.
- PDF: estrazione testo locale; i libri lunghi sono solo ricercabili, non riassunti dall'LLM (costo).
- Esclusi: `.msi`, `.zip`, `.ipynb` e altri binari.
- `progetti_maggioli_git`: incluso (confermato dall'utente: nessun contenuto privato).
- I libri sono per uso personale: non vanno condivisi con il team senza verificare la licenza.

## 4. Provider: oggi Anthropic, domani modello aziendale

Interfaccia unica `LLMProvider` / `EmbeddingProvider` con due implementazioni:

| Ruolo | Oggi (test personale) | Domani (team) |
| --- | --- | --- |
| LLM arricchimento (estrazione, classificazione) | Anthropic, modello piccolo ed economico (es. Haiku), configurabile | Qwen aziendale via endpoint OpenAI-compatible |
| LLM spiegazioni eventi e digest | Anthropic, stesso modello o superiore solo per il digest | Qwen aziendale |
| Embedding | **Locale**: Qwen3-Embedding via Ollama (OpenAI-compatible), gratis | Qwen embedding aziendale |
| Vision (frame/slide dei video) | Non nella prima versione | Qwen vision, valutazione successiva |

Motivi: Anthropic non offre un'API di embedding; usare da subito un embedding Qwen locale rende il passaggio al modello aziendale un cambio di endpoint e namespace, non di architettura.

Budget: credito iniziale circa 10 €, tetto configurato **20 € al mese**. Requisiti:

- Tetto di spesa in **euro** (non solo numero di chiamate), calcolato dai token riportati dal provider e da prezzi per modello configurati in `config.yaml`.
- Blocco automatico al superamento del tetto giornaliero/mensile, con stato visibile nella UI.
- Cache per input + modello + versione prompt: nessuna chiamata ripetuta per lo stesso contenuto.
- Filtro economico prima dell'LLM: dedup, lunghezza minima, pre-filtro per parole chiave/embedding rispetto agli interessi.
- I costi effettivi si misurano sui primi giorni reali; nessuna stima promessa in anticipo.

## 5. Pipeline

1. **Raccolta**: il worker controlla ogni feed (all'avvio e ogni N minuti). Nuovi elementi → documenti/versioni come in v1.
2. **Item**: le newsletter vengono divise in item (titolo, testo, link). Video, articoli e README sono item di sé stessi.
3. **Arricchimento LLM** per item, output JSON validato:
   - riassunto breve (2–3 frasi);
   - entità con tipo (prodotto, libreria, modello, azienda, paper, persona) e identificatori verificabili (URL repo, arXiv ID);
   - `novelty`: annuncio nuovo / aggiornamento / tutorial su cosa esistente / opinione;
   - argomenti dalla tassonomia configurata;
   - punteggio di rilevanza rispetto agli interessi in `config.yaml`, con motivazione breve.
   Il risultato è registrato come interpretazione (modello, versione prompt, data), separato dal testo della fonte.
4. **Clustering in eventi**: un item si aggancia a un evento esistente se condivide un'entità principale con identificatore uguale, oppure se è molto simile per embedding entro una finestra temporale (es. 14 giorni). Casi dubbi: conferma LLM. Altrimenti nasce un nuovo evento.
5. **Spiegazione evento**: generata (o aggiornata quando arrivano nuove fonti) da tutte le fonti dell'evento: *cos'è*, *cosa c'è di nuovo*, *come si usa / da dove partire*, *perché può interessarti*, *fonti*. Ogni affermazione rimanda a un passaggio citato; se le fonti non bastano, lo dice.
6. **Fonti esterne**: i link principali dell'evento (repo, paper, annuncio ufficiale) vengono acquisiti come documenti (README a SHA fissata, abstract arXiv, pagina) e allegati all'evento.
7. **Indicizzazione** Qdrant via outbox (come v1).
8. **Avvisi** per eventi sopra soglia.
9. **Digest settimanale** generato ogni **lunedì alle 7:00 (Europe/Rome)**, configurabile, e su richiesta.

Ogni passo ha stato, tentativi ed errore propri; un errore LLM non blocca raccolta e archivio.

## 6. Modello dati — aggiunte

| Tabella | Contenuto essenziale |
| --- | --- |
| `source_feeds` | tipo (`youtube_channel`, `rss`, `email`, `folder`, `github_releases`), riferimento, nome, argomenti, `enabled`, `last_checked_at` |
| `items` | `document_id`/`version_id` di origine, posizione nella newsletter, titolo, testo, URL principale, `published_at`, `first_seen_at` |
| `enrichments` | `item_id`, riassunto, novelty, argomenti, rilevanza + motivo, modello, versione prompt, costo, stato |
| `item_entities` | `item_id`, `entity_id`, ruolo (principale/menzionata), citazione |
| `events` | titolo, entità principale, tipo, `first_seen_at`, `last_update_at`, rilevanza, stato (`nuovo`, `letto`, `archiviato`, `ignorato`) |
| `event_items` | `event_id`, `item_id`, motivo dell'aggancio (identificatore / similarità / conferma LLM), punteggio |
| `event_explanations` | `event_id`, versione, testo, citazioni (`chunk_id`, timestamp, URL), modello, prompt, data |
| `digests` | periodo (settimana ISO), versione, contenuto Markdown, eventi inclusi, modello, data |
| `notifications` | `event_id`/`digest_id`, canale, destinatario, stato invio, data |
| `interests` | profilo interessi (per ora uno; in futuro per utente/team): argomenti, parole chiave, esclusioni, soglia avviso |
| `cost_ledger` | chiamata, modello, token in/out, costo stimato in euro, giorno |

`entities` della v1 viene riusata: le entità estratte diventano i nodi del grafo; `item_entities` e gli eventi ne sono le evidenze.

## 7. Uscite

### Scheda settimanale (`data/digests/2026-W48.md` + pagina UI)

```markdown
# Radar — settimana 48 (23–29 novembre 2026)

## In evidenza
### claude-mode — nuova funzione di Claude
Cos'è: … · Cosa c'è di nuovo: … · Come iniziare: … · Perché ti interessa: …
Fonti: [Video — Canale X, 25/11, 04:12](https://youtu.be/ID?t=252) · [Repository](…) · [Annuncio](…)

## Altre novità
- …

## Ti sei perso
- Video/articoli rilevanti non legati a eventi principali
```

### Cartella per evento (per agenti che leggono file)

`data/events/<slug-evento>/` con `EVENT.md` (spiegazione + indice fonti) e un `.md` per ogni fonte (trascrizione con timestamp, README, abstract). Rigenerata da PostgreSQL.

### Avvisi

Canale scelto: **email** (SMTP configurabile in `.env`). Telegram e ntfy restano alternative future. Contenuto: titolo evento, una riga di spiegazione, link alla scheda. Limite di avvisi al giorno e raggruppamento per non disturbare.

## 8. Accesso per agenti: server MCP

Nuovo servizio `mcp` nel Compose (Python, SDK MCP ufficiale), trasporto stdio per uso locale e HTTP per il team in seguito. Sola lettura.

| Tool | Descrizione |
| --- | --- |
| `get_weekly_digest(week?)` | Digest della settimana (default corrente) |
| `list_new_events(since?, topic?, min_relevance?)` | Eventi recenti con riassunto |
| `get_event(event_id \| slug)` | Spiegazione completa e tutte le fonti |
| `search(query, since?, topic?, source_type?)` | Ricerca semantica con passaggi citati |
| `get_document(document_id, include_timestamps?)` | Testo completo della fonte |
| `get_entity(name)` | Entità, eventi e fonti collegati |

Uso tipico in un progetto: «usa il radar: cosa è uscito questa settimana su agenti di coding? Leggi il README dell'evento X e proponi come integrarlo qui».

Le risposte del server includono sempre `document_id`, `version_id`, URL e timestamp, così l'agente può citare.

## 9. UI

- **Novità** diventa feed di eventi: non letti in alto, filtri per argomento/rilevanza/periodo, pulsanti letto/ignora/importante.
- **Evento**: spiegazione, fonti in ordine di data, link con timestamp, entità collegate.
- **Digest**: settimane passate.
- **Fonti**: gestione feed (YouTube, RSS, email, cartelle) e stato ultimo controllo.
- **Costi**: spesa giorno/mese per modello, tetto residuo.
- Restano Archivio, Grafo, Chat, Elaborazioni.

## 10. Verso il team

Prima versione personale e locale. Scelte che preparano il team senza costi ora:

- Provider dietro interfaccia: il modello Qwen aziendale si collega via endpoint OpenAI-compatible.
- Tabella `interests` già pensata per più profili.
- MCP via HTTP abilitabile per un server condiviso.
- Nessun dato personale (es. email) necessario al funzionamento base; la lettura email è opzionale.

Rimandati: autenticazione multiutente, hosting su server aziendale, permessi per fonte.

## 11. Incrementi

### F1 — Fonti reali e arricchimento
Provider Anthropic + embedding Qwen locale (Ollama), tetto in euro, `source_feeds`, canali YouTube reali, RSS TLDR AI e AlphaSignal, import cartella `libri`, `items` + `enrichments`.
Accettazione: con i feed reali compaiono item arricchiti; il tetto blocca le chiamate; nessun item arricchito due volte; un errore LLM non blocca la raccolta.

### F2 — Eventi e digest
Clustering, spiegazioni con citazioni, digest settimanale, feed Novità rifatto.
Accettazione: più fonti sulla stessa novità producono un solo evento; ogni spiegazione ha citazioni verificabili; il digest si rigenera identico dagli stessi dati.
Stato (04/12/2026): implementata senza la pagina UI; digest come file in `radar/`, email SMTP anticipata da F4, esecuzione dal Pianificatore attività di Windows. Dettagli in `ARCHITETTURA.md`.

### F3 — Server MCP
Tool di sola lettura, istruzioni di configurazione per Claude Code e Claude Desktop su Windows.
Accettazione: da Claude Code si ottengono digest, evento e documento con citazioni.

### F4 — Avvisi e fonti primarie
Avvisi email, lettura email (Medium Daily Digest), release GitHub, arXiv, blog ufficiali.

### F5 — Team ed esecuzione continua
Endpoint Qwen aziendale, server condiviso, MCP HTTP, profili interessi. Prima verificare i blocchi YouTube da IP server.

## 12. Decisioni prese e aperte

Prese (27/11/2026): avvisi via email; canale Simone Rizzo dal 1/1/2026; lavoro direttamente su `main`; digest lunedì 7:00; tetto 20 €/mese; cartella `libri` come biblioteca di riferimento, inclusa `progetti_maggioli_git` (confermato: nessun contenuto privato).

Medium: in fase 1 feed RSS per tag (`medium.com/feed/tag/artificial-intelligence`); in fase 4 casella Gmail dedicata al radar (con verifica in due passaggi e password per app), su cui inoltrare il Medium Daily Digest e le altre newsletter senza RSS. La stessa casella potrà inviare gli avvisi.

Aperte: nessuna per la fase 1.
