---
slug: ollama-v0-40-22
title: "Rilascio Ollama v0.40.22"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Rilascio Ollama v0.40.22

> Ollama v0.40.22 introduce il paging automatico delle conversazioni inattive su disco per il runtime MLX, con supporto a DeepSeek V4.1 Flash su Apple.

## Cos'è

Ollama è un runtime per eseguire modelli linguistici in locale. La release v0.40.22 è pubblicata su GitHub con la nota di rilascio ufficiale [1].

## Cosa c'è di nuovo

Le conversazioni inattive vengono salvate su disco e ripristinate al ritorno, ripartendo dall'ultimo checkpoint invece di rielaborare il prompt; scadono dopo 24 ore e usano al massimo il 10% del filesystem, lasciando almeno il 5% libero [1]. Aggiunto il supporto locale a deepseek-v4.1-flash su hardware Apple, modello mixture-of-experts multimodale con finestra di contesto da un milione di token e almeno 300 GB di VRAM [1]. Altre novità: stop sequence rispettate nei modelli MLX, segnalazione delle streaming interrotte nel SDK Go e nell'app desktop, supporto B300 (sm103) nel build Windows CUDA [1].

## Come iniziare

- Release e note complete: https://github.com/ollama/ollama/releases/tag/v0.40.22 [1]
- Esempio per DeepSeek: `ollama run deepseek-v4.1-flash` [1]
- Per dimensione, scadenza, posizione del paging o per disattivarlo, le fonti rimandano alla FAQ del progetto, che non è riportata qui [1].

## Perché può interessarti

Per chi lavora con chat lunghe in locale, il paging evita di ricalcolare il prompt dopo un unload o un riavvio [1]. Il supporto a modelli molto grandi su Mac con molta memoria unificata può interessare chi sperimenta modelli di frontiera in locale [1].

## Limiti e cose da verificare

Il requisito di 300 GB di VRAM (consigliato un Mac Studio da 512 GB) rende il modello impraticabile per la maggior parte dei sistemi [1]. Le fonti non dicono quanto sia il guadagno prestazionale del paging né come si configuri la FAQ: va verificato sulla documentazione e sulla release. Il nome 'Inkling 2 Mini' e 'Qwen4' citati nelle note non sono verificati da altre fonti qui disponibili [1].

## Fonti

- [1] v0.40.22 — Release: Ollama, 11/12/2026 · [originale](https://github.com/ollama/ollama/releases/tag/v0.40.22) · [testo](sources/01-v0-40-22.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
