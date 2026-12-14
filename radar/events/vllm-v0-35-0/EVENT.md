---
slug: vllm-v0-35-0
title: "Rilascio vLLM v0.35.0"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Rilascio vLLM v0.35.0

> È uscita vLLM v0.35.0, con 1709 commit di 571 contributori: nuovi modelli, default aggiornati a Python 3.14 e CUDA 13.2, molte ottimizzazioni NVIDIA e AMD e alcune rimozioni breaking.

## Cos'è

vLLM è un motore di inferenza per modelli linguistici; questa release è la versione v0.35.0 pubblicata su GitHub il 2026-12-08 [1]. Include il supporto a numerosi modelli e miglioramenti di scheduling, serving e frontend Rust [1].

## Cosa c'è di nuovo

Nuovi modelli come Kimi K3.1 Pro, Tencent HY4, Thinking Machines Inkling 2 e NVIDIA Nemotron [1]. Python 3.14 diventa il default nelle immagini Docker, CUDA passa a 13.2.1 e ROCm a 10.1 [1]. Sono annunciate accelerazioni su GB300, Hopper, Blackwell e MI355X, e nuovi endpoint come /health_generate e /v1/responses [1]. Sono rimossi Mamba1, il backend lm-format-enforcer e diversi modelli come DBRX [1].

## Come iniziare

- Installazione via PyPI con CUDA 13.2: `pip install vllm` [1]
- Installazione con uv: `uv pip install vllm --torch-backend=auto` [1]
- Immagine Docker: `docker pull vllm/vllm-openai:v0.35.0` [1]
- Wheel ROCm 10.1 e XPU: indicati nelle note di release, con i rispettivi indici [1]
- Per la documentazione dettagliata e la configurazione dei singoli modelli, le fonti rimandano alla release su GitHub, non a una guida specifica [1].

## Perché può interessarti

Per chi serve LLM in produzione, la release porta miglioramenti di throughput e latenza dichiarati, ad esempio +27% E2E su GLM-5.3-Flash con GB300 e 2.63x di decode su Qwen4Exp con FP8 su Blackwell [1]. Sono inoltre presenti correzioni di sicurezza su 24 PR [1].

## Limiti e cose da verificare

I numeri di prestazione sono dichiarati nelle note di release e non sono stati verificati indipendentemente; dipendono da hardware e carichi specifici [1]. Le fonti non dettagliano la migrazione per chi usa i componenti rimossi o deprecati (es. api_server, run_batch, TorchAO, da rimuovere in v0.37.0) [1]. Il testo della fonte è troncato, quindi alcune informazioni potrebbero mancare [1].

## Fonti

- [1] v0.35.0 — Release: vLLM, 08/12/2026 · [originale](https://github.com/vllm-project/vllm/releases/tag/v0.35.0) · [testo](sources/01-v0-35-0.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
