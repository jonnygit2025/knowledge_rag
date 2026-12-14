---
slug: amazon-ergo-open-weight
title: "Amazon rilascia Ergo, modello open-weight da 1,1T parametri per coding e agenti"
weeks: [2026-W49, 2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Amazon rilascia Ergo, modello open-weight da 1,1T parametri per coding e agenti

> Amazon ha rilasciato Ergo, un modello open-weight da 1,1 trilioni di parametri orientato a coding e agenti, con velocità di inferenza elevate su Trainium3SR.

## Cos'è

Ergo è un modello di ragionamento agentico open-weight di Amazon, progettato per coding e ingegneria del software [8]. Secondo una fonte video è un modello mixture-of-experts da 1,1T parametri con circa 55B attivi per inferenza, context window da 1 milione di token e output fino a 128.000 token [5]. Amazon lo presenta come proprio primo modello open-weight [5].

## Cosa c'è di nuovo

Amazon afferma che Ergo raggiunge fino a 2.200 token di output al secondo su Trainium3 con Trainium3SR, quasi 5 volte la velocità standard [8]. Su Trainium3 da solo supera i 400 token al secondo [8]. Su Arena.ai's Agent Arena Index risulta il miglior laboratorio statunitense open-weight, con costo mediano per task inferiore del 41% rispetto al leader [3]. Su Vals AI si colloca quinto tra i modelli open-weight nel benchmark finanza, a circa un terzo del costo di Kimi K3.1 Pro [2]. È disponibile su You.com [6].

## Come iniziare

- I pesi sono scaricabili, secondo una fonte, da Hugging Face [5]; non ho un link verificato alla repository, quindi verifica direttamente su Hugging Face.
- Su Amazon Bedrock la fonte indica circa 400 token/s e prezzi di 1 dollaro per milione di token di input e 3 dollari per milione di output [5]; la fonte non descrive i passaggi di configurazione.
- Trainium3SR è in preview limitata [8]; le fonti non spiegano come richiederne l'accesso.
- Le fonti non riportano comandi di installazione né istruzioni di avvio locale: consulta la documentazione Amazon indicata nell'annuncio ufficiale [8] e la scheda del modello su Hugging Face.

## Perché può interessarti

Per chi sviluppa agenti e task di coding, Ergo offre prestazioni dichiarate vicine a modelli di frontiera a costi molto inferiori. Un test riportato in un video ha mostrato un'attività amministrativa completata in 8 minuti a 0,57 dollari contro 2,83 dollari di un modello di frontiera [4]. Il modello è anche scaricabile, quindi può essere valutato in proprio.

## Limiti e cose da verificare

I benchmark sono riportati da Amazon e da terze parti senza verifica indipendente nelle fonti fornite. Un creator video nota che nel coding Ergo resta indietro rispetto a Opus, con risultati simili a Opus 4.8 [4]; un altro afferma che non supera i modelli closed americani [5]. Le fonti descrivono come 'sorprendenti' alcuni numeri e il modello pesa 1,1T parametri: eseguirlo in locale richiede infrastruttura server [5]. Le affermazioni sull'architettura ("da zero") e sul modello di business sono interpretazioni di un video, non dati ufficiali verificati [5]. Il costo di esecuzione reale è discusso in un articolo che non è stato riportato nel dettaglio [7].

## Fonti

- [1] Amazon Unveils Trainium3SR, a Faster AI Inference Chip — TLDR AI, 02/12/2026 · [originale](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip) · [testo](sources/01-amazon-unveils-trainium3sr-a-faster-ai-i.md)
- [2] Amazon's Ergo 1.0 Beats Rivals on Finance at One-Third the Cost — AlphaSignal, 02/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-1-0-beats-rivals-on-finance-at-one-third-the-cost) · [testo](sources/02-amazon-s-ergo-1-0-beats-rivals-on-financ.md)
- [3] Amazon's Ergo Tops US Open-Weight Labs With $0.28 Agent Tasks — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-tops-us-open-weight-labs-with-0-28-agent-tasks) · [testo](sources/03-amazon-s-ergo-tops-us-open-weight-labs-w.md)
- [4] Amazon Ergo: il modello open-weight di Amazon contro Opus — Dario Fontanel, 04/12/2026 · [originale](https://www.youtube.com/watch?v=2KJ9DX3BFEE) · [testo](sources/04-amazon-ergo-il-modello-open-weight-di-am.md)
- [5] Amazon Ergo é il nuovo modello AI open weight di Amazon che sorprende tutti! — Simone Rizzo, 07/12/2026 · [originale](https://www.youtube.com/watch?v=TcvVUBEAyc8) · [testo](sources/05-amazon-ergo-e-il-nuovo-modello-ai-open-w.md)
- [6] Amazon's Ergo 1.0 Hits You.com So Developers Can Skip Bedrock — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-1-0-hits-you-com-so-developers-can-skip-bedrock) · [testo](sources/06-amazon-s-ergo-1-0-hits-you-com-so-develo.md)
- [7] Amazon Ergo Is Free to Download. Running It Isn’t — Medium — Artificial Intelligence, 10/12/2026 · [originale](https://medium.com/@loengnavy/amazon-ergo-is-free-to-download-running-it-isnt-64cbadd10d99) · [testo](sources/07-amazon-ergo-is-free-to-download-running.md)
- [8] https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip — Fonte primaria, data non nota · [originale](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip) · [testo](sources/08-https-www-aboutamazon-com-news-aws-aws-t.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
