---
slug: vllm-v0-35-0
title: "Rilascio vLLM v0.35.0"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Rilascio vLLM v0.35.0

> È uscita vLLM v0.35.0: il sleep mode riduce la memoria GPU residua da 16.730 MiB a 3 MiB, lasciando il GPU quasi tutto al trainer nei setup RL colocati.

## Cos'è

vLLM è un motore di inferenza per LLM. Nel setup di reinforcement learning colocato, vLLM va in 'sleep' tra un rollout e l'altro per lasciare i GPU al trainer; ciò che resta occupato in sleep è memoria sottratta al trainer [3]. Il lavoro descritto riduce questa memoria per DeepSeek-V4.1-Flash con DP4EP4 su un nodo GB300 da 16.730 MiB a 3 MiB sulla GPU più carica [3].

## Cosa c'è di nuovo

Nel blog sono descritti tre passi: rilascio di ciò che vLLM possiede (contesti CUDA nei processi API, backup dei pesi con cudaHostAlloc), checkpoint CUDA di ogni worker tramite CUDACheckpointExecutor, e rimozione dei 128 MiB residui di UVM con staging in memoria pinned e policy NUMA [3]. Le PR corrispondenti sono elencate come merged su main, mentre altre sono ancora aperte [3]. Le note di release citano sicurezza, nuovi modelli e il supporto a Python 3.14 e CUDA 13.2 [2].

## Come iniziare

- Repository: github.com/vllm-project/vllm, tag v0.35.0 [2].
- Installazione: pip install vllm (CUDA 13.2) oppure uv pip install vllm --torch-backend=auto [2].
- Docker: vllm/vllm-openai:v0.35.0 [2].
- Il flag --enable-nccl-comm-suspend e CUDACheckpointExecutor per TP single-node sono citati come merged [3]. Le fonti non descrivono come attivare il sleep mode né la configurazione a livello di API: consultare la documentazione del progetto e le PR citate [3].

## Perché può interessarti

Per chi fa RL colocato su GPU condivise, il passaggio da 16 GiB a 3 MiB di residuo libera memoria per il trainer. Le fonti riportano micro-batch 2 possibile sotto 12,6 GiB e throughput più alto (3.041 → 3.257 token/s per GPU) su un modello dense da 46B [3]. Il wake dopo il primo ciclo evita il reload dei pesi e la ricattura dei CUDA graph, che costavano 135–175 s e 79–118 s [3].

## Limiti e cose da verificare

I risultati si riferiscono a un setup specifico (DeepSeek-V4.1-Flash, GB300, driver 610) [3]. Il checkpoint con DP+EP e alcuni setup richiedono patch dal fork aoshen02/vllm e PR NCCL ancora aperte, non presenti su main [3]. Il NCCL symmetric memory cross-node resta disattivato [3]. Le fonti non indicano per quali configurazioni il rilascio sia completo: il numero di 3 MiB è misurato su un singolo setup [3]. La fonte [1] è un riassunto secondario e non aggiunge dettagli rispetto al blog primario [3]. Alcuni numeri di performance nelle note di release sono riportati senza confronto indipendente [2].

## Fonti

- [1] vLLM Sleep Now Gives the Trainer the Whole GPU, Leaving Just 3 MiB — TLDR AI, 08/12/2026 · [originale](https://vllm.ai/blog/2026-12-07-sleep-whole-gpu) · [testo](sources/01-vllm-sleep-now-gives-the-trainer-the-who.md)
- [2] v0.35.0 — Release: vLLM, 08/12/2026 · [originale](https://github.com/vllm-project/vllm/releases/tag/v0.35.0) · [testo](sources/02-v0-35-0.md)
- [3] https://vllm.ai/blog/2026-12-07-sleep-whole-gpu — Fonte primaria, data non nota · [originale](https://vllm.ai/blog/2026-12-07-sleep-whole-gpu) · [testo](sources/03-https-vllm-ai-blog-2026-12-07-sleep-whol.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
