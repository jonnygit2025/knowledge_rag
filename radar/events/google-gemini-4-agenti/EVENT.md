---
slug: google-gemini-4-agenti
title: "Google Gemini 4 e nuovi rilasci per gli agenti"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Google Gemini 4 e nuovi rilasci per gli agenti

> Google ha rilasciato Gemini 4 (modelli Neon, Carbon, Hydrogen) e un pilot che permette agli abbonati Google AI Ultra di usarli in alcuni agenti di coding terzi, oltre a un MCP per Google Maps.

## Cos'è

Gemini 4 è la nuova famiglia di modelli Google, con Carbon pensato per lavori lunghi e complessi, Neon come modello bilanciato tra prestazioni e costo, Hydrogen come modello più piccolo ed efficiente [1][2]. Il pilot consente agli abbonati Google AI Ultra di collegare il proprio piano personale in agenti di coding come Amp, OpenCode, Pi, OpenClaw ed altri, usando i modelli Gemini 4 con una quota mensile separata [2][3][4].

## Cosa c'è di nuovo

Novità principali: il pilot di integrazione del piano Google AI Ultra con agenti terzi, valido fino al 9 gennaio 2027 [2]; un MCP per Google Maps che permette agli agenti di interrogare dati di luoghi in linguaggio naturale [1][5]; un modello Gemini Decision per classificazione e scoring su testo, immagini, audio, video e PDF [5]; una CLI e un MCP per Google Colab e API/MCP per Gemini Notebook (ex NotebookLM) [5].

## Come iniziare

- Pilot agenti: in un agente supportato (es. OpenCode), nelle impostazioni del provider scegliere "Google AI Ultra plan", autenticarsi nel browser con l'account personale collegato al piano e selezionare un modello Gemini 4 [2].
- Usare solo le app elencate ufficialmente nella guida utente Google (https://aistudio.google.com/docs/google-ai-plan-in-other-apps) [2].
- Per Maps MCP, Colab e Notebook API le fonti non riportano comandi di installazione né nomi di pacchetto: consultare la documentazione ufficiale Google indicata nelle fonti o i canali del video [1][5].

## Perché può interessarti

Permette di provare modelli Gemini 4 in strumenti di coding già usati, senza gestire una API key separata, e offre prezzi e prestazioni dichiarati competitivi con Claude Opus [1][2]. I tool Maps e Notebook aprono casi d'uso per agenti che lavorano su dati geografici e documentali [1][5].

## Limiti e cose da verificare

I benchmark citati nel video sono in parte pubblicati dall'azienda; la fonte indica che i dati indipendenti di Artificial Analysis mostrano Neon a 62 contro 59 di Opus, ma non sono verificati qui [1][5]. Il pilot è limitato ai soli abbonati Ultra con account personale (non Workspace, Pro/Plus, né membri di gruppi familiari) e dura 30 giorni, con possibili cambiamenti [2]. Le fonti non riportano prezzi ufficiali né dettagli d'installazione dei nuovi MCP; il Decision model e la roadmap di Notebook sono presentati solo dal video, senza conferma da fonti primarie [5].

## Fonti

- [1] Google RIENTRA Nella Corsa all'IA (5 Nuovi Rilasci) — Dario Fontanel, 09/12/2026 · [originale](https://www.youtube.com/watch?v=T2nh486EaIk) · [testo](sources/01-google-rientra-nella-corsa-all-ia-5-nuov.md)
- [2] Try your Google AI Ultra plan in eligible coding agents — Google AI, 09/12/2026 · [originale](https://blog.google/innovation-and-ai/technology/developers-tools/google-ai-ultra-eligible-coding-agents/) · [testo](sources/02-try-your-google-ai-ultra-plan-in-eligibl.md)
- [3] Google Lets Seven Coding Agents Run Gemini 4 Without an API Key — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/google-lets-seven-coding-agents-run-gemini-4-without-an-api-key) · [testo](sources/03-google-lets-seven-coding-agents-run-gemi.md)
- [4] OpenCode Lets Google AI Ultra Subscribers Run Gemini 4 Free in Terminal — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/opencode-lets-google-ai-ultra-subscribers-run-gemini-4-free-in-terminal) · [testo](sources/04-opencode-lets-google-ai-ultra-subscriber.md)
- [5] Google: 5 nuovi rilasci per gli agenti AI (Maps MCP, Gemini 4, Colab, Notebook) — Dario Fontanel, 11/12/2026 · [originale](https://www.youtube.com/watch?v=8FuKs_W1I8o) · [testo](sources/05-google-5-nuovi-rilasci-per-gli-agenti-ai.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
