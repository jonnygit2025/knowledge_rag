---
slug: amazon-ergo-open-weight
title: "Amazon rilascia Ergo, modello open-weight da 1,1T parametri per coding e agenti"
weeks: [2026-W49, 2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Amazon rilascia Ergo, modello open-weight da 1,1T parametri per coding e agenti

> Amazon ha rilasciato Ergo 1.0, un modello open-weight da 1,1T parametri per coding e agenti: vale la pena valutarlo, con cautela sulle prestazioni di coding rispetto ai modelli di frontiera.

## Cos'è

Ergo è un modello open-weight di Amazon, descritto come un modello di ragionamento agentico per coding e ingegneria del software [8]. È un mixture-of-experts da 1,1 trilioni di parametri con 55 miliardi attivi per inferenza, finestra di contesto di 1 milione di token e fino a 128.000 token in output [5].

## Cosa c'è di nuovo

Amazon indica che Ergo genera fino a 2.200 token/s su Trainium3 con Trainium3SR, quasi 5x la velocità standard; Trainium3SR è in limited preview [1][8]. Secondo Vals AI si colloca 5° tra i modelli open-weight nel benchmark finanza a circa un terzo del costo di Kimi K3.1 Pro [2]; secondo Arena.ai è il miglior lab open-weight USA nell'Agent Arena Index, con costo mediano per task inferiore del 41% rispetto al leader [3]. È ora instradabile tramite You.com [6], e NVIDIA ha pubblicato ricette di inferenza ottimizzate con benchmark su Vera Rubin NVL72 fino a 10x di throughput per GPU rispetto a GB300 [7].

## Come iniziare

- Le fonti indicano che il modello è scaricabile da Hugging Face e utilizzabile su Amazon Bedrock [5], e disponibile tramite You.com [6].
- Le fonti fornite non riportano comandi di installazione, nomi esatti dei repository o procedure di avvio: consulta la pagina Amazon Ergo (aboutamazon.com/amazon-ergo) citata in [8] e le ricette NVIDIA [7].
- Per i dettagli sulle versioni hardware richieste per eseguirlo in locale non ci sono informazioni nelle fonti: verifica nella model card su Hugging Face.

## Perché può interessarti

Il modello è segnalato come il migliore open-weight per coding secondo [5] e molto competitivo nei benchmark di lavoro professionale e agentico [4][3]; il costo per task riportato in [4] (57 centesimi contro circa 2,83 dollari di Opus in un test amministrativo) lo rende interessante per automazione ripetitiva.

## Limiti e cose da verificare

I dati di costo e tempo arrivano da un singolo test non replicato [4] e le affermazioni sul coding sono riportate come inferiori ai modelli di frontiera [4][5], quindi non verificate indipendentemente. Le cifre di velocità (2.200 token/s) si riferiscono alla configurazione Trainium3SR ancora in limited preview [1][8]. Il prezzo di 1 dollaro per milione di input e 3 per milione di output [5] va verificato sulla documentazione ufficiale. Le fonti non chiariscono l'architettura nel dettaglio: l'affermazione che sia stato addestrato da zero [5] è riportata da un canale divulgativo.

## Fonti

- [1] Amazon Unveils Trainium3SR, a Faster AI Inference Chip — TLDR AI, 02/12/2026 · [originale](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip) · [testo](sources/01-amazon-unveils-trainium3sr-a-faster-ai-i.md)
- [2] Amazon's Ergo 1.0 Beats Rivals on Finance at One-Third the Cost — AlphaSignal, 02/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-1-0-beats-rivals-on-finance-at-one-third-the-cost) · [testo](sources/02-amazon-s-ergo-1-0-beats-rivals-on-financ.md)
- [3] Amazon's Ergo Tops US Open-Weight Labs With $0.28 Agent Tasks — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-tops-us-open-weight-labs-with-0-28-agent-tasks) · [testo](sources/03-amazon-s-ergo-tops-us-open-weight-labs-w.md)
- [4] Amazon Ergo: il modello open-weight di Amazon contro Opus — Dario Fontanel, 04/12/2026 · [originale](https://www.youtube.com/watch?v=2KJ9DX3BFEE) · [testo](sources/04-amazon-ergo-il-modello-open-weight-di-am.md)
- [5] Amazon Ergo é il nuovo modello AI open weight di Amazon che sorprende tutti! — Simone Rizzo, 07/12/2026 · [originale](https://www.youtube.com/watch?v=TcvVUBEAyc8) · [testo](sources/05-amazon-ergo-e-il-nuovo-modello-ai-open-w.md)
- [6] Amazon's Ergo 1.0 Hits You.com So Developers Can Skip Bedrock — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-1-0-hits-you-com-so-developers-can-skip-bedrock) · [testo](sources/06-amazon-s-ergo-1-0-hits-you-com-so-develo.md)
- [7] NVIDIA Tunes Amazon Ergo to Hit 10x More Throughput for Coding Agents — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/nvidia-tunes-amazon-ergo-to-hit-10x-more-throughput-for-coding-agents) · [testo](sources/07-nvidia-tunes-amazon-ergo-to-hit-10x-more.md)
- [8] https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip — Fonte primaria, data non nota · [originale](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip) · [testo](sources/08-https-www-aboutamazon-com-news-aws-aws-t.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
