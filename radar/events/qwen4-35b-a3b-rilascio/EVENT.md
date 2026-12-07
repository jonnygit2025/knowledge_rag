---
slug: qwen4-35b-a3b-rilascio
title: "Alibaba rilascia Qwen4-35B-A3B open-weight con contesto da 1M di token"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Alibaba rilascia Qwen4-35B-A3B open-weight con contesto da 1M di token

> Alibaba ha rilasciato Qwen4-35B-A3B, un modello open-weight multimodale (testo, immagini, video) con finestra di contesto da 1 milione di token, licenza Apache-2.0.

## Cos'è

Qwen4-35B-A3B è un modello mixture-of-experts con circa 35B parametri totali e circa 3,8B attivi per token, con 256 expert instradati [3][10]. Accetta input testuali, immagini e video e produce testo [3][10]. I checkpoint disponibili includono BF16, FP8, OMLX e GGUF quantizzati [10]. Secondo [5] è il primo modello open-weight della serie Qwen4 di Alibaba.

## Cosa c'è di nuovo

Rispetto alla versione Flash Next, il modello usa un'architettura ibrida: tre layer Gated DeltaNet e un layer Qwen Sparse Attention per blocco, ripetuti dieci volte [3]. Include una tabella di embedding per layer da 20,5B parametri nel secondo layer [3][10], e un drafter Multi-Token Prediction per GGUF e OMLX [10]. Il livello di ragionamento è regolabile (xhigh, high, low, off) [3][10]. Secondo [8] gli N-gram e il multi-token prediction contribuiscono a generare token più velocemente.

## Come iniziare

- Pesi e documentazione: repository su Hugging Face citato nel post del blog [10] (Qwen/Qwen4-35B-A3B).
- Con transformers: la fonte mostra una pipeline `image-text-to-text` e il caricamento con AutoModelForMultimodalLM e AutoProcessor [3]. Il processor è indicato come huggingface/Qwen4-35B-A3B-processor [3].
- Supporto day-0 dichiarato: transformers, llama.cpp, vLLM, SGLang, MLX e altri [10].
- Esecuzione su hardware limitato: [7] riporta build che girano su GPU da 6 GB o Mac da 16 GB tramite streaming dei pesi; i dettagli di installazione non sono nelle fonti, guarda la documentazione di Strata citata in [8].
- Installazione dei pacchetti e comandi esatti: non indicati nelle fonti; consulta la model card e il post completo su Hugging Face [10].

## Perché può interessarti

Il modello dichiara prestazioni elevate su coding e agenti, con punteggi che secondo [6] superano modelli molto più grandi; [8] lo descrive come il miglior modello consumer eseguibile in locale. Il contesto da 1M token e la licenza Apache-2.0 lo rendono interessante per uso locale e fine-tuning [3][10].

## Limiti e cose da verificare

I benchmark riportati (es. [6], [8]) sono dichiarazioni di terze parti o divulgative, non verificate dalle fonti primarie; il post [3] rimanda alla model card per i numeri ufficiali, non riportati nel testo troncato. Le versioni 'uncensored' e 'heretic' citate in [4][8][9] sono rimozioni di rifiuti di build della community: il loro comportamento e la sicurezza non sono verificati. Le affermazioni su 'looped transformer' in [8] sono speculative. Il testo di [10] è troncato, quindi comandi completi e requisiti di memoria precisi non sono confermati.

## Fonti

- [1] Amazon Ergo — TLDR AI, 02/12/2026 · [originale](https://www.aboutamazon.com/amazon-ergo) · [testo](sources/01-amazon-ergo.md)
- [2] Sushi Brings 1M-Token Qwen3.8 Inference to Apple Silicon Offline — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/repo/sushi-brings-1m-token-qwen3-8-inference-to-apple-silicon-offline) · [testo](sources/02-sushi-brings-1m-token-qwen3-8-inference.md)
- [3] Welcome Qwen 4: Cutting-edge intelligence on-device — TLDR AI, 04/12/2026 · [originale](https://huggingface.co/blog/qwen4) · [testo](sources/03-welcome-qwen-4-cutting-edge-intelligence.md)
- [4] AtomicChat Is Building an Uncensored Qwen4-35B-A3B for Local AI Runners — AlphaSignal, 05/12/2026 · [originale](https://alphasignal.ai/model/atomicchat-is-building-an-uncensored-qwen4-35b-a3b-for-local-ai-runners) · [testo](sources/04-atomicchat-is-building-an-uncensored-qwe.md)
- [5] Alibaba Drops Qwen4-35B-A3B as Its First Open-Weight Model With 1M Token Context — AlphaSignal, 05/12/2026 · [originale](https://alphasignal.ai/model/alibaba-drops-qwen4-35b-a3b-as-its-first-open-weight-model-with-1m-token-context) · [testo](sources/05-alibaba-drops-qwen4-35b-a3b-as-its-first.md)
- [6] Alibaba's Qwen4-35B-A3B Runs a Million Tokens on 3B Active Parameters — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/alibaba-s-qwen4-35b-a3b-runs-a-million-tokens-on-3b-active-parameters) · [testo](sources/06-alibaba-s-qwen4-35b-a3b-runs-a-million-t.md)
- [7] Strata Runs Alibaba's 35B Qwen4 on a 6GB GPU by Streaming Weights — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/strata-runs-alibaba-s-35b-qwen4-on-a-6gb-gpu-by-streaming-weights) · [testo](sources/07-strata-runs-alibaba-s-35b-qwen4-on-a-6gb.md)
- [8] Qwen 4 35B è finalmente disponibile! — Simone Rizzo, 06/12/2026 · [originale](https://www.youtube.com/watch?v=XeVrXxDDXac) · [testo](sources/08-qwen-4-35b-e-finalmente-disponibile.md)
- [9] Qwen4 Heretic Drops Refusals by 76% With Hardware-Tuned Local Builds — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/qwen4-heretic-drops-refusals-by-76-with-hardware-tuned-local-builds) · [testo](sources/09-qwen4-heretic-drops-refusals-by-76-with.md)
- [10] https://huggingface.co/blog/qwen4 — Fonte primaria, data non nota · [originale](https://huggingface.co/blog/qwen4) · [testo](sources/10-https-huggingface-co-blog-qwen4.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
