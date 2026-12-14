---
slug: tinker-serving-beta
title: "Thinking Machines lancia Tinker Serving"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Thinking Machines lancia Tinker Serving

> Thinking Machines ha lanciato la beta pubblica di Tinker Serving, che porta i modelli fine-tuned dal training direttamente a un'API di produzione, senza esportare i pesi.

## Cos'è

Tinker Serving è il servizio di inferenza di Thinking Machines che permette di servire in produzione i propri modelli personalizzati, senza dover esportare i pesi o gestire i deployment [3]. I checkpoint fine-tuned possono ricevere traffico tramite API compatibili con OpenAI e Anthropic [1][3].

## Cosa c'è di nuovo

La novità è la chiusura del ciclo training-serving: il modello passa dal training run all'API di produzione in un unico posto [3]. Il servizio gira su endpoint dedicati con capacità pre-provisionata e un sistema di monitoraggio della salute in tempo reale [3]. Include anche un SDK di inferenza specializzato, a basso livello, che espone token grezzi con logprob completi [3].

## Come iniziare

- Accesso: nessuna waitlist, si usa la stessa API key di Tinker [3].
- Modelli disponibili nella beta: Inkling 2 Small, Inkling 2 Mini, GLM-5.3, GLM-5.3-Flash, DeepSeek-V4.1-Flash-1017, Qwen3.8-27B, Qwen4-35B-A3B [2][3].
- Documentazione: la guida introduttiva è nella documentazione di Tinker, sezione serving (tinker-docs.thinkingmachines.ai/tinker/serving/overview/) [3].
- Limiti di concorrenza di default: per aumentarli o per domande si scrive al supporto indicato nella pagina ufficiale [3].
- Le fonti non riportano comandi di installazione o esempi di codice: per quelli consultare la documentazione citata.

## Perché può interessarti

Può interessare chi vuole evitare la gestione manuale dei deployment dopo il fine-tuning. Il prezzo dell'inferenza in beta è lo stesso del campionamento normale di Tinker, e i prompt e gli output non vengono usati per il training [3]. Il servizio è compatibile con API già note, quindi la migrazione dovrebbe essere semplice [3].

## Limiti e cose da verificare

È una beta con set di funzionalità limitato e limiti di concorrenza di default [3]. L'obiettivo dichiarato è un uptime di almeno 99,9% durante la beta, ma è un target, non una garanzia verificata [3]. La lista dei modelli supportati è limitata e "altri modelli saranno aggiunti in futuro" [3]. La fonte [1] è un aggregatore di notizie e la data riportata (2026-12-09) differisce da quella di [2] e [3]; le affermazioni qui sono basate soprattutto sulla fonte primaria [3]. Non ho verificato prestazioni o latenze reali.

## Fonti

- [1] Thinking Machines' Tinker Serving Lets Developers Deploy Fine-Tuned Models Without GPUs — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/thinking-machines-tinker-serving-lets-developers-deploy-fine-tuned-models) · [testo](sources/01-thinking-machines-tinker-serving-lets-de.md)
- [2] Tinker Serving: Public Beta — TLDR AI, 10/12/2026 · [originale](https://thinkingmachines.ai/news/tinker-serving/) · [testo](sources/02-tinker-serving-public-beta.md)
- [3] https://thinkingmachines.ai/news/tinker-serving/ — Fonte primaria, data non nota · [originale](https://thinkingmachines.ai/news/tinker-serving/) · [testo](sources/03-https-thinkingmachines-ai-news-tinker-se.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
