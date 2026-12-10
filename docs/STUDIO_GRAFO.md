# Studio: grafo di conoscenza visualizzabile, interrogabile dall'agente e diviso in aree

Data: 10/12/2026. Solo studio: nessuna implementazione.

**Fonti**
- Le 8 trascrizioni Whisper aggiunte il 10/12, lette per intero (`data/exports/`).
- Le repository e la documentazione degli strumenti citati, lette il 10/12/2026.

**Legenda**
- **[V]** verificato su una fonte (README, codice, API GitHub).
- **[D]** deduzione nostra.
- **[M]** affermazione di marketing o numero dichiarato dall'autore, non verificato da terzi.

---

## 1. In breve

1. **Tutti i video partono dallo stesso schema**, il "metodo Karpathy": una cartella di file Markdown con tre livelli.
   - *raw*: le fonti originali, che l'LLM non modifica.
   - *wiki*: note brevi scritte dall'LLM e collegate con `[[wikilink]]`.
   - *schema*: un file di regole (CLAUDE.md) che dice all'agente come lavorare.

   L'agente legge prima un indice e poi apre solo 2-3 note.
2. **In quasi tutti i video il "grafo" è implicito**: sono i wikilink, che Obsidian disegna. Va bene per vedere e per far "camminare" l'agente di nota in nota. Ma gli archi sono tutti uguali, senza tipo e senza confidenza, e non si possono interrogare in modo strutturato (percorsi, vicini, aree).
3. **Graphify è l'unico strumento che costruisce un grafo esplicito.** Produce nodi, archi con tipo e confidenza (`EXTRACTED` / `INFERRED` / `AMBIGUOUS`) e aree trovate in automatico (comunità Leiden). Si vede in HTML e in Obsidian, con colori per area, e un agente lo interroga da CLI o da MCP (`shortest_path`, `get_neighbors`, `get_community`, `god_nodes`). [V]
4. **Per "distinguere il grafo ad aree" servono due tipi di aree**, da combinare:
   - aree **dichiarate**: tipo di nodo, fonte, argomento scelto da noi. Sono stabili.
   - aree **emergenti**: comunità calcolate sul grafo e poi battezzate da un LLM, come i "community reports" di GraphRAG. Mostrano raggruppamenti che non avevamo previsto.
5. **La nostra app ha già metà dell'opera.**
   - Le tabelle `entities`, `relations` e `relation_evidence` con citazioni hanno lo stesso modello dati di GraphRAG e LightRAG.
   - Haiku estrae già le entità da ogni notizia e da ogni video: 3.415 menzioni su 1.042 elementi analizzati.

   Mancano quattro cose: relazioni tipizzate, comunità con nome, strumenti di query per l'agente e una vista grafica decente. Il dettaglio è nella sezione 8.

---

## 2. Cosa insegnano i video

| Video | Idea centrale sul grafo | Da tenere |
|---|---|---|
| **Corso Second Brain 2h** (Beggiato) | Vault Obsidian con 11 cartelle, note atomiche, hub and spoke | Frontmatter con `summary` (l'agente legge solo quello per decidere se aprire la nota), `_index` per cartella, `llms.txt` come ingresso unico, gate di qualità con 6 regole (frontmatter completo, ≤300 righe, ≥3 wikilink, 0 link rotti, 0 orfani, 1 sola componente connessa). Tabella "quando servono i vettori": oltre circa 2.500 note |
| **Ho ri-creato il mio secondo cervello** (Cotti) | RAW/WIKI di Karpathy con `overview`, `index`, `log` | **Regola dei conflitti**: il dato nuovo vince; se due fonti arrivano insieme in contrasto, l'agente chiede; se è un'evoluzione, scrive "una verità con la traiettoria". Check di salute notturno (orfani, link rotti, link non reciproci, contraddizioni, buchi) |
| **18 tips** (Ben AI) | Il grafo visivo "non dà valore": conta il routing | `agents.md` come **routing table** ("a map, not a manual", <200 righe), indice per sottocartella, salvare *insight* e non dati grezzi, ottimizzatore settimanale con punteggio di salute |
| **Memoria persistente** (Spagni) | PARA (Projects, Areas, Resources, Archive + Inbox) | File `Hot` (contesto caldo letto per primo) e `Index` (una riga per nota). Ammette il limite: "è un archivio, non un cervello", perché la cartella da sola non collega i puntini |
| **Graphify + Obsidian** (Hyperautomation Labs) | Grafo esplicito: "Stop feeding your AI a pile. Hand it an atlas" | God nodes, connessioni sorprendenti, honesty tags; esempio su nanoGPT (73 nodi, 76 archi, 19 comunità, zero chiamate AI); export verso Obsidian; ciclo capture → map → ask → write back |
| **Skip Obsidian** (HeyBrain) | Critica: Graphify costa token per costruire il grafo | Pubblicità di un servizio chiuso; la critica sui token però ha un fondo di verità (vedi §4) |
| **Claude Obsidian** (short) | Plugin che ingerisce fonti e le collega al vault | Rimanda a claude-obsidian (§3) |
| **LangChain / LangGraph / LangSmith** (YooCoding) | **Non** è un knowledge graph: LangGraph è un grafo di *flusso* | Pipeline di ingest a passi tracciabili con validazione umana; RAG ibrido su Qdrant. Utile come confronto: grafo di workflow e grafo di conoscenza sono cose diverse |

**Punti comuni a tutti i video**
- Una cartella locale di Markdown come fonte di verità.
- Un file di regole più gli indici, letti prima di tutto il resto.
- La separazione raw/wiki.
- Una manutenzione automatica ("lint") che controlla orfani, link rotti, duplicati e contraddizioni.
- Obsidian usato come visualizzatore, non come motore: "a Claude non interessa".

**Disaccordi**
- Valore del grafo: Ben lo considera inutile, Graphify lo mette al centro.
- Costo in token: Graphify dichiara un risparmio alla *query*, HeyBrain lo critica in *costruzione*. Probabilmente hanno ragione entrambi, perché parlano di fasi diverse.
- Organizzazione: per azionabilità (PARA), per tipo di nota (Cotti), per area di business (Ben), oppure per comunità emergenti (Graphify).

---

## 3. Le repository

### Graphify: https://github.com/Graphify-Labs/graphify [V]
- **Dati del progetto**: Apache-2.0, circa 159k stelle, creato il 04/2026. Il pacchetto PyPI è `graphifyy`, con due y. È dell'azienda Graphify Labs (YC S26), che vende anche un servizio cloud.
- **Costruzione del grafo**:
  - codice con tree-sitter, deterministico e senza LLM;
  - audio e video con faster-whisper locale;
  - documenti, PDF e immagini con subagenti LLM che restituiscono nodi e archi in JSON (**costa token**);
  - cache SHA256 per i file invariati;
  - nessun indice vettoriale: la somiglianza diventa un arco `semantically_similar_to`.
- **Output**:
  - `graph.json` in formato node-link di NetworkX: i nodi hanno `file_type` e `source_file`, gli archi `relation`, `confidence` e `confidence_score`;
  - `graph.html` interattivo, colorato per comunità;
  - `GRAPH_REPORT.md` con god nodes, connessioni sorprendenti e domande suggerite;
  - export verso Obsidian, GraphML (Gephi/yEd), Neo4j e SVG.
- **Interrogazione**:
  - `/graphify query|path|explain`;
  - CLI `graphify def|callers|callees|chain`, con risposte limitate a 2.000 token e profondità 2;
  - server MCP `graphify-mcp` con i tool `query_graph`, `get_node`, `get_neighbors`, `get_community`, `god_nodes`, `shortest_path`, `graph_stats`;
  - un hook che spinge l'agente a usare il grafo invece di Read e Grep.
- **Aree**:
  - comunità Leiden. **Attenzione: senza l'extra `[leiden]` passa a Louvain senza avvisare** e le comunità cambiano;
  - `--resolution` regola quanto sono fini le aree, `--exclude-hubs` toglie i nodi "tuttofare";
  - nell'export Obsidian le aree diventano tag `community/<nome>` con `colorGroups` già impostati e una nota `_COMMUNITY_<nome>` per area.
- **Limiti**:
  - nasce per il codice; su note e PDF la qualità dipende dall'LLM;
  - le etichette delle comunità cambiano tra un ricalcolo e l'altro;
  - il benchmark "71,5x meno token" è suo [M] e, per sua stessa ammissione, vale circa 1x su 6 file.

### LLM Wiki di Karpathy: https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f [V]
- È un "idea file" da dare all'agente.
- Tre livelli: raw, wiki, schema. Tre operazioni:
  - **ingest**: una fonte tocca 10-15 pagine;
  - **query**: le risposte buone diventano nuove pagine;
  - **lint**: contraddizioni, orfani, concetti senza pagina, riferimenti incrociati mancanti.
- `index.md` basta fino a circa 100 fonti e qualche centinaio di pagine; `log.md` è un registro cronologico interrogabile con grep.
- Suggerisce `qmd` (ricerca ibrida BM25 + vettori, con CLI e MCP) quando il wiki cresce.
- "Obsidian is the IDE; the LLM is the programmer; the wiki is the codebase."

### claude-obsidian: https://github.com/AgriciDaniel/claude-obsidian [V]
- MIT, circa 17k stelle. È un plugin di **Claude Code**, non di Obsidian: 15 skill (`wiki-ingest`, `wiki-query`, `wiki-lint`, `wiki-retrieve` BM25, `canvas`, `defuddle`…) e 3 agenti in sola lettura.
- **Struttura del vault**:
  - `.raw/`;
  - `wiki/` con `sources/`, `entities/`, `concepts/`, `questions/`, più `index.md`, `log.md`, `hot.md` (letto all'avvio da un hook), `overview.md`;
  - due registri (ledger) di fonti e affermazioni, con confidenza e stato.
- **Regole utili**:
  - "non inventare backlink per rendere il grafo simmetrico";
  - scritture transazionali con un journal per tornare indietro;
  - un lint deterministico (link morti, orfani, frontmatter incompleto). Non controlla le contraddizioni di contenuto.
- **Aree**: modalità PARA, LYT o Zettelkasten; nella Graph view i colori sono per tipo di nota.
- **Limiti**: per i PDF salva solo i metadati; **su Windows nativo non scrive nel vault, serve WSL**; non c'è un grafo interrogabile in modo strutturato, solo indice, BM25 e lettura dei file.

### Altri sistemi di riferimento (dalla ricerca)
- **Microsoft GraphRAG** (https://github.com/microsoft/graphrag) [V]:
  - estrazione LLM di entità e relazioni, poi **Leiden gerarchico**, poi un **community report** (titolo e riassunto) per ogni area, con query locali, globali e DRIFT;
  - lo schema `communities` (`parent`, `children`, `level`, `title`, `entity_ids`) è il modello da copiare per le aree annidate;
  - **in manutenzione** e costoso.
- **LightRAG** (https://github.com/HKUDS/LightRAG) [V]: molto attivo, con retrieval `local`/`global`/`hybrid`/`mix`.
  - Storage su PostgreSQL con **tabelle normali**: ha abbandonato Apache AGE. È una conferma che a questa scala non serve un database a grafo.
  - Backend Qdrant e Ollama; CLI e server MCP (`lightrag_query`, `lightrag_graph_search`, `lightrag_graph_subgraph`); WebUI con il grafo.
  - Non ha comunità.
- **Graphiti (Zep)** [V]: grafo **temporale** per la memoria degli agenti. Un fatto viene invalidato, non cancellato.
  - MCP ricco, con `group_id` per gli spazi e `build_communities`.
  - Usa Neo4j o FalkorDB e molte chiamate LLM per episodio: va bene per le conversazioni, meno per un corpus di documenti.
- **Server MCP "memory" ufficiale** [V]: entità, relazioni e osservazioni in un file JSONL. Utile solo come esempio di tool piccoli e componibili.
- **HeyBrain e Myree**: servizi chiusi a pagamento; formato e algoritmi non noti; non esportabili. Da escludere per il nostro caso.

---

## 4. Concetti chiave (glossario)

- **Grafo implicito vs esplicito**
  - *Implicito*: i link tra note, letti dall'agente un file alla volta.
  - *Esplicito*: nodi e archi salvati in una struttura (JSON o tabelle) su cui si fanno query: vicini, percorsi, comunità.
  - Il primo è comodo per scrivere, il secondo è veloce per cercare.
- **Arco tipizzato**: la relazione ha un nome (`usa`, `cita`, `contraddice`, `aggiorna`, `parte_di`, `alternativa_a`). I wikilink di Obsidian non lo hanno: il tipo vive solo nella frase intorno al link. Nel corso da 2 ore è un'"ontologia soft".
- **Confidenza o provenienza**:
  - `EXTRACTED`: scritto nella fonte, con citazione;
  - `INFERRED`: dedotto, con un punteggio;
  - `AMBIGUOUS`: da rivedere.

  Senza questa distinzione un grafo prodotto da un LLM "sembra sapere" più di quanto sa.
- **God node / hub**: nodi da cui passano moltissimi archi, per esempio "Claude" o "OpenAI". Utili per orientarsi, dannosi per le comunità: vanno pesati o esclusi.
- **Comunità (Leiden/Louvain)**: gruppi di nodi più collegati tra loro che con il resto. Leiden garantisce comunità connesse ed è gerarchico, cioè con aree e sotto-aree.
- **Community report**: il nome e il riassunto di un'area scritti da un LLM a partire dai nodi e dagli archi dell'area. Sono le "aree con un nome".
- **Hub and spoke / MOC / `_index`**: note-indice che tengono tutto connesso ed evitano gli orfani.
- **Progressive disclosure**: l'agente legge prima `summary` o indice, poi apre la nota solo se serve. È lo stesso principio del budget di 2.000 token nelle risposte di Graphify.
- **Lint / health check**: un controllo periodico che produce un referto senza correggere da solo ("dammi solo il referto").
- **Vettori ≠ grafo**: la ricerca semantica trova testi *simili*, il grafo trova testi *collegati* (anche a 2-3 salti). Funzionano meglio insieme (GraphRAG, LightRAG "mix").

---

## 5. Come dividere il grafo in aree: le opzioni

Ogni nodo può avere più etichette nello stesso momento. La UI poi sceglie come colorare e filtrare.

| Asse | Da dove viene | Costo | Stabilità | Esempio |
|---|---|---|---|---|
| **Tipo di nodo** | estrazione (modello, azienda, libreria, paper, persona, concetto, video) | 0 | alta | colorare tutte le librerie |
| **Fonte** | dato già noto (YouTube, newsletter, blog ufficiale, libro) | 0 | alta | solo ciò che viene dai libri |
| **Argomento dichiarato** | elenco di temi deciso da noi (agenti di coding, RAG, second brain, modelli open…) assegnato dall'LLM | basso | alta | "tutto sull'area second brain" |
| **Comunità emergente** | Leiden sul grafo + nome dato da Haiku | basso (una chiamata per area) | media, cambia quando cresce il grafo | scoprire che "MCP" e "memoria agenti" formano un'area |
| **Tipo di relazione** | archi tipizzati | incluso nell'estrazione | alta | solo archi `contraddice` o `alternativa_a` |
| **Tempo** | data delle fonti | 0 | alta | come è cambiata un'area mese per mese |

Per avere aree stabili (non nomi che cambiano a ogni ricalcolo) conviene:
- tenere le aree **dichiarate** come asse principale;
- usare le **comunità** come asse di scoperta;
- registrare un identificativo stabile di comunità e rinominare solo quando cambia molto. [D]

---

## 6. Come l'agente dovrebbe interrogarlo

Gli strumenti che ritornano in Graphify, LightRAG, Graphiti e nel server MCP memory [V] sono:

- `search_entities(testo, tipo?, area?)`: trovare il nodo giusto anche con un nome scritto male;
- `get_entity(id)`: descrizione, aree e citazioni;
- `neighbors(id, profondità 1-2, relazione?)`;
- `shortest_path(a, b, max_salti)`: "cosa collega X a Y?";
- `subgraph(area | lista di nodi, limite)`;
- `list_areas(livello)` e `get_area(id)`: riassunto e nodi principali;
- `god_nodes(area?)`;
- una ricerca ibrida testo + grafo, per le domande in linguaggio libero.

Regole che conviene adottare:
1. **risposte con un tetto** di nodi o token;
2. **ogni arco con le sue evidenze** (documento, minuto del video, citazione, confidenza);
3. **sola lettura** per l'agente.

LightRAG raccomanda la **CLI** per gli agenti che hanno una shell (come Claude Code) e l'**MCP** per gli altri client (Claude Desktop). [V]

---

## 7. Come visualizzarlo

| Strumento | Quando | Limite |
|---|---|---|
| **Obsidian Graph view** | grafo esportato come note `.md`; gruppi colorati per `tag:` o `path:` | lento oltre qualche migliaio di nodi; non è interrogabile dall'agente |
| **Sigma.js + Graphology** (WebGL) | grafo intero con filtri per area, migliaia o decine di migliaia di nodi | pagina web da costruire |
| **Cytoscape.js** | aree come "contenitori", layout curati | fino a qualche migliaio di nodi |
| **pyvis / streamlit-agraph** | dentro Streamlit, il "vicinato" di un'entità (1-2 salti) | rallenta oltre 1-2 mila nodi |
| **graph.html di Graphify** | pronto, colorato per comunità | legato a Graphify |
| **Gephi** (desktop) | esplorazione una tantum da GraphML | fuori dall'app |

---

## 8. Cosa vuol dire per knowledge_rag (analisi, non piano)

**Cosa c'è già** (dati del 10/12/2026):
- 1.083 documenti attivi e 14.948 chunk con citazioni in PostgreSQL, indicizzati su Qdrant.
- Le tabelle `entities`, `entity_mentions`, `relations` e `relation_evidence` (con `quote` e `confidence`). Oggi contengono solo le menzioni di 4 nomi fissi, da cui la pagina "Grafo" quasi inutile.
- Entità estratte da Haiku nelle analisi del radar: 3.415 menzioni, con questi tipi:
  - product 915, company 795, model 680, other 542, library 225, dataset 139, person 89, paper 30.
- **Rumore da pulire**: tra le entità più citate ci sono le *fonti* stesse ("AlphaSignal" 124, "Medium" 101), che non sono argomenti. Ci sono anche duplicati di nome: "Claude", "Claude Code", "Qwen4-35B-A3B"… vanno resi canonici.

**Le tre strade possibili** [D]:

| Strada | Come | Pro | Contro |
|---|---|---|---|
| **A. Graphify sopra gli export** | lanciarlo su `data/exports/` (un .md per documento) | pronto: HTML, comunità, MCP, export verso Obsidian | 1.083 documenti passano tutti dall'LLM (**costo in token alto**, da stimare su un campione); è un secondo grafo separato dal nostro, senza le nostre citazioni e versioni; comunità che cambiano |
| **B. LightRAG affiancato** | LightRAG con PostgreSQL e Qdrant propri | retrieval ibrido maturo, WebUI, MCP | duplica storage ed estrazione; niente aree/comunità; un altro servizio da mantenere |
| **C. Grafo nostro in PostgreSQL** | usare le tabelle esistenti: entità rese canoniche dalle analisi Haiku + archi tipizzati estratti con citazione; comunità calcolate con NetworkX/igraph (Leiden) e battezzate da Haiku; tabella `communities` gerarchica come GraphRAG; CLI/MCP in sola lettura; vista Sigma.js o "vicinato" in Streamlit | un solo database e un solo grafo, con versioni, ritiro dei documenti e citazioni già gestiti; aree dichiarate + emergenti; costo basso (le entità ci sono già) | più lavoro di sviluppo |

**Osservazioni**
- La pagina "Grafo" attuale e la colonna `entities` delle analisi del radar sono due mondi separati: qualsiasi strada parte dal **riconciliarli**. [D]
- Per i soli 8 video di oggi, un esperimento a costo bassissimo è la strada A su una cartella con quei file. Serve a *vedere* cosa produce un grafo esplicito prima di decidere. [D]
- La regola dei conflitti di Cotti ("vince il più recente, oppure si chiede, oppure si scrive la traiettoria") e la confidenza di Graphify sono le due idee più utili per non far "allucinare" il grafo.

---

## 9. Affermazioni da non prendere per buone

- Numeri di stelle citati nei video ("90.000" Graphify, "42.000" per le skill di Kepano, "800" per "Claude Code Memory Setup" di Lucas Rosati). Graphify e claude-obsidian sono stati verificati e hanno anche più stelle; gli altri no. [M]
- "71x meno token" (Graphify) e i benchmark LOCOMO. [M]
- "10 volte più veloce" (Cotti), "nessun altro metodo gestisce le contraddizioni" (falso: Karpathy e Ben AI lo prevedono).
- Consiglio di Ben AI di rinominare CLAUDE.md in agents.md: Claude Code legge CLAUDE.md, quindi rinominarlo può far perdere le istruzioni. Da verificare sulla documentazione; la soluzione tipica è un CLAUDE.md che importa `@AGENTS.md`.
- Demo "22.000 note" del corso da 2 ore: i numeri non sono coerenti nel video e la parte RAG non è mostrata.
- "Karpathy lavora ad Anthropic" (short): non verificato.
- HeyBrain e Myree: promesse non verificabili, servizi chiusi.

---

## 10. Domande aperte per decidere

1. Quali aree **dichiarate** vogliamo: un elenco di temi fisso, oppure tipo + fonte e basta?
2. L'agente deve interrogare il grafo da **CLI** (Claude Code) o anche da **MCP** (Claude Desktop)?
3. Il grafo deve coprire tutto (radar, newsletter, libri) o partire dai video scelti a mano?
4. Serve vedere il grafo in **Obsidian** (export di note) o basta una pagina nell'app?
5. Facciamo prima l'esperimento Graphify sugli 8 video per vedere il risultato e stimare il costo?
