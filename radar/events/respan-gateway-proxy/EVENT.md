---
slug: respan-gateway-proxy
title: "Proxy multi-provider: Respan Gateway e Tokedex di Artificial Analysis"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Proxy multi-provider: Respan Gateway e Tokedex di Artificial Analysis

> Due novità sui proxy multi-provider per LLM: Respan Gateway, un binario Rust che unifica OpenAI, Anthropic e Gemini dietro un unico endpoint, e Tokedex di Artificial Analysis, un gateway self-hosted che instrada le richieste usando i propri dati di benchmark.

## Cos'è

Respan Gateway è un proxy basato su un singolo binario Rust che espone un unico endpoint per i principali vendor LLM [1]. Tokedex è un gateway LLM self-hosted, rilasciato da Artificial Analysis, che instrada le richieste tra provider sulla base dei dati di benchmark della stessa azienda [2].

## Cosa c'è di nuovo

Respan Gateway introduce richieste hedged, supporto a strumenti MCP e un overhead dichiarato sotto il millisecondo [1]. Tokedex, secondo la fonte, combina routing basato su benchmark, osservabilità completa e assenza di vendor lock-in [2].

## Come iniziare

Le fonti fornite non indicano repository, comandi di installazione o passi di configurazione per nessuno dei due progetti. Per iniziare, consulta la documentazione ufficiale di Respan e di Artificial Analysis, linkata dagli articoli di AlphaSignal [1][2].

## Perché può interessarti

Un unico endpoint per più provider semplifica il cambio di modello e riduce la dipendenza da un singolo vendor [1][2]. Il routing basato su benchmark e le richieste hedged possono interessare chi cerca compromessi tra costo, latenza e qualità [1][2].

## Limiti e cose da verificare

Tutte le informazioni derivano da brevi riassunti di AlphaSignal, non da documentazione tecnica o benchmark verificati [1][2]. Le cifre di overhead e le affermazioni su osservabilità e assenza di lock-in non sono state verificate: prima di adottarli conviene testarli direttamente.

## Fonti

- [1] Respan Gateway Unifies OpenAI, Anthropic and Gemini Behind one Rust Proxy — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/repo/respan-gateway-unifies-openai-anthropic-and-gemini-behind-one-rust-proxy) · [testo](sources/01-respan-gateway-unifies-openai-anthropic.md)
- [2] Artificial Analysis Turns Benchmark Data Into an Open-Source AI Router — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/artificial-analysis-turns-benchmark-data-into-an-open-source-ai-router) · [testo](sources/02-artificial-analysis-turns-benchmark-data.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
