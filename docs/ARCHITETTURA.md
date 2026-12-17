# Architettura implementata — v0.1

La richiesta operativa dell’utente autorizza lavoro e commit direttamente su `main`, sostituendo la proposta di branch/PR presente nella specifica originale. Nessun deployment remoto è previsto.

## Autorità, identità e versioni

Ogni tabella canonica ha una PK UUID `id`; i riferimenti usano `document_id`, `version_id`, `chunk_id`, `graph_id`. Gli ID YouTube sono separati. Date PostgreSQL `timestamptz`, UTC; UI Europe/Rome. I dati flessibili sono JSONB. Documenti, versioni e grafi sono distinti e le entità hanno una chiave esplicita (URL o identità concettuale), senza fusione fuzzy.

L’hash di revisione include segmenti, testo importato, metadati, asserzioni strutturate e configurazione di elaborazione. Le versioni sono immutabili; una fonte tornata a un contenuto già acquisito riattiva la revisione esistente. Un aggiornamento identico aggiorna `last_checked_at` e non duplica la versione. PostgreSQL rifiuta modifiche dirette a versioni, segmenti, chunk, audit e grafo; verifica che la versione attiva appartenga al documento.

La migrazione iniziale usa uno snapshot dello schema (`migrations/schema_v1.py`) che non deve essere aggiornato quando cambiano i modelli. Cambiamenti futuri richiedono una nuova migrazione. La specifica contiene uno schema concettuale: la query seguente usa i nomi effettivamente implementati.

```sql
SELECT s.canonical_name AS subject,
       r.predicate,
       t.canonical_name AS object,
       e.quote, e.chunk_id, d.id AS document_id, g.version_id
FROM documents d
JOIN document_graphs g ON g.version_id = d.active_version_id
JOIN relation_evidence e ON e.graph_id = g.id
JOIN relations r ON r.id = e.relation_id
JOIN entities s ON s.id = r.subject_entity_id
JOIN entities t ON t.id = r.object_entity_id
WHERE d.enabled AND d.id = :document_id;
```

Una citazione di relazione è validata rispetto a un chunk prima del commit. Il grafo attivo è ottenuto filtrando versione attiva e documento abilitato; le evidenze storiche non vengono fisicamente cancellate. Due fonti possono condividere una relazione e conservarne evidenze separate. Il modello registra affermazioni delle fonti, non ne certifica la verità.

## Indicizzazione e retrieval

Gli eventi `index_outbox` vengono inseriti nella transazione che crea la revisione. Il worker mantiene il lock dell’evento durante le operazioni esterne e aggiorna `index_manifest` solo al successo. Gli ID punto sono UUIDv5 di namespace e chunk. Se il processo cade dopo l’upsert, il retry usa gli stessi ID; non esiste una transazione distribuita.

Le azioni di ritiro sono valutate sulla situazione canonica corrente: un vecchio evento di cancellazione non rimuove una versione nel frattempo riattivata. Modifiche e ritiri accodano eventi per tutti i namespace conosciuti della revisione. Il manifest descrive una proiezione; la query PostgreSQL sulla versione attiva è l’ultima autorità sulla citabilità. Un mancato export non invalida il salvataggio canonico e può essere recuperato con `export`.

Il retrieval usa Qdrant più menzioni/relazioni SQL, rilegge chunk e versione canonici, applica vincoli di data/canale/tag e ricostruisce il timestamp dai segmenti originali. Oversampling fino ad almeno 100 candidati limita l’effetto di punti obsoleti; non è una garanzia di recall su archivi arbitrariamente grandi. Il filtro canonico impedisce di citare punti vecchi anche se la loro eliminazione è in ritardo.

## Job, budget e contenuti esterni

Job persistenti con chiavi di deduplicazione, retry/backoff, lease, heartbeat e token di assegnazione. Claim con `FOR UPDATE SKIP LOCKED`. L’ingestione usa un advisory lock transazionale globale nella prima versione: semplifica la deduplicazione di fonti/entità a costo di limitare il throughput di scrittura. Le richieste ai provider sono memorizzate con input, endpoint e modello nella chiave cache; prenotazione sotto advisory lock e budget giornaliero in UTC. Limite di chiamate, non limite monetario.

I dati originali delle trascrizioni rimangono nei segmenti e nel JSON acquisito. Quando un segmento supera la dimensione del chunk viene suddiviso, mantenendo il legame al segmento intero: il timestamp porta all’inizio del segmento, non a una parola precisa. Le patch del glossario contengono testo prima/dopo; la normalizzazione è una patch separata. Non si applicano patch LLM in questa release.

Il lettore web valida gli IP e li usa nella connessione per evitare un secondo DNS non validato; valida ogni redirect e limita i byte decodificati. Il lettore GitHub risolve il commit e acquisisce il README a quella SHA. Le pagine sono fonti indipendenti, deduplicate per chiave canonica e revisione, con link dai documenti originari. Una revisione esterna è controllata quando un nuovo riferimento/job la acquisisce: non c’è ancora un polling autonomo di tutti i README già salvati.

## LightRAG e limiti deliberati

È attivo un solo percorso: `retrieval.retrieve` con Qdrant e grafo SQL. LightRAG non è una dipendenza e non viene dichiarato operativo. Il README upstream consultato elenca Qdrant e backend PostgreSQL/AGE; non basta per garantire che versionamento, ritiro e citazioni coincidano con quelli canonici.

Per un futuro spike fissare una release e verificare: storage interni, necessità di AGE, mapping in `rag_id_map`, fonti di ogni risultato, aggiornamento/rimozione di un solo contributo, recovery e numero chiamate. Non attivare una seconda estrazione LLM parallela a quella applicativa.

La prima versione non comprende hosting remoto, autenticazione UI, audio-to-text, text-to-SQL generativo, tassonomie normalizzate, riassunti e classificazioni LLM, crawling di documentazione multi-pagina, correzioni LLM con revisione o LightRAG. Il budget e il provider sono opzionali; il flusso deterministico rimane disponibile.

## Fonti tecniche verificate

- YouTube playlistItems: https://developers.google.com/youtube/v3/docs/playlistItems/list
- Trascrizioni e limitazioni: https://github.com/jdepoix/youtube-transcript-api (installato 1.2.4)
- Qdrant client / `query_points`: https://qdrant.tech/documentation/quickstart/ (client 1.19.1, server fissato 1.19.2)
- Qdrant server release: https://github.com/qdrant/qdrant/releases/tag/v1.19.2
- Snapshot: https://qdrant.tech/documentation/snapshots/
- LightRAG storage: https://github.com/HKUDS/LightRAG/blob/main/docs/ProgramingWithCore.md
- Dipendenze Python esatte e hash: `uv.lock`; riproduzione con `uv sync --frozen`.

## Radar v2 — fase 1

Specifica: [SPECIFICA_V2.md](SPECIFICA_V2.md). Migrazione `0002` (tabelle esplicite, nessuno snapshot).

- `source_feeds`: feed RSS/Atom seguiti. `items`: unità di notizia, una per video/articolo e una per ogni notizia di un numero di newsletter; `item_key` univoco rende idempotenti le acquisizioni ripetute. `enrichments`: interpretazioni del modello (riassunto, novità, argomenti, entità, rilevanza) con modello e versione del prompt; il testo della fonte resta in `document_versions`.
- Il job `sync` esegue canali (uno alla volta, isolati), feed e biblioteca in modo indipendente: un errore di una fonte non blocca le altre e viene riportato nel job.
- I numeri TLDR sono acquisiti con `fetch_public` (stesse protezioni SSRF) e divisi in notizie dai titoli `<h3>` con link; sponsor e moduli sono esclusi.
- La biblioteca (`library_note`) è montata in sola lettura, importata come documenti ricercabili con item `reference`, mai inviati all'LLM. La data è solo quella dichiarata nell'intestazione della nota, mai la data del file.
- Arricchimento: pre-filtro locale gratuito (parole chiave/esclusioni), poi LLM con output JSON validato; URL di entità accettati solo se presenti nel testo della fonte. Il worker lavora a lotti quando non ci sono job.
- Costi: `provider_calls.cost_eur` è prenotato con una stima pessimistica (~3 caratteri per token, output massimo) sotto advisory lock e sostituito dal costo dei token dichiarati. Errori 429/5xx/529 e connessione rifiutata sono `retryable` (stima azzerata, nuovo tentativo permesso); lo stesso vale per la richiesta rifiutata con 400/401/403/404 (non elaborata né pagata), che però risale come errore e non viene ritentata da sola. Gli altri errori dall'esito incerto restano `failed` e richiedono revisione. Senza `MONTHLY_BUDGET_EUR` né `MAX_PAID_CALLS_PER_DAY` nessuna chiamata a pagamento è permessa.
- Embedding `local`: endpoint OpenAI-compatible senza chiave (Ollama), non registrati come chiamate a pagamento; namespace Qdrant distinto per URL, modello e dimensione.
- Nessuna nuova dipendenza: client Anthropic via HTTP (`/v1/messages`), parsing RSS e HTML con la libreria standard.

## Radar v2 — fase 2: eventi e digest settimanale

Migrazione `0003`: `events`, `event_items`, `digests`, `notifications`. Codice: `events.py` (funzioni pure: settimane ISO in Europe/Rome, prompt, validazione, Markdown) e `weekly.py` (flusso su database, file ed email).

- Settimana: lunedì 00:00 – lunedì successivo, ora di Roma. Un item appartiene alla settimana della sua data di pubblicazione (o di prima acquisizione se la data manca).
- Raggruppamento: una chiamata LLM per settimana con le notizie sopra `digest.min_relevance` (al massimo `max_candidates`) e gli eventi delle 3 settimane precedenti; se un tema continua, il modello riusa lo slug. Numeri di notizia validati (in elenco, una sola volta). Rigenerare una settimana sostituisce le sue appartenenze e cancella gli eventi rimasti senza item; le altre settimane non cambiano. Uno slug che coincide con un evento vecchio non correlato riceve il suffisso della settimana.
- Fonti primarie: URL `github.com/<owner>/<repo>` dalle entità e dagli item, poi l'articolo originale delle notizie di newsletter; letti con `read_external` (stesse protezioni SSRF) e salvati come documenti versionati e indicizzati. Un errore di lettura non blocca la spiegazione.
- Spiegazione: una chiamata per evento con fonti numerate; citazioni fuori intervallo rimosse; ricalcolata solo se cambiano prompt, modello o testo delle fonti (`input_hash`). Budget esaurito o provider non disponibile fermano il ciclo ma il digest viene comunque scritto, con i riassunti degli item al posto della spiegazione.
- File: `RADAR_DIR` (montato come `./radar`) viene riscritto in modo atomico e solo se il contenuto cambia; pensato per essere committato. Email via SMTP, una per destinatario e settimana (`notifications`).
- `ANTHROPIC_THINKING`/`ANTHROPIC_EFFORT` aggiungono `thinking`/`output_config.effort` alla richiesta solo se impostati: con `claude-haiku-5-5` il ragionamento attivo per default consumava gran parte di `max_tokens` e troncava il JSON.
- Esecuzione settimanale dal Pianificatore attività di Windows (`scripts/weekly-radar.ps1`), non dal worker: il commit e il push di `radar/` richiedono le credenziali git dell'host, e l'email deve partire dopo il push perché i link funzionino.
- Non inclusi: pagina UI dei digest, server MCP (F3), Twitter/X.
