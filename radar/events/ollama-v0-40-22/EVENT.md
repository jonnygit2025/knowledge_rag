---
slug: ollama-v0-40-22
title: "Rilascio Ollama v0.40.22"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Rilascio Ollama v0.40.22

> Ollama v0.40.22 introduce il paging delle conversazioni MLX su disco, il supporto a DeepSeek V4.1 Flash su Apple e una correzione alle risposte con tool call su /v1/responses.

## Cos'è

Ollama è un runtime per eseguire modelli linguistici in locale. Le fonti descrivono la release v0.40.22, pubblicata come versione finale il 2026-12-11, dopo una release candidate v0.40.22-rc1 del 2026-12-08 [1][2].

## Cosa c'è di nuovo

Il runtime MLX ora sposta su disco le conversazioni inattive e le ripristina al ritorno, partendo dall'ultimo checkpoint; le conversazioni non usate scadono dopo 24 ore e usano al massimo il 10% del filesystem, mantenendo almeno il 5% di disco libero [2]. Aggiunto il supporto locale a deepseek-v4.1-flash su hardware Apple, con finestra di contesto da un milione di token e almeno 300 GB di VRAM [2]. Su /v1/responses il testo dell'assistente viene ora mantenuto anche nei turni con tool call, e lo streaming e le risposte non in streaming risultano coerenti [1]. Altre novità: stop sequence rispettate nei modelli MLX, interruzione segnalata negli SDK Go quando lo stream termina prima di done, supporto B300 (sm103) nella build CUDA per Windows [2].

## Come iniziare

- Modello DeepSeek: `ollama run deepseek-v4.1-flash` [2]
- Configurazione del paging (dimensione, scadenza, percorso o disattivazione): vedere la FAQ citata nelle note di rilascio [2]
- Codice sorgente e release: https://github.com/ollama/ollama/releases/tag/v0.40.22 [2]
- Fix /v1/responses: https://github.com/ollama/ollama/releases/tag/v0.40.22-rc1 [1]
- Le fonti non riportano comandi di installazione specifici per la versione.

## Perché può interessarti

Per chi lavora con chat lunghe in locale, il ripristino dal checkpoint evita di riprocessare il prompt dopo scaricamento del modello o riavvio [2]. Per chi integra client OpenAI-compatibili, la correzione su /v1/responses elimina la perdita di testo nei turni con tool call [1].

## Limiti e cose da verificare

DeepSeek V4.1 Flash richiede almeno 300 GB di VRAM, con 512G Mac Studio raccomandato, quindi è impraticabile su hardware comune [2]. La versione v0.40.22-rc1 riguarda la correzione di /v1/responses, non l'intera release finale [1]. Le fonti non dettagliano la procedura di installazione. Non ho verificato prestazioni, benchmark o il comportamento reale del paging al di fuori delle note di rilascio.

## Fonti

- [1] v0.40.22 — Release: Ollama, 08/12/2026 · [originale](https://github.com/ollama/ollama/releases/tag/v0.40.22-rc1) · [testo](sources/01-v0-40-22.md)
- [2] v0.40.22 — Release: Ollama, 11/12/2026 · [originale](https://github.com/ollama/ollama/releases/tag/v0.40.22) · [testo](sources/02-v0-40-22.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
