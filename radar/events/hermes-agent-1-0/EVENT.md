---
slug: hermes-agent-1-0
title: "Nous Research rilascia Hermes Agent 1.0"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Nous Research rilascia Hermes Agent 1.0

> Nous Research ha rilasciato Hermes Agent 1.0: un agente AI open source con memoria persistente, skill riutilizzabili e integrazioni di messaggistica, ora con interfaccia desktop rinnovata e workspace unificato locale-cloud.

## Cos'è

Hermes Agent è un agente AI autonomo, sviluppato da Nous Research, che esegue compiti con memoria persistente, skill riutilizzabili e integrazioni con piattaforme di messaggistica [1]. Il README descrive un ciclo di apprendimento integrato: crea skill dall'esperienza, le migliora durante l'uso e cerca nelle conversazioni passate [6]. Supporta diversi modelli (Nous Portal, OpenRouter, OpenAI, endpoint propri) cambiabili con il comando `hermes model` [6].

## Cosa c'è di nuovo

La versione 1.0 esce dalla beta con un'interfaccia ridisegnata, un workspace unificato locale-remoto-cloud, chiamate API dichiarate ~15% più economiche e controllo remoto del desktop con permessi [2][5]. La fonte cita anche chat di gruppo multi-macchina e migrazione di agenti dal locale al cloud [5]. Un articolo segnala un connettore Gmail per leggere, bozzare e inviare email, e l'accesso a modelli Gemini tramite login Google AI Ultra [3].

## Come iniziare

- Repository: github.com/NousResearch/hermes-agent (licenza MIT) [6]
- Linux/macOS/WSL2: installazione con script curl dal sito ufficiale indicato nel README [6]
- Windows nativo: script PowerShell dal README; richiede Python 3.14 e altri tool, gestiti dall'installer [6]
- Android/Termux: repository APT firmato, con canale stable e canary [6]
- Primo avvio: `hermes` dopo aver ricaricato la shell [6]
- Documentazione: hermes-agent.nousresearch.com/docs [6]

## Perché può interessarti

Interessa chi vuole un agente che persiste tra sessioni, può girare su un VPS economico o su backend serverless e si collega a Telegram, Discord, Slack, WhatsApp e Signal [6]. Le funzioni di pianificazione (cron) e i subagent paralleli coprono automazioni ricorrenti e flussi multi-step [6].

## Limiti e cose da verificare

Le fonti giustificano il quadro generale, ma non riportano benchmark indipendenti né dettagli completi sui prezzi. Il risparmio del 15% sulle chiamate API è dichiarato dagli articoli di AlphaSignal, non verificato. Le integrazioni Gmail e Gemini 4 vengono da un solo articolo [3] e le sue affermazioni non sono confermate da altre fonti qui fornite. Il README contiene avvisi di falsi positivi antivirus su uv.exe in Windows [6]. Per comandi precisi, requisiti aggiornati e stato di Gemini/Gmail, consultare il repository e la documentazione ufficiale.

## Fonti

- [1] Hermes Agent (GitHub Repo) — TLDR AI, 09/12/2026 · [originale](https://github.com/NousResearch/hermes-agent) · [testo](sources/01-hermes-agent-github-repo.md)
- [2] Nous Research's Hermes Agent 1.0 Unifies Local and Cloud AI Agents — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/nous-research-s-hermes-agent-1-0-unifies-local-and-cloud-ai-agents) · [testo](sources/02-nous-research-s-hermes-agent-1-0-unifies.md)
- [3] Nous Research's Hermes Agent Unlocks Gemini 4 and Gmail Without an API Key — AlphaSignal, 09/12/2026 · [originale](https://alphasignal.ai/news/nous-research-s-hermes-agent-unlocks-gemini-4-and-gmail-without-an-api-key) · [testo](sources/03-nous-research-s-hermes-agent-unlocks-gem.md)
- [4] Running Out of Grok Bot Credits? How I Reinstalled Hermes Agent on Mac With Two Telegram Assistants — Medium — Artificial Intelligence, 10/12/2026 · [originale](https://medium.com/@gsangeryeee/running-out-of-grok-bot-credits-how-i-reinstalled-hermes-agent-on-mac-with-two-telegram-assistants-29b07a9f0147) · [testo](sources/04-running-out-of-grok-bot-credits-how-i-re.md)
- [5] Nous Research Ships Hermes Agent 1.0 to Cut API Costs by 15% — AlphaSignal, 11/12/2026 · [originale](https://alphasignal.ai/news/nous-research-ships-hermes-agent-1-0-to-cut-api-costs-by-15) · [testo](sources/05-nous-research-ships-hermes-agent-1-0-to.md)
- [6] NousResearch/hermes-agent — README — Fonte primaria, data non nota · [originale](https://github.com/NousResearch/hermes-agent) · [testo](sources/06-nousresearch-hermes-agent-readme.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
