---
slug: muse-ember-1-1
title: "Meta rilascia Muse Ember 1.1"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Meta rilascia Muse Ember 1.1

> Meta ha rilasciato Muse Ember 1.1, il suo modello più piccolo per agenti, coding e multimodale, che secondo le fonti costa circa la metà per task e supera Claude Haiku 5.5 nei benchmark indicati.

## Cos'è

Muse Ember 1.1 è un aggiornamento del modello più piccolo di Meta per agenti, coding e lavoro multimodale [3]. Il modello è descritto come parte di una famiglia con Muse Wonder, più grande, che pianifica mentre Ember gestisce il volume [4].

## Cosa c'è di nuovo

Rispetto alla 1.0, le fonti riportano punteggi più alti su agenti, coding e multimodale, e un costo per task di circa la metà [4]. Sul Artificial Analysis Intelligence Index ottiene 41 contro 37 di Claude Haiku 5.5 [3][4]. È stata introdotta un'architettura più efficiente: i contesti lunghi incidono molto meno sul costo per nuovo token; il prezzo di input e output è sceso del 30%, il lettura dell'input in cache del 50%, ed è stato rimosso il sovrapprezzo per il contesto lungo [4]. Il modello è disponibile in OpenCode con una finestra di prova gratuita fino al 15 dicembre e contesto da 1M token [2].

## Come iniziare

- Le fonti indicano OpenCode come piattaforma che ha aggiunto il modello, con prova gratuita fino al 15 dicembre [2].
- Le fonti non descrivono comandi di installazione né nomi di identificativi del modello: per i dettagli consultare la documentazione di OpenCode e la pagina del blog Meta citata [4].
- Per la metodologia dei benchmark, il post Meta rimanda a un report di valutazione (link non riportato nelle fonti fornite) [4].

## Perché può interessarti

Il costo per task e la gestione di contesti lunghi con prezzi ridotti lo rendono interessante per sub-agenti ad alto volume e per riuso di contesto grazie allo sconto sulla cache di input [4]. Il contesto da 1M token disponibile su OpenCode è un ulteriore punto di interesse [2].

## Limiti e cose da verificare

Tutti i dati di benchmark e prezzo sono dichiarati dallo stesso Meta e da Artificial Analysis, non verificati indipendentemente da queste fonti [4]. La fonte [3] è un breve riassunto. La fonte [4] è stata troncata, quindi alcuni dettagli potrebbero mancare. I prezzi sono 'list pricing' e la promozione gratuita su OpenCode è limitata nel tempo [2][4]. Non sono riportati identificativi API né istruzioni di setup.

## Fonti

- [1] Meta's Muse Ember 1.1 Cuts Agent Loop Costs 30% While Beating Claude Haiku — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/meta-s-muse-ember-1-1-cuts-agent-loop-costs-30-while-beating-claude-haiku) · [testo](sources/01-meta-s-muse-ember-1-1-cuts-agent-loop-co.md)
- [2] OpenCode Adds Meta's Muse Ember 1.1 Free Until December 15 — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/opencode-adds-meta-s-muse-ember-1-1-free-until-december-15) · [testo](sources/02-opencode-adds-meta-s-muse-ember-1-1-free.md)
- [3] Muse Ember 1.1 — TLDR AI, 09/12/2026 · [originale](https://research.meta.ai/blog/muse-ember-1-1) · [testo](sources/03-muse-ember-1-1.md)
- [4] https://research.meta.ai/blog/muse-ember-1-1 — Fonte primaria, data non nota · [originale](https://research.meta.ai/blog/muse-ember-1-1) · [testo](sources/04-https-research-meta-ai-blog-muse-ember-1.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
