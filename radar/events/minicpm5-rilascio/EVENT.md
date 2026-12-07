---
slug: minicpm5-rilascio
title: "OpenBMB rilascia MiniCPM5, MoE da 15B che gira su iPhone"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# OpenBMB rilascia MiniCPM5, MoE da 15B che gira su iPhone

> OpenBMB ha rilasciato MiniCPM5, un modello MoE da 15B con licenza Apache 2.0 che, secondo le fonti, gira su iPhone.

## Cos'è

MiniCPM5 è un modello di ragionamento open-weight di tipo mixture-of-experts da 15B parametri, che attiva circa 2,8B parametri per token [1]. Secondo una fonte, il modello è dichiarato sotto licenza Apache 2.0 [1].

## Cosa c'è di nuovo

Secondo le fonti, MiniCPM5 si posiziona al primo posto nell'Intelligence Index tra i modelli open-weight con meno di 4B di parametri attivi [1]. Una fonte riporta che un modello da 15B sia eseguibile su iPhone a circa 52 token al secondo [2], mentre un'altra fonte, della stessa testata, indica 30 token al secondo, con un numero di parametri attivi diverso (2,5B) [2]. Le due fonti non sono coerenti tra loro su questi dati.

## Come iniziare

Le fonti fornite non indicano repository, istruzioni di installazione né comandi d'uso. Per iniziare, consultare la pagina ufficiale di OpenBMB o il repository del progetto MiniCPM, che non è citato nelle fonti disponibili [1][2].

## Perché può interessarti

Un modello di ragionamento competitivo con pochi parametri attivi e licenza permissiva può interessare chi vuole eseguire inferenza in locale o su dispositivi mobili [1][2].

## Limiti e cose da verificare

Le due fonti riportano numeri diversi per i parametri attivi (2,8B contro 2,5B) e per la velocità (52 contro 30 token al secondo) [1][2]. Le affermazioni sul punteggio in classifica e sul ragionamento di livello medaglia d'oro IMO provengono da descrizioni giornalistiche sintetiche, non da benchmark verificati. Le fonti non descrivono la configurazione hardware né il quantizzazione usata per l'esecuzione su iPhone. Da verificare sul repository ufficiale prima di riportare i numeri.

## Fonti

- [1] OpenBMB's MiniCPM5 Tops All Open Models Running Under 4B Active Parameters — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/openbmb-s-minicpm5-tops-all-open-models-running-under-4b-active-parameters) · [testo](sources/01-openbmb-s-minicpm5-tops-all-open-models.md)
- [2] OpenBMB's MiniCPM5 Runs a 15B Model at 52 Tokens per Second on iPhones — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/openbmb-s-minicpm5-runs-a-15b-model-at-52-tokens-per-second-on-iphones) · [testo](sources/02-openbmb-s-minicpm5-runs-a-15b-model-at-5.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
