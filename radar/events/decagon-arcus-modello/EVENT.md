---
slug: decagon-arcus-modello
title: "Decagon presenta Arcus, modello di frontiera per le conversazioni con i clienti"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Decagon presenta Arcus, modello di frontiera per le conversazioni con i clienti

> Decagon ha presentato Arcus, un modello orchestratore per conversazioni con i clienti che segue le procedure aziendali con affidabilità comparabile ai modelli di frontiera citati, rispondendo 2-3 volte più velocemente.

## Cos'è

Arcus è un nuovo modello di orchestrazione di Decagon Labs che esegue le procedure aziendali (Agent Operating Procedures) dei propri agenti su chat, email, voce e altri canali [2]. Legge le istruzioni in linguaggio naturale scritte dai team e decide cosa l'agente fa dopo [2].

## Cosa c'è di nuovo

Decagon rilascia anche adherence-bench, un benchmark aperto con 100 task su cinque aziende simulate che valuta ogni passo rispetto alle procedure, non solo l'esito finale [2]. Secondo l'articolo, Arcus passa il 76% dei task contro il 74% di GPT-6.2 Sol e il 69% di Claude Opus 5.5, con mediana di risposta di 1,5 secondi [2]. Il modello è stato addestrato con reinforcement learning in aziende simulate, e adherence-bench non è stato usato in training [2].

## Come iniziare

- Benchmark e codice di valutazione: repository GitHub https://github.com/decagon-labs/adherence-bench [2].
- Classifica e risultati: adherencebench.com [2].
- Invio dei propri risultati: research@decagon.ai, per l'inserimento in classifica [2].
- Le fonti non descrivono come accedere ad Arcus come modello per uso esterno né come installarlo: va verificato nella documentazione Decagon o nel post tecnico citato nell'articolo [2].

## Perché può interessarti

Il benchmark misura separatamente aderenza alle procedure, tempi di risposta e costi, aspetti rilevanti per chi costruisce agenti in servizi finanziari o sanitari [2]. Il codice è aperto, quindi è possibile riprodurre i risultati o confrontare altri modelli [2].

## Limiti e cose da verificare

I risultati sono dichiarati dall'azienda stessa, che è anche autrice del benchmark e del modello; non sono verificati indipendentemente dalle fonti fornite [2]. Il tempo di risposta mediano di 1,5 secondi è una stima calcolata con i dati di latenza di OpenRouter, non una misura diretta [2]. Le fonti non indicano disponibilità pubblica di Arcus né prezzi [2]. Anche il confronto con GPT-6.2 Sol e Claude Opus 5.5 è riportato solo nei termini di Decagon [1][2].

## Fonti

- [1] Introducing Arcus, a new frontier model for customer conversations, and adherence-bench — TLDR AI, 04/12/2026 · [originale](https://decagon.ai/blog/arcus-and-adherence-bench) · [testo](sources/01-introducing-arcus-a-new-frontier-model-f.md)
- [2] https://decagon.ai/blog/arcus-and-adherence-bench — Fonte primaria, data non nota · [originale](https://decagon.ai/blog/arcus-and-adherence-bench) · [testo](sources/02-https-decagon-ai-blog-arcus-and-adherenc.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
