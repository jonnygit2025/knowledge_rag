---
slug: nvidia-nemotron-3-5-varianti
title: "Varianti e strumenti Nemotron 3.5: quant TurinTech e Decision per il routing"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Varianti e strumenti Nemotron 3.5: quant TurinTech e Decision per il routing

> Due novità su Nemotron 3.5: un modello da 8B che sceglie il routing degli agenti con un solo forward pass, e quant GGUF di TurinTech più accurati di Unsloth a parità di dimensione.

## Cos'è

Nemotron 3.5 Decision è un modello open da 8B annunciato da NVIDIA, che non genera testo ma valuta tutte le opzioni in un unico forward pass, pensato per instradare il traffico degli agenti a basso costo [1]. TurinTech ha prodotto quantizzazioni GGUF di Nemotron 3.5 Bolt E4B, costruite con Artemis [2].

## Cosa c'è di nuovo

Per il routing, il punto nuovo è l'assenza di generazione di testo: la decisione avviene in una sola passata [1]. Per le quant, TurinTech dichiara file di dimensione pari a quelle di Unsloth ma con una divergenza KL rispetto all'originale BF16 ridotta del 24-33% [2].

## Come iniziare

- Le fonti non indicano repository, comandi di installazione o procedure d'uso per nessuno dei due strumenti.
- Per Decision: verificare quando e dove sarà rilasciato il modello, cercando la documentazione ufficiale NVIDIA (non citata nelle fonti).
- Per le quant: cercare i file GGUF di TurinTech e la descrizione di Artemis nei canali dell'azienda (non forniti nelle fonti).

## Perché può interessarti

Il routing a costo ridotto per agenti può abbattere i costi di orchestrazione, e quant più fedeli all'originale permettono di far girare il modello in locale con meno perdita di qualità [1][2].

## Limiti e cose da verificare

Decision è descritto come 'upcoming', quindi non è chiaro se sia già disponibile [1]. I dati sulla KL divergence sono una dichiarazione di TurinTech riportata da AlphaSignal, non verificata; le fonti non forniscono benchmark né dettagli sulla metodologia [2]. Le fonti sono sintesi di newsletter, non documentazione tecnica.

## Fonti

- [1] NVIDIA's Nemotron 3.5 Decision Cuts Agent Routing Costs With One Forward Pass — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/news/nvidia-s-nemotron-3-5-decision-cuts-agent-routing-costs-with-one-forward-pass) · [testo](sources/01-nvidia-s-nemotron-3-5-decision-cuts-agen.md)
- [2] TurinTech's Nemotron 3.5 Quants Beat Unsloth's Accuracy at Identical File Sizes — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/turintech-s-nemotron-3-5-quants-beat-unsloth-s-accuracy-at-identical-file-sizes) · [testo](sources/02-turintech-s-nemotron-3-5-quants-beat-uns.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
