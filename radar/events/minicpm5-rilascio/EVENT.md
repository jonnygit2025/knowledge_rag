---
slug: minicpm5-rilascio
title: "OpenBMB rilascia MiniCPM5, MoE da 15B che gira su iPhone"
weeks: [2026-W49, 2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# OpenBMB rilascia MiniCPM5, MoE da 15B che gira su iPhone

> OpenBMB ha rilasciato MiniCPM5, un modello MoE da 15B che attiva solo circa 2,5-2,8B parametri per token e, secondo le fonti, gira su iPhone e laptop da 16GB.

## Cos'è

MiniCPM5 è un modello di ragionamento Mixture-of-Experts da 15B parametri che attiva solo 2,8B parametri per token [1]. Le fonti lo descrivono come modello open weights con licenza Apache 2.0 [1]. Un'altra fonte indica la variante MiniCPM5-15B-A2.5B, con 2,5B parametri attivi [2][3].

## Cosa c'è di nuovo

Secondo le fonti, il modello raggiunge il livello di ragionamento oro dell'IMO e supera gli altri modelli open sotto i 4B di parametri attivi nell'Intelligence Index [1][3]. Sarebbe eseguibile su iPhone a circa 30 token al secondo [2]; un titolo parla anche di 52 token al secondo, dato non confermato dal testo [2]. Viene inoltre indicato come capace di far girare agenti di coding completi su un laptop da 16GB [3].

## Come iniziare

Le fonti non indicano repository, comandi di installazione o procedure d'uso. Per iniziare, cerca il repository ufficiale di OpenBMB sul loro profilo GitHub o Hugging Face e consulta la model card, che dovrebbe riportare pesi, requisiti e istruzioni di esecuzione.

## Perché può interessarti

Un modello di ragionamento competitivo che gira localmente su hardware consumer, con licenza permissiva, può interessare chi vuole eseguire agenti di coding o inferenza offline senza dipendere da API cloud [1][3].

## Limiti e cose da verificare

Le informazioni provengono da sintesi di AlphaSignal e non da documentazione tecnica primaria: i benchmark (Intelligence Index, IMO) e le velocità (30 o 52 token/s) non sono verificati e le fonti si contraddicono sul numero di parametri attivi (2,5B o 2,8B) [1][2]. Non è chiaro quale configurazione hardware o quantizzazione sia usata per i dati su iPhone e laptop.

## Fonti

- [1] OpenBMB's MiniCPM5 Tops All Open Models Running Under 4B Active Parameters — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/openbmb-s-minicpm5-tops-all-open-models-running-under-4b-active-parameters) · [testo](sources/01-openbmb-s-minicpm5-tops-all-open-models.md)
- [2] OpenBMB's MiniCPM5 Runs a 15B Model at 52 Tokens per Second on iPhones — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/openbmb-s-minicpm5-runs-a-15b-model-at-52-tokens-per-second-on-iphones) · [testo](sources/02-openbmb-s-minicpm5-runs-a-15b-model-at-5.md)
- [3] OpenBMB's MiniCPM5 Runs Full Coding Agents on a 16GB Laptop — AlphaSignal, 11/12/2026 · [originale](https://alphasignal.ai/model/openbmb-s-minicpm5-runs-full-coding-agents-on-a-16gb-laptop) · [testo](sources/03-openbmb-s-minicpm5-runs-full-coding-agen.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
