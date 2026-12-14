---
slug: qwen4-35b-a3b-rilascio
title: "Alibaba rilascia Qwen4-35B-A3B open-weight con contesto da 1M di token"
weeks: [2026-W49, 2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Alibaba rilascia Qwen4-35B-A3B open-weight con contesto da 1M di token

> Alibaba ha rilasciato Qwen4-35B-A3B, un modello open-weight multimodale (testo, immagini, video) con finestra di contesto da 1 milione di token, licenza Apache-2.0.

## Cos'è

Qwen4-35B-A3B è un modello mixture-of-experts con circa 35 miliardi di parametri, di cui circa 3,8 miliardi attivi per token, e circa 20,5 miliardi di parametri di embedding N-gram per livello (PLE) [3]. Accetta input di testo, immagini e video e produce testo [3]. Il checkpoint è disponibile su Hugging Face [3][15].

## Cosa c'è di nuovo

Il decoder testuale ripete un pattern a quattro livelli: tre con Gated DeltaNet e uno con Qwen Sparse Attention, che seleziona fino a 512 gruppi di token [3]. Ogni token usa quattro flussi residui mescolati da gate appresi, e il primo blocco ha una tabella PLE da 20,5B parametri [3]. Il modello è supportato il giorno zero in transformers, llama.cpp, vLLM, SGLang, MLX e altri [3]. Le fonti riportano anche versioni GGUF quantizzate [5][10] e l'uso di MTP come drafter [3].

## Come iniziare

- Repository e pesi: Hugging Face, modello Qwen/Qwen4-35B-A3B [3][15].
- Con transformers: pipeline "image-text-to-text" con model="Qwen/Qwen4-35B-A3B" e device_map="auto", come mostrato nel post [3].
- Controllo del ragionamento: parametro reasoning_effort con valori "xhigh", "high", "low", "off" [3].
- Per GGUF/llama.cpp, MLX o vLLM: le fonti indicano il supporto ma non i comandi precisi; consulta la documentazione di llama.cpp, MLX e vLLM e le schede dei build GGUF/MLX citate [3][14].
- Fine-tuning: il post di Hugging Face dice che spiega come farlo, ma i dettagli non sono nelle fonti fornite; vedi il post completo [3].

## Perché può interessarti

Contesto da 1M di token, multimodalità nativa e licenza Apache-2.0 lo rendono interessante per agenti e coding. Le fonti lo descrivono come comparabile a Qwen 3.8 Flash Next, più grande, in alcuni benchmark [3]. Esistono build pensate per eseguirlo localmente, anche su GPU da 12 GB o Mac da 24 GB [10][14].

## Limiti e cose da verificare

Le affermazioni sui benchmark e sulle prestazioni (es. 124 token/s su RTX A6000 [13]) provengono da terzi o da post della community, non sono verificate. Alcune fonti parlano di versioni "uncensored" o "decensored" [4][9]: non ne ho verificato l'origine e sono build di terzi, non rilasci di Alibaba. Il video [8] contiene affermazioni non verificate (es. confronti con altri modelli, "looped transformer"). Le fonti non riportano i prezzi API né dettagli di licenza oltre Apache-2.0 indicato da [3].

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
- [11] Alibaba's Qwen4-35B-A3B Brings Open Weights to Local Inference for Developers — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/model/alibaba-s-qwen4-35b-a3b-brings-open-weights-to-local-inference-for-developers) · [testo](sources/11-alibaba-s-qwen4-35b-a3b-brings-open-weig.md)
- [12] Thinking Machines Brings Alibaba's Qwen4-35B-A3B to Managed LoRA Training — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/thinking-machines-brings-alibaba-s-qwen4-35b-a3b-to-managed-lora-training) · [testo](sources/12-thinking-machines-brings-alibaba-s-qwen4.md)
- [13] WaveCut Packages Qwen4-35B Into NInfer v3 and Hits 124 Tokens per Second — AlphaSignal, 10/12/2026 · [originale](https://alphasignal.ai/model/wavecut-packages-qwen4-35b-into-ninfer-v3-and-hits-124-tokens-per-second) · [testo](sources/13-wavecut-packages-qwen4-35b-into-ninfer-v.md)
- [14] Unsloth Squeezes Alibaba's Qwen4-35B Into 24 GB Macs — AlphaSignal, 10/12/2026 · [originale](https://alphasignal.ai/model/unsloth-squeezes-alibaba-s-qwen4-35b-into-24-gb-macs) · [testo](sources/14-unsloth-squeezes-alibaba-s-qwen4-35b-int.md)
- [15] https://huggingface.co/blog/qwen4 — Fonte primaria, data non nota · [originale](https://huggingface.co/blog/qwen4) · [testo](sources/15-https-huggingface-co-blog-qwen4.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
