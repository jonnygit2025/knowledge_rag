---
slug: nemotron-labs-sigma
title: "NVIDIA rilascia Nemotron-Labs-Sigma, modelli linguistici a diffusione continua"
weeks: [2026-W48]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# NVIDIA rilascia Nemotron-Labs-Sigma, modelli linguistici a diffusione continua

> NVIDIA ha rilasciato Nemotron-Labs-Sigma, modelli linguistici a diffusione continua da 3B e 8B che generano testo a blocchi denoisando embedding di token compatti.

## Cos'è

Sigma genera testo un blocco alla volta: denoisa una rappresentazione continua compatta, condizionata dal contesto precedente, e poi legge i token [2]. Il modello è inizializzato da un backbone autoregressivo pre-addestrato e impara insieme la geometria degli embedding e il denoiser [2]. La famiglia è destinata a ragionamento e coding [2].

## Cosa c'è di nuovo

La versione 8B supporta la generazione in pochi passi e il self-speculative decoding [1][2]. Il modello distillato genera 8 token per forward pass in matematica e 4 in coding, con perdita di accuratezza trascurabile [2]. Il modello diffusivo può proporre blocchi che lo stream autoregressivo verifica, riproducendo l'output greedy autoregressivo [2]. Lo steering nello spazio degli embedding permette di regolare il compromesso qualità-diversità [2].

## Come iniziare

Le fonti non indicano comandi di installazione, nomi dei checkpoint né URL dei pesi.
- Pagina del progetto citata nelle fonti: https://research.nvidia.com/labs/genair/sigma/ [2]
- Paper citato come arXiv:2610.02665 [2]
- Il repository linkato nella pagina (https://github.com/NVlabs/Nemotron-Labs-Diffusion) appartiene al modello Nemotron-Labs-Diffusion, citato come riferimento di confronto, non come repo di Sigma [2]

## Perché può interessarti

Per chi lavora sull'inferenza, l'interesse sta nell'accelerazione rispetto al decoding autoregressivo con un unico modello che funge anche da drafter [1][2]. Per il coding, la pagina riporta guadagni particolarmente consistenti [2]. Anche il pass@k migliora con l'aumentare del budget di campioni, grazie alla diversità [2].

## Limiti e cose da verificare

Il conteggio di 14 checkpoint compare solo in [1], non nella pagina primaria [2]. Lo speedup medio di 3.46x vale per l'8B su GB200 ed è riportato dal progetto stesso [1][2]; non ho dati su altri hardware. La pagina dice che Sigma è competitivo con i baseline, e superiore solo nel code completion [2]. Le affermazioni su output identico al greedy e sulla perdita trascurabile di accuratezza sono dichiarazioni degli autori, non verificate indipendentemente [2]. [1] è un aggregatore di notizie, quindi la fonte primaria resta [2].

## Fonti

- [1] NVIDIA Releases Nemotron-Labs-Sigma Continuous Diffusion Language Models — TLDR AI, 23/11/2026 · [originale](https://research.nvidia.com/labs/genair/sigma/) · [testo](sources/01-nvidia-releases-nemotron-labs-sigma-cont.md)
- [2] https://research.nvidia.com/labs/genair/sigma/ — Fonte primaria, data non nota · [originale](https://research.nvidia.com/labs/genair/sigma/) · [testo](sources/02-https-research-nvidia-com-labs-genair-si.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
