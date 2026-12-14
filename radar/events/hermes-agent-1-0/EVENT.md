---
slug: hermes-agent-1-0
title: "Nous Research rilascia Hermes Agent 1.0"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Nous Research rilascia Hermes Agent 1.0

> Nous Research ha rilasciato Hermes Agent 1.0, un agente AI autonomo con memoria persistente, skill riutilizzabili e integrazioni di messaggistica, ora con una nuova interfaccia desktop e un workspace unificato locale-cloud.

## Cos'è

Hermes Agent è un agente AI autonomo, open source (licenza MIT), sviluppato da Nous Research. Crea skill dall'esperienza, le migliora durante l'uso, cerca nelle conversazioni passate e funziona da CLI, Telegram, Discord, Slack, WhatsApp e Signal tramite un unico processo gateway [1][6]. Supporta molti modelli (Nous Portal, OpenRouter, OpenAI, endpoint propri) cambiabili con `hermes model` [6].

## Cosa c'è di nuovo

La 1.0 esce dalla beta con un'interfaccia ridisegnata, un workspace unificato locale-remoto-cloud, chiamate API dichiarate il 15% più economiche e controllo desktop remoto con permessi [2][5]. Include anche la migrazione dell'agente da locale a cloud e chat di gruppo tra più macchine [5]. Un connettore Gmail permette di leggere, bozzare e inviare email, e Gemini 4 è accessibile tramite login Google AI Ultra [3].

## Come iniziare

- Repository: https://github.com/NousResearch/hermes-agent [1][6]
- Installazione Linux/macOS/WSL2: script `install.sh` indicato nel README [6]
- Windows nativo: script PowerShell `install.ps1` indicato nel README [6]
- Android/Termux: repository APT firmato per aarch64, guida dedicata [6]
- Primo avvio: `hermes` dopo aver ricaricato la shell [6]
- Documentazione: https://hermes-agent.nousresearch.com/docs/ [6]
Le fonti non riportano i comandi esatti per il connettore Gmail o per la migrazione cloud: consultare la documentazione.

## Perché può interessarti

Per chi sviluppa agenti, offre memoria persistente, esecuzione schedulata, subagenti paralleli e backend eseguibili su VPS economici o ambienti serverless che costano quasi nulla quando inattivi [6]. La possibilità di cambiare modello senza modificare il codice riduce il lock-in [6].

## Limiti e cose da verificare

Le fonti giornalistiche (AlphaSignal, TLDR AI) riportano i dati di risparmio (15%) e le funzioni nuove senza benchmark indipendenti, quindi sono affermazioni non verificate [2][5]. Il README è la fonte primaria per le funzioni ma non riporta le novità specifiche della 1.0 [6]. Il connettore Gmail e l'accesso a Gemini 4 via Google AI Ultra richiedono verifica dei termini d'uso e della disponibilità reale [3]. Il README contiene il troncamento della sezione Windows Defender, quindi alcuni dettagli di installazione non sono verificabili da queste fonti.

## Fonti

- [1] Hermes Agent (GitHub Repo) — TLDR AI, 09/12/2026 · [originale](https://github.com/NousResearch/hermes-agent) · [testo](sources/01-hermes-agent-github-repo.md)
- [2] Nous Research's Hermes Agent 1.0 Unifies Local and Cloud AI Agents — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/nous-research-s-hermes-agent-1-0-unifies-local-and-cloud-ai-agents) · [testo](sources/02-nous-research-s-hermes-agent-1-0-unifies.md)
- [3] Nous Research's Hermes Agent Unlocks Gemini 4 and Gmail Without an API Key — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/nous-research-s-hermes-agent-unlocks-gemini-4-and-gmail-without-an-api-key) · [testo](sources/03-nous-research-s-hermes-agent-unlocks-gem.md)
- [4] Nous Research's Proof Finder Lets AI Draft and Verify Lean 4 Math Proofs — AlphaSignal, 10/12/2026 · [originale](https://alphasignal.ai/news/nous-research-s-proof-finder-lets-ai-draft-and-verify-lean-4-math-proofs) · [testo](sources/04-nous-research-s-proof-finder-lets-ai-dra.md)
- [5] Nous Research Ships Hermes Agent 1.0 to Cut API Costs by 15% — AlphaSignal, 11/12/2026 · [originale](https://alphasignal.ai/news/nous-research-ships-hermes-agent-1-0-to-cut-api-costs-by-15) · [testo](sources/05-nous-research-ships-hermes-agent-1-0-to.md)
- [6] NousResearch/hermes-agent — README — Fonte primaria, data non nota · [originale](https://github.com/NousResearch/hermes-agent) · [testo](sources/06-nousresearch-hermes-agent-readme.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
