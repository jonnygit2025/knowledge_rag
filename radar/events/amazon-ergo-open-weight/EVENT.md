---
slug: amazon-ergo-open-weight
title: "Amazon rilascia Ergo, modello open-weight da 1,1T parametri per coding e agenti"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Amazon rilascia Ergo, modello open-weight da 1,1T parametri per coding e agenti

> Amazon ha rilasciato Ergo, un modello open-weight da 1,1T parametri pensato per coding e agenti, e ha annunciato Trainium3SR per accelerarne l'inferenza.

## Cos'è

Ergo è un modello di ragionamento agentico open-weight, costruito per coding e ingegneria del software [5]. Secondo le fonti è un modello da 1,1T parametri [3] e risulta primo tra i modelli open-weight statunitensi nel Agent Arena Index di Arena.ai [3]. Trainium3SR è un sistema che abbina Trainium3 a un chip SRAM dedicato alla fase di decode dell'inferenza [5].

## Cosa c'è di nuovo

Trainium3SR affianca Trainium3 (che gestisce il prefill) a un chip SRAM che genera i token, portando Ergo fino a 2.200 token di output al secondo, circa 5 volte la velocità standard [1][5]. Su Trainium3 da solo Ergo supera i 400 token al secondo [5]. Secondo Vals AI, Ergo si colloca 5° tra i modelli open-weight a circa un terzo del costo di Kimi K3.1 Pro su benchmark finanziari [2].

## Come iniziare

Le fonti non indicano repository, comandi di installazione o pesi scaricabili. Trainium3SR è disponibile in limited preview e Ergo è accessibile tramite Amazon Bedrock [5]. Per dettagli operativi consulta la pagina di Amazon dedicata a Ergo citata in [5] (https://www.aboutamazon.com/amazon-ergo) e la documentazione di Bedrock; le fonti non forniscono altri passaggi.

## Perché può interessarti

Un confronto riportato da un creator italiano mostra che Ergo ha completato un lavoro amministrativo ripetitivo in circa 8 minuti a 0,57 dollari, contro circa 10 minuti e 2,83 dollari di Opus [4]. Nel web design i risultati sono più deboli rispetto a Opus, coerentemente con i benchmark di coding [4].

## Limiti e cose da verificare

I benchmark di coding sarebbero inferiori a Opus 4.8/5.5, mentre quelli di Professional Work sarebbero paragonabili [4]: sono affermazioni di un singolo creator, non verificate da me. Le cifre di costo e tempo derivano da un solo esperimento [4]. La velocità di 2.200 token/s è dichiarata da Amazon su hardware in limited preview [5]. Le fonti [1][2][3] sono aggregatori con testo parziale.

## Fonti

- [1] Amazon Unveils Trainium3SR, a Faster AI Inference Chip — TLDR AI, 02/12/2026 · [originale](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip) · [testo](sources/01-amazon-unveils-trainium3sr-a-faster-ai-i.md)
- [2] Amazon's Ergo 1.0 Beats Rivals on Finance at One-Third the Cost — AlphaSignal, 02/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-1-0-beats-rivals-on-finance-at-one-third-the-cost) · [testo](sources/02-amazon-s-ergo-1-0-beats-rivals-on-financ.md)
- [3] Amazon's Ergo Tops US Open-Weight Labs With $0.28 Agent Tasks — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/amazon-s-ergo-tops-us-open-weight-labs-with-0-28-agent-tasks) · [testo](sources/03-amazon-s-ergo-tops-us-open-weight-labs-w.md)
- [4] Amazon Ergo: il modello open-weight di Amazon contro Opus — Dario Fontanel, 04/12/2026 · [originale](https://www.youtube.com/watch?v=2KJ9DX3BFEE) · [testo](sources/04-amazon-ergo-il-modello-open-weight-di-am.md)
- [5] https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip — Fonte primaria, data non nota · [originale](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip) · [testo](sources/05-https-www-aboutamazon-com-news-aws-aws-t.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
