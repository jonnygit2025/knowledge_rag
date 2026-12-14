---
slug: muse-ember-1-1
title: "Meta rilascia Muse Ember 1.1"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Meta rilascia Muse Ember 1.1

> Meta ha rilasciato Muse Ember 1.1, il suo modello più piccolo per agenti, coding e multimodale, più efficiente e a costo ridotto rispetto alla versione precedente.

## Cos'è

Muse Ember 1.1 è un aggiornamento del modello più piccolo della famiglia Muse di Meta, pensato per lavori su agenti, coding e contenuti multimodali [6][7]. Secondo la fonte primaria, è uno dei modelli sulla frontiera di efficienza: nessun modello ottiene punteggi più alti spendendo meno per task [7].

## Cosa c'è di nuovo

Rispetto alla 1.0, il modello è più capace su agenti, coding e multimodale [7]. Il punteggio sull'Artificial Analysis Intelligence Index è 41, davanti a Claude Haiku 5.5 [6][3]. Il costo per task è circa la metà, con prezzi di input e output ridotti del 30% e un 50% di sconto sulle letture di input dalla cache; è stata inoltre rimossa la sovrattassa sui contesti lunghi, con finestra fino a 1M di token [7][5].

## Come iniziare

- Il modello è disponibile nella piattaforma OpenCode, con una finestra di prova gratuita fino al 15 dicembre [4].
- Per la documentazione tecnica e la metodologia di valutazione, consultare il post di Meta citato come fonte primaria [7]; le fonti fornite non riportano comandi di installazione, nomi di API o repository da usare.

## Perché può interessarti

Può interessare chi costruisce agenti che eseguono molte sottoattività, perché Meta lo propone come sub-agente a basso costo affiancato a modelli più grandi [7]. Su benchmark agentici e di coding riporta risultati migliori della 1.0 e di Claude Haiku 5.5 [7]. Il contesto da 1M di token senza sovrattassa è un vantaggio per chi lavora con documenti lunghi [5][4].

## Limiti e cose da verificare

I punteggi (Intelligence Index 41, costo per task circa 0,077 USD) sono dichiarati da Meta e riportati dai media, non verificati indipendentemente da questa fonte [7][6]. Le fonti non dicono come integrarlo via API né quali siano i prezzi assoluti per token. I titoli di AlphaSignal parlano di riduzioni di costo del 30% e del 99% («1% of the cost»), cifre non uniformi tra loro e da verificare sul listino ufficiale [1][5]. Le fonti sono state troncate, quindi alcuni dettagli della tabella di efficienza non sono consultabili integralmente [7].

## Fonti

- [1] Meta's Muse Ember 1.1 Cuts Agent Loop Costs 30% While Beating Claude Haiku — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/meta-s-muse-ember-1-1-cuts-agent-loop-costs-30-while-beating-claude-haiku) · [testo](sources/01-meta-s-muse-ember-1-1-cuts-agent-loop-co.md)
- [2] Meta's Ember 1.1 Tops 47 Models on Harvey's Legal Agent Benchmark — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/meta-s-ember-1-1-tops-47-models-on-harvey-s-legal-agent-benchmark) · [testo](sources/02-meta-s-ember-1-1-tops-47-models-on-harve.md)
- [3] Meta's Muse Ember 1.1 Beats Pricier Rivals at 30% Lower Cost — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/meta-s-muse-ember-1-1-beats-pricier-rivals-at-30-lower-cost) · [testo](sources/03-meta-s-muse-ember-1-1-beats-pricier-riva.md)
- [4] OpenCode Adds Meta's Muse Ember 1.1 Free Until December 15 — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/opencode-adds-meta-s-muse-ember-1-1-free-until-december-15) · [testo](sources/04-opencode-adds-meta-s-muse-ember-1-1-free.md)
- [5] Meta's Muse Ember 1.1 Beats Flagship Models at 1% of the Cost — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/meta-s-muse-ember-1-1-beats-flagship-models-at-1-of-the-cost) · [testo](sources/05-meta-s-muse-ember-1-1-beats-flagship-mod.md)
- [6] Muse Ember 1.1 — TLDR AI, 09/12/2026 · [originale](https://research.meta.ai/blog/muse-ember-1-1) · [testo](sources/06-muse-ember-1-1.md)
- [7] https://research.meta.ai/blog/muse-ember-1-1 — Fonte primaria, data non nota · [originale](https://research.meta.ai/blog/muse-ember-1-1) · [testo](sources/07-https-research-meta-ai-blog-muse-ember-1.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
