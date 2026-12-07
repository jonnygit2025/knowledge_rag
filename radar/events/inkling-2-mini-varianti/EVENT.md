---
slug: inkling-2-mini-varianti
title: "Inkling 2 Mini: RightNow Mini, quantizzazione 12 GB e tune di sicurezza"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Inkling 2 Mini: RightNow Mini, quantizzazione 12 GB e tune di sicurezza

> RightNow Mini è una variante di Inkling 2 Mini, con pesi originali, pensata per il lavoro di coding su una singola GPU: più veloce e con una modalità 'deep' che migliora i risultati su SWE-bench Verified.

## Cos'è

RightNow Mini è Inkling 2 Mini configurato per fare lavoro di coding rapidamente su una singola GPU, con licenza Apache 2.0 [1][5]. Ha due componenti: un motore che serve il modello via server compatibile OpenAI con speculative decoding, e una modalità 'deep' che esegue un task più volte e mantiene la patch su cui i tentativi concordano [5]. I pesi sono quelli originali di Inkling 2 Mini, scaricati dal repository di Thinking Machines [5].

## Cosa c'è di nuovo

Il motore porta a 729,6 token/s su un flusso contro i 257,7 della configurazione standard (2,83 volte) [1][5]. La modalità deep risolve 92 task su 100 di SWE-bench Verified con 32 tentativi, contro 75 con un singolo tentativo [1][5]. Il motore usa un modello draft piccolo, Inkling 2 Mini DFlash2 di incoai, che propone i token successivi e che Inkling 2 Mini verifica [5]. Il repository riporta anche che un fine-tuning e due copie più piccole del modello non hanno superato l'originale [5].

## Come iniziare

- Repository: https://huggingface.co/RightNowAI/RightNow-Mini [5]
- Pesi originali di Inkling 2 Mini: scaricabili dal repository di Thinking Machines, come indicato nel README [5]
- Gli script (motore, costruzione del drafter, deep/select.py) e i risultati grezzi sono nel repository [5]
- Il server si avvia con uno script del repository; per il testo esatto del motore standard si usa DRAFT=0 [5]
- Le istruzioni complete di installazione (Docker, Hugging Face CLI) sono nel README del repository, che il testo fornito non riporta per intero [5]

## Perché può interessarti

Chi lavora con agenti di coding su hardware singolo può ottenere più velocità e una percentuale più alta di task risolti senza un secondo modello né una test suite [5]. Il repository dichiara inoltre che il risultato a 32 tentativi arriva a 2 task dal dato riportato per Opus 5.5 con lo stesso agente, ma è un confronto fatto dagli autori [5].

## Limiti e cose da verificare

- I numeri (2,83x, 92/100, 729,6 token/s) sono riportati dal repository e non sono stati verificati indipendentemente [5]; una fonte giornalistica li riprende senza dettagli [1].
- Il drafting cambia leggermente il testo generato: su 200 prompt, solo 6 risultati coincidono token per token con la modalità senza drafting [5].
- La modalità deep costa tanto calcolo quanti sono i tentativi: 8 tentativi su un task hanno richiesto da 1,1 a 8,4 minuti [5].
- Un Medium del 2026-12-03 confronta Inkling 2 Mini con Qwen 3.8 27B sul coding, ma il testo fornito è solo un'anteprima e non riporta risultati [3].
- Una fonte AlphaSignal descrive un fine-tuning di sicurezza che riduce i rifiuti del 99%, ma il testo fornito non dà dettagli tecnici né riguarda direttamente RightNow Mini [2].
- Una fonte AlphaSignal segnala quantizzazioni GGUF di Inkling 2 Mini da 6,5 a 11,7 GB; non è chiaro se siano collegate a RightNow Mini, che il repository descrive con pesi originali a 20,19 GB [4][5].

## Fonti

- [1] RightNow Mini (Hugging Face Repo) — TLDR AI, 02/12/2026 · [originale](https://huggingface.co/RightNowAI/RightNow-Mini) · [testo](sources/01-rightnow-mini-hugging-face-repo.md)
- [2] Inkling 2 Mini Gets a Security Tune That Slashes Refusals by 99% — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/model/inkling-2-mini-gets-a-security-tune-that-slashes-refusals-by-99) · [testo](sources/02-inkling-2-mini-gets-a-security-tune-that.md)
- [3] Inkling 2 Mini vs Qwen 3.8 27B: Does the “Better at Coding” Claim Hold Up? — Medium — Artificial Intelligence, 04/12/2026 · [originale](https://medium.com/@khmerlux8878/inkling-2-mini-vs-qwen-3-8-27b-does-the-better-at-coding-claim-hold-up-781c60ec0df5) · [testo](sources/03-inkling-2-mini-vs-qwen-3-8-27b-does-the.md)
- [4] Benjamin Marie Squeezes Inkling 2 Mini to 12 GB With Near-Perfect Accuracy — AlphaSignal, 05/12/2026 · [originale](https://alphasignal.ai/model/benjamin-marie-squeezes-inkling-2-mini-to-12-gb-with-near-perfect-accuracy) · [testo](sources/04-benjamin-marie-squeezes-inkling-2-mini-t.md)
- [5] https://huggingface.co/RightNowAI/RightNow-Mini — Fonte primaria, data non nota · [originale](https://huggingface.co/RightNowAI/RightNow-Mini) · [testo](sources/05-https-huggingface-co-rightnowai-rightnow.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
