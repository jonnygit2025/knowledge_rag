---
slug: minimax-m4-rilascio
title: "MiniMax rilascia M4, modello MoE da 2,74T parametri con contesto da 1M"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# MiniMax rilascia M4, modello MoE da 2,74T parametri con contesto da 1M

> MiniMax ha rilasciato M4, un modello multimodale MoE da 2,74T parametri totali (66B attivi per token) con finestra di contesto da 1M token, ora disponibile via API e MiniMax Code.

## Cos'è

M4 è un modello multimodale con 2,74 trilioni di parametri totali e 1 milione di token di contesto [2][4]. Secondo la fonte primaria, usa un'architettura Mixture of Experts con 66 miliardi di parametri attivi per token [4]. Il prezzo indicato è di 0,80 dollari per milione di token di input [2].

## Cosa c'è di nuovo

Il meccanismo di attenzione MSA2 (sparse attention su tutti i 68 layer) riduce del 4x la cache KV per token rispetto alla versione precedente, con throughput di prefilling e decoding aumentati rispettivamente di 4,48x e 8x [4][3]. Il sistema MFlashKV scarica la maggior parte della cache KV su SSD, tenendo in HBM solo i blocchi caldi [4]. La fonte dichiara inoltre un addestramento RL con l'equivalente del 20% del compute di pre-training, condotto su 28 domini specialistici poi uniti in un unico modello [4].

## Come iniziare

- Il modello è dichiarato disponibile nell'API di MiniMax e in MiniMax Code [2].
- Le fonti non indicano comandi di installazione, nomi di endpoint o SDK: per i primi passi consulta la documentazione ufficiale sul sito MiniMax (https://minimax.io/blog/m4 come punto di partenza) [4].
- Per l'uso con agenti da terminale, [1] riferisce che OpenCode Go ha aggiunto M4 con prezzo a tariffa fissa, ma non descrive la procedura di configurazione [1].

## Perché può interessarti

Secondo le fonti, M4 si posiziona come opzione open-weight di frontiera per agenti di coding da terminale a tariffa fissa [1]. MiniMax dichiara prestazioni allo stesso livello di Kimi K3.1 Pro con costo inferiore alla metà [3]. Il throughput a 100 TPS su hardware Huawei 950DT è indicato come 3x quello di Kimi K3.1 su NVIDIA GB300 [4]: per chi ottimizza l'inferenza, l'approccio MSA2/MFlashKV merita attenzione.

## Limiti e cose da verificare

Tutti i benchmark e i confronti (superiorità su GPT-6.2 Sol, pareggio con Kimi K3.1 Pro, throughput rispetto a GB300) sono affermazioni del fornitore o di newsletter e non sono verificate indipendentemente dalle fonti fornite [1][3][4]. La fonte primaria è troncata, quindi non ho dettagli su licenza, pesi scaricabili o condizioni d'uso. Non è chiaro se i pesi siano effettivamente open-weight, come suggerisce [1], né quale sia la disponibilità reale in Europa.

## Fonti

- [1] OpenCode Adds MiniMax M4, a 2.74T Model Beating GPT-6.2 Sol — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/opencode-adds-minimax-m4-a-2-74t-model-beating-gpt-6-2-sol) · [testo](sources/01-opencode-adds-minimax-m4-a-2-74t-model-b.md)
- [2] MiniMax M4 — TLDR AI, 04/12/2026 · [originale](https://minimax.io/blog/m4) · [testo](sources/02-minimax-m4.md)
- [3] MiniMax M4 Matches Kimi's Score at Half the Cost — AlphaSignal, 04/12/2026 · [originale](https://alphasignal.ai/news/minimax-m4-matches-kimi-s-score-at-half-the-cost) · [testo](sources/03-minimax-m4-matches-kimi-s-score-at-half.md)
- [4] https://www.minimax.io/blog/m4 — Fonte primaria, data non nota · [originale](https://minimax.io/blog/m4) · [testo](sources/04-https-www-minimax-io-blog-m4.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
