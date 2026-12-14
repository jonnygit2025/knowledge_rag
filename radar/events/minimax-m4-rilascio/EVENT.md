---
slug: minimax-m4-rilascio
title: "MiniMax rilascia M4, modello MoE da 2,74T parametri con contesto da 1M"
weeks: [2026-W49, 2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# MiniMax rilascia M4, modello MoE da 2,74T parametri con contesto da 1M

> MiniMax ha rilasciato M4, un modello multimodale MoE da 2,74 trilioni di parametri con contesto da 1 milione di token, già disponibile via API e in MiniMax Code.

## Cos'è

M4 è un modello multimodale con 2,74 trilioni di parametri totali e 66 miliardi attivi per token, con finestra di contesto da 1 milione di token [5]. È disponibile nell'API di MiniMax e in MiniMax Code a 0,80 dollari per milione di token in input [2]. OpenCode Go lo ha aggiunto come opzione open-weight a tariffa fissa per agenti di coding da terminale [1].

## Cosa c'è di nuovo

Il punto tecnico nuovo è l'attenzione sparsa MSA2, che applica KV-sharing Multi-Query Attention, block-sparse attention e predizione lookahead dell'indice su tutti i 68 layer, riducendo la cache KV per token di 4× rispetto alla versione precedente [5]. Il sistema companion MFlashKV scarica la maggior parte della cache KV su SSD, tenendo in HBM solo i blocchi caldi [5]. MiniMax open-sourcea il motore I/O NVMe dietro M4 [4], ma le fonti non indicano dove trovarlo né come usarlo.

## Come iniziare

- Accesso via API o MiniMax Code, a 0,80 $ per milione di token in input [2].
- Per usarlo in OpenCode, le fonti indicano solo l'integrazione in OpenCode Go [1]; i passaggi di configurazione non sono riportati.
- Per MFlashKV, le fonti indicano solo che è open source [4]: il repository non è citato, quindi va cercato sul sito o sulla documentazione di MiniMax.
- Non ho trovato comandi di installazione né esempi di codice nelle fonti fornite.

## Perché può interessarti

Il prezzo dichiarato e l'approccio alla memoria possono interessare chi lavora su agenti di coding e inferenza con contesti lunghi. MiniMax dichiara prestazioni vicine al frontier open-source e cita un throughput superiore a Kimi K3.1 su GB300 con hardware cinese [5][3].

## Limiti e cose da verificare

Le prestazioni e i confronti (GPT-6.2 Sol, Kimi K3.1 Pro) provengono da sintesi giornalistiche o dal blog del produttore e non sono verificati indipendentemente [1][3][5]. Il dato di throughput dipende da benchmark di SemiAnalysis citati da MiniMax [5]. Le fonti non dicono se i pesi siano scaricabili, né le licenze d'uso. Il testo della fonte primaria è troncato, quindi alcuni dettagli potrebbero mancare.

## Fonti

- [1] OpenCode Adds MiniMax M4, a 2.74T Model Beating GPT-6.2 Sol — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/opencode-adds-minimax-m4-a-2-74t-model-beating-gpt-6-2-sol) · [testo](sources/01-opencode-adds-minimax-m4-a-2-74t-model-b.md)
- [2] MiniMax M4 — TLDR AI, 04/12/2026 · [originale](https://minimax.io/blog/m4) · [testo](sources/02-minimax-m4.md)
- [3] MiniMax M4 Matches Kimi's Score at Half the Cost — AlphaSignal, 04/12/2026 · [originale](https://alphasignal.ai/news/minimax-m4-matches-kimi-s-score-at-half-the-cost) · [testo](sources/03-minimax-m4-matches-kimi-s-score-at-half.md)
- [4] MiniMax Opens MFlashKV to Cut LLM Memory Costs by 99.4% — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/repo/minimax-opens-mflashkv-to-cut-llm-memory-costs-by-99-4) · [testo](sources/04-minimax-opens-mflashkv-to-cut-llm-memory.md)
- [5] https://www.minimax.io/blog/m4 — Fonte primaria, data non nota · [originale](https://minimax.io/blog/m4) · [testo](sources/05-https-www-minimax-io-blog-m4.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
