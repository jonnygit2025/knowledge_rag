---
slug: qwen4-35b-a3b-rilascio
title: "Alibaba rilascia Qwen4-35B-A3B open-weight con contesto da 1M di token"
weeks: [2026-W49, 2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Alibaba rilascia Qwen4-35B-A3B open-weight con contesto da 1M di token

> Alibaba ha rilasciato Qwen4-35B-A3B open-weight, multimodale, con contesto da 1M di token: vale la pena dargli un'occhiata per l'uso locale e gli agenti di coding.

## Cos'è

Qwen4-35B-A3B è un modello multimodale mixture-of-experts con circa 35 miliardi di parametri totali e circa 3,8 miliardi attivi per token, e una finestra di contesto da 1 milione di token; supporta input testo, immagine e video con output testuale, licenza Apache-2.0 [3]. Il modello include anche circa 20,5 miliardi di parametri per gli n-gram embedding per layer (PLE) [3].

## Cosa c'è di nuovo

Rispetto ai modelli precedenti, l'architettura alterna layer Gated DeltaNet e layer di Qwen Sparse Attention, con un indexer che seleziona fino a 512 gruppi da 4 token per query [3]. Sono disponibili checkpoint BF16, FP8, GGUF e MLX, con un drafter MTP per GGUF e OMLX e livelli di reasoning_effort regolabili [3]. Sono state riportate quantizzazioni e varianti della comunità, ad esempio per GPU da 6 GB con streaming dei pesi su SSD [7] e per Mac da 24 GB [16].

## Come iniziare

- Repository e pesi ufficiali: il checkpoint è su Hugging Face, sotto Qwen/Qwen4-35B-A3B [3][19].
- Inferenza: il post cita supporto day-0 in transformers, llama.cpp, vLLM, SGLang, MLX e altri; la fonte mostra esempi con la pipeline `image-text-to-text` e con `AutoModelForMultimodalLM` [3].
- Per i comandi precisi di installazione e di avvio di llama.cpp o vLLM non ho dettagli nelle fonti: consulta il blog ufficiale su Hugging Face [3] e la documentazione dei singoli progetti.
- Varianti locali: le quantizzazioni GGUF e MLX sono citate in [10][15][16], ma senza istruzioni dettagliate: verifica i repository indicati lì.

## Perché può interessarti

È un modello open-weight con contesto molto lungo e attivazione sparsa (3,8B attivi), quindi potenzialmente eseguibile in locale; fonti indipendenti lo descrivono come competitivo con modelli molto più grandi su coding e agenti [6][13][17]. Interessa per agenti locali, privacy e fine-tuning, anche tramite LoRA [14].

## Limiti e cose da verificare

Le affermazioni sui benchmark e sul confronto con modelli più grandi provengono da post e video di terze parti (es. [8][11]) e dal model card citato solo in parte: non le ho verificate. Le varianti 'uncensored', le versioni 'looped' e gli adapter della comunità [4][9][11][17] non sono affiliate ad Alibaba e la qualità varia; alcuni post segnalano che i loop possono non migliorare il modello. Una ricerca indica che, su hardware diverso da quello del test, l'output a temperatura 0 può non essere deterministico (differenze dopo il token 2.052 per l'ordinamento dei blocchi e i pareggi nel top-k) [12][20]. Il testo delle fonti contiene anche incongruenze sulle dimensioni del modello (35B, 57B totali [19]): verifica sul model card ufficiale.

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
- [10] ISTA's DASLab Squeezes Qwen4-35B Into 15 GB Running on a $300 GPU — AlphaSignal, 07/12/2026 · [originale](https://alphasignal.ai/model/ista-s-daslab-squeezes-qwen4-35b-into-15-gb-running-on-a-300-gpu) · [testo](sources/10-ista-s-daslab-squeezes-qwen4-35b-into-15.md)
- [11] Ho scaricato Qwen 4 35B. Guarda cosa ci ho costruito sul mio PC — Simone Rizzo, 07/12/2026 · [originale](https://www.youtube.com/watch?v=cypSNu8peA4) · [testo](sources/11-ho-scaricato-qwen-4-35b-guarda-cosa-ci-h.md)
- [12] Nine strange things Qwen4 did on one rented GPU — TLDR AI, 08/12/2026 · [originale](https://siddhantkhare.com/writing/nine-strange-things-qwen4-did) · [testo](sources/12-nine-strange-things-qwen4-did-on-one-ren.md)
- [13] Alibaba's Qwen4-35B-A3B Brings Open Weights to Local Inference for Developers — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/model/alibaba-s-qwen4-35b-a3b-brings-open-weights-to-local-inference-for-developers) · [testo](sources/13-alibaba-s-qwen4-35b-a3b-brings-open-weig.md)
- [14] Thinking Machines Brings Alibaba's Qwen4-35B-A3B to Managed LoRA Training — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/thinking-machines-brings-alibaba-s-qwen4-35b-a3b-to-managed-lora-training) · [testo](sources/14-thinking-machines-brings-alibaba-s-qwen4.md)
- [15] WaveCut Packages Qwen4-35B Into NInfer v3 and Hits 124 Tokens per Second — AlphaSignal, 10/12/2026 · [originale](https://alphasignal.ai/model/wavecut-packages-qwen4-35b-into-ninfer-v3-and-hits-124-tokens-per-second) · [testo](sources/15-wavecut-packages-qwen4-35b-into-ninfer-v.md)
- [16] Unsloth Squeezes Alibaba's Qwen4-35B Into 24 GB Macs — AlphaSignal, 10/12/2026 · [originale](https://alphasignal.ai/model/unsloth-squeezes-alibaba-s-qwen4-35b-into-24-gb-macs) · [testo](sources/16-unsloth-squeezes-alibaba-s-qwen4-35b-int.md)
- [17] Qwen 4 35B Loop, questo è il nuovo trend del momento prendere modelli open e trasformarli in Loop — Simone Rizzo, 11/12/2026 · [originale](https://www.youtube.com/watch?v=r91Z_TQU85U) · [testo](sources/17-qwen-4-35b-loop-questo-e-il-nuovo-trend.md)
- [18] Qwen4 Gets a Coding Brain Trained on 400 Debugging Traces — AlphaSignal, 13/12/2026 · [originale](https://alphasignal.ai/model/qwen4-gets-a-coding-brain-trained-on-400-debugging-traces) · [testo](sources/18-qwen4-gets-a-coding-brain-trained-on-400.md)
- [19] https://huggingface.co/blog/qwen4 — Fonte primaria, data non nota · [originale](https://huggingface.co/blog/qwen4) · [testo](sources/19-https-huggingface-co-blog-qwen4.md)
- [20] https://siddhantkhare.com/writing/nine-strange-things-qwen4-did — Fonte primaria, data non nota · [originale](https://siddhantkhare.com/writing/nine-strange-things-qwen4-did) · [testo](sources/20-https-siddhantkhare-com-writing-nine-str.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
