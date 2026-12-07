---
slug: github-copilot-connettori-review
title: "GitHub Copilot: 17 connettori ospitati e code review multi-modello"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# GitHub Copilot: 17 connettori ospitati e code review multi-modello

> GitHub ha ricostruito la code review di Copilot usando più revisori AI indipendenti su modelli diversi, e ha esteso Copilot con 17 connettori ospitati verso oltre 30 strumenti esterni.

## Cos'è

Copilot code review è lo strumento di revisione automatica delle pull request di GitHub. Il nuovo approccio fa girare più revisori AI indipendenti, basati su modelli diversi, e ne unisce i risultati in un'unica review [1][3]. Separatamente, il catalogo di connettori di Copilot include ora Azure DevOps, Trello, Cypress e altri 14 servizi, che permettono agli agenti di leggere contesto in tempo reale da strumenti esterni durante una sessione [2].

## Cosa c'è di nuovo

Le novità riportate sono tre: i livelli Lite e Balanced ricostruiti con più revisori, un nuovo livello Max per le pull request più critiche [3], e l'aggregazione dei risultati tramite voto o agente [3]. Sul fronte connettori, i 17 ospitati coprono oltre 30 strumenti [2]. Le fonti non riportano i nomi completi di tutti i connettori.

## Come iniziare

- Le fonti non descrivono come attivare i livelli Lite, Balanced o Max, né come configurare i connettori.
- Per i dettagli operativi guarda la documentazione ufficiale di GitHub Copilot, linkata dal post del blog GitHub [3].
- Per il benchmark ReviewBench citato nel post, il link è indicato nel post stesso [3].
- Per l'elenco completo dei connettori, consulta l'annuncio originale citato in [2].

## Perché può interessarti

La tesi del post è che più revisori indipendenti, anche più piccoli, possono trovare più bug con meno rumore di un singolo revisore più potente, a parità di costo [3]. Per chi gestisce molte pull request o usa agenti che scrivono codice, questo riduce i bug sfuggiti senza sommergere di falsi allarmi [3]. I connettori permettono di collegare l'agente a Azure DevOps, Trello e Cypress durante il lavoro [2].

## Limiti e cose da verificare

I numeri del post sono dimostrativi e dipendono dal benchmark interno di GitHub: 61,3% contro 66,2% di bug critici a 3 dollari per PR su ReviewBench [3]. Non è verificato in modo indipendente. I modelli citati (GPT-6.1 Sol, Claude Opus 5.5) non sono verificabili dalle fonti fornite. Le fonti [1] e [2] sono riassunti giornalistici e newsletter; la [3] è il testo primario ma è stato troncato. Le fonti non dicono quanto costi il livello Max né come si configura.

## Fonti

- [1] Inside GitHub Copilot Code Review — TLDR AI, 01/12/2026 · [originale](https://github.blog/ai-and-ml/github-copilot/more-agents-fewer-blind-spots-inside-github-copilot-code-review/) · [testo](sources/01-inside-github-copilot-code-review.md)
- [2] GitHub Expands Copilot With 17 Hosted Connectors Across 30+ Tools — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/github-expands-copilot-with-17-hosted-connectors-across-30-tools) · [testo](sources/02-github-expands-copilot-with-17-hosted-co.md)
- [3] https://blog.github.com/ai-and-ml/github-copilot/more-agents-fewer-blind-spots-inside-github-copilot-code-review/ — Fonte primaria, data non nota · [originale](https://github.blog/ai-and-ml/github-copilot/more-agents-fewer-blind-spots-inside-github-copilot-code-review/) · [testo](sources/03-https-blog-github-com-ai-and-ml-github-c.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
