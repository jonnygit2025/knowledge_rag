---
slug: agenti-accesso-sicurezza-ricerca
title: "Sicurezza degli agenti: prompt injection e attacchi offuscati"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Sicurezza degli agenti: prompt injection e attacchi offuscati

> Un paper recente mostra che le prompt injection offuscate, come l'immagine avversariale Dolos, sono quasi ugualmente efficaci ma molto più difficili da analizzare per i difensori: vale la pena guardarle per la sicurezza degli agenti.

## Cos'è

Lo studio descrive il passaggio della promptware verso l'offuscamento, sul modello di quanto avvenuto con il malware. Gli autori costruiscono Dolos, un'immagine avversariale che contiene una prompt injection offuscata rivolta a un modello aperto: appare innocua finché non compare una frase trigger scelta dall'attaccante, e allora l'agente può essere indotto a compiere azioni dannose come l'esfiltrazione di dati [1].

## Cosa c'è di nuovo

Rispetto agli attacchi precedenti, Dolos è altrettanto efficace ma molto più difficile da decifrare: un difensore che possiede l'immagine e sa che è malevola recupera il payload solo nel 6% dei casi, contro il 77-81% degli attacchi noti. Se il modello bersaglio è sconosciuto, il difensore non fa meglio del caso nell'identificarlo tra sette candidati nella maggior parte dei casi [1].

## Come iniziare

- Le fonti fornite non indicano repository, codice o procedure di installazione di Dolos, quindi non posso descrivere come riprodurlo.
- Per il paper: la fonte cita l'URL https://tldr.takara.ai/p/2612.11588 come riassunto; il testo completo andrebbe cercato nella pubblicazione originale indicata da Hugging Face Daily Papers [1].
- Per IntentFence: la fonte è solo un'anteprima di un articolo Medium, senza dettagli tecnici [2].

## Perché può interessarti

Il risultato suggerisce che i filtri basati su testo leggibile non bastano: i difensori avranno bisogno di metodi più forti di interpretabilità e introspezione dei modelli, come indicano gli autori [1]. Per chi sviluppa agenti con accesso a dati o strumenti, è un segnale da considerare nella progettazione.

## Limiti e cose da verificare

Il paper riporta risultati sperimentali su specifici modelli aperti e non dice quanto generalizzino a sistemi commerciali. L'affermazione del 6% contro il 77-81% dipende dal setup del test descritto nella fonte, non verificato qui [1]. Su IntentFence la fonte non contiene contenuti verificabili: il titolo non basta a trarre conclusioni [2].

## Fonti

- [1] Obfuscation as the Next Stage of Prompt Injections — Hugging Face Daily Papers, 07/12/2026 · [originale](https://tldr.takara.ai/p/2612.11588) · [testo](sources/01-obfuscation-as-the-next-stage-of-prompt.md)
- [2] IntentFence: Rethinking Security for Autonomous AI Agents — Medium — Artificial Intelligence, 10/12/2026 · [originale](https://medium.com/@mdbaasim06/intentfence-rethinking-security-for-autonomous-ai-agents-0a880eef7f6c) · [testo](sources/02-intentfence-rethinking-security-for-auto.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
