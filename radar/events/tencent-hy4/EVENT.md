---
slug: tencent-hy4
title: "Tencent rilascia Hy4 open-weight multimodale con contesto da un milione di token"
weeks: [2026-W48]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Tencent rilascia Hy4 open-weight multimodale con contesto da un milione di token

> Tencent ha rilasciato Hy4, un modello open-weight multimodale (testo e immagini) con contesto da un milione di token, pensato per coding, uso del computer e assistenti a lungo termine.

## Cos'è

Hy4 è un modello Mixture-of-Experts sviluppato dal Tencent Hy Team, con backbone linguistico da 770B parametri totali, di cui 49B attivi per token [2]. Ha 78 layer: il primo con FFN denso, i restanti 77 con FFN MoE, ciascuno con 256 expert instradati e 1 expert condiviso; ogni token attiva i top-8 expert instradati più quello condiviso [2]. È inoltre integrato un drafter a 5 layer (3,3B parametri) per lo speculative decoding [2].

## Cosa c'è di nuovo

Secondo la sintesi di TLDR AI, la novità è la combinazione di input multimodale, contesto da un milione di token, attenzione sparsa e drafter per lo speculative decoding [1]. La fonte indica come target coding, uso del computer, finanza, ricerca e workflow di assistenti a lunga durata [1]. Il modello viene presentato come open-weight [1][2].

## Come iniziare

- Repository e documentazione: il modello è su Hugging Face (tencent/Hy4) e il progetto ha un repository GitHub (Tencent-Hunyuan/Hy4) e una pagina ufficiale citati nella model card [2].
- Transformers: `pip install -U transformers accelerate`, poi `pipeline("image-text-to-text", model="tencent/Hy4")` o `AutoModelForMultimodalLM` con `device_map="auto"` [2].
- vLLM: `pip install vllm` e `vllm serve tencent/Hy4`, con endpoint compatibile OpenAI su porta 8000 [2].
- SGLang: `pip install sglang` e `python3 -m sglang.launch_server --model-path tencent/Hy4 --port 30000` [2].
- Docker Model Runner: `docker model run hf.co/tencent/Hy4` [2].
- Requisiti hardware e licenza: non specificati nelle fonti; verificarli nella model card e nel repository.

## Perché può interessarti

Per chi lavora su sistemi multimodali o agenti, un modello open-weight con contesto molto lungo e più runtime supportati (vLLM, SGLang, Transformers) permette di sperimentare in locale o su infrastruttura propria [1][2]. La presenza di un drafter integrato per lo speculative decoding può interessare chi cerca inferenza più rapida [2].

## Limiti e cose da verificare

Le fonti non riportano benchmark, costi di memoria né prestazioni verificate, quindi le affermazioni sulla qualità vanno testate direttamente [1][2]. C'è una discrepanza: [1] parla di supporto a testo, immagini e video, mentre la model card descrive solo comprensione di testo e immagini [1][2]. La pagina di [2] è troncata e non mostra la licenza. Il link GGUF nella pagina rimanda a un repository (AngelSlim) di terze parti, da verificare prima dell'uso [2]. La sintesi di [1] è un riassunto e non sostituisce la model card.

## Fonti

- [1] Tencent Releases Hy4 With Multimodal Input and Million-Token Context — TLDR AI, 23/11/2026 · [originale](https://huggingface.co/tencent/Hy4) · [testo](sources/01-tencent-releases-hy4-with-multimodal-inp.md)
- [2] https://huggingface.co/tencent/Hy4 — Fonte primaria, data non nota · [originale](https://huggingface.co/tencent/Hy4) · [testo](sources/02-https-huggingface-co-tencent-hy4.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
