---
slug: gpt-6-2-astra
title: "GPT-6.2 Astra: lancio, ottimizzazione matematica e critiche sui costi"
weeks: [2026-W48]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# GPT-6.2 Astra: lancio, ottimizzazione matematica e critiche sui costi

> Secondo un esperimento riportato da Dmitry Rybin, un singolo agente di GPT 6.2 Astra avrebbe trovato e dimostrato soluzioni migliori del software progettato da esseri umani su problemi di ottimizzazione aperti.

## Cos'è

È un test su problemi di ottimizzazione matematica (MILP, QP, MINLP, SDP) in cui il modello deve trovare e dimostrare limiti inferiori e superiori. I problemi provengono da librerie di benchmark come MIPLIB, QPLIB, MINLPLIB e SDPLIB [4]. Il modello poteva cercare su internet [1][4]. Il post riporta anche un test su una CNN per CIFAR-10 con 4,6M parametri, formulato come ottimizzazione di limiti [4].

## Cosa c'è di nuovo

Il dato dichiarato è che un agente singolo, con runtime medio di 30 minuti per problema, supera il software progettato da umani [4]. Il post cita un risultato precedente di Anthropic su MIPLIB, ottenuto con 300 agenti di 'Fable 5.2' [4]. Separatamente, Astra 6.2 e Sol 6.2 sono stati criticati per prestazioni ridotte, con meno token di ragionamento e di output, che un altro autore interpreta come ottimizzazione dei costi [3][5].

## Come iniziare

Le fonti non descrivono installazione, API, comandi o versioni accessibili, quindi non posso indicare come provarlo. Dove guardare:
- Il post di Rybin, che contiene il prompt usato: « [file allegato con obiettivo e vincoli] This is an MILP/QP/MINLP/SDP problem. Your task is to discover and prove best possible lower and upper bounds... » [4]
- Le librerie di benchmark citate (MIPLIB, QPLIB, MINLPLIB, SDPLIB), senza URL nelle fonti [4]
- Il repository github.com/bottomless/agent-duel, citato per la metodologia di confronto tra modelli [5]

## Perché può interessarti

Se lavori su scheduling, bin packing, TSP o progettazione di reti, sono esempi di problemi che rientrano nella categoria MILP secondo [4]. Il tema del consumo di token e dei costi è rilevante anche per chi sceglie modelli in produzione [3][5].

## Limiti e cose da verificare

- Le affermazioni sono dell'autore del post e non risultano verificate da fonti indipendenti [1][4].
- Il test ha usato 'Astra 6.2 Max' con un prompt specifico e problemi scelti come 'aperti'; in alcuni casi le soluzioni ottime erano già in letteratura fuori dai siti di benchmark [4].
- Il risultato non è uniforme: nel test CNN la generalizzazione resta scarsa (70% contro 85% della baseline) [4].
- Le tesi sul taglio dei costi si basano sui dati di un altro autore, con p-value ma senza commenti di OpenAI nelle fonti fornite [3][5].
- Il video [2] contiene solo titoli, timestamp e link, senza risultati tecnici verificabili; i confronti con Claude non sono supportati dalle fonti.

## Fonti

- [1] GPT 6.2 Astra is superhuman in mathematical optimization — TLDR AI, 26/11/2026 · [originale](https://rybindmitry.github.io/blogs/gpt-6-2-astra-is-superhuman-in-mathematical-optimization.html) · [testo](sources/01-gpt-6-2-astra-is-superhuman-in-mathemati.md)
- [2] OpenAI Ha Appena Lanciato GPT-6.2 Astra. Claude È Ancora il Migliore? — Michele Cotti, 26/11/2026 · [originale](https://www.youtube.com/watch?v=UMVjTVtkl9s) · [testo](sources/02-openai-ha-appena-lanciato-gpt-6-2-astra.md)
- [3] OpenAI may be in cost control mode — TLDR AI, 27/11/2026 · [originale](https://micjm.com/blog/openai-is-in-cost-control-mode/) · [testo](sources/03-openai-may-be-in-cost-control-mode.md)
- [4] https://rybindmitry.github.io/blogs/gpt-6-2-astra-is-superhuman-in-mathematical-optimization.html — Fonte primaria, data non nota · [originale](https://rybindmitry.github.io/blogs/gpt-6-2-astra-is-superhuman-in-mathematical-optimization.html) · [testo](sources/04-https-rybindmitry-github-io-blogs-gpt-6.md)
- [5] https://micjm.com/blog/openai-is-in-cost-control-mode/ — Fonte primaria, data non nota · [originale](https://micjm.com/blog/openai-is-in-cost-control-mode/) · [testo](sources/05-https-micjm-com-blog-openai-is-in-cost-c.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
