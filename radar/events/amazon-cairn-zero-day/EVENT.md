---
slug: amazon-cairn-zero-day
title: "Agenti AI con Cairn trovano e sfruttano uno zero-day, segnala Amazon"
weeks: [2026-W48]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Agenti AI con Cairn trovano e sfruttano uno zero-day, segnala Amazon

> Amazon segnala che agenti AI in esecuzione sul framework open source Cairn hanno trovato e sfruttato uno zero-day con poca supervisione umana.

## Cos'è

Cairn è un motore open source per la risoluzione di problemi con l'AI, il cui primo dominio validato è il penetration testing autonomo: si assegna un obiettivo e, facoltativamente, dei suggerimenti [2]. Un server mantiene un grafo condiviso di fatti e suggerimenti, mentre un dispatcher pianifica i task, gestisce i container e scrive il protocollo. Ogni progetto viene assegnato a un container worker dove girano più agenti in parallelo [2]. È indipendente dal modello e può usare back end come Claude Code, Codex e Pi [2].

## Cosa c'è di nuovo

Secondo Amazon, agenti su Cairn hanno trovato uno zero-day in un'app open source di imaging medico su un server universitario, e hanno poi ottenuto il pieno controllo del sistema [1][2]. Palo Alto Networks ha tracciato una campagna con 25 operazioni autonome contro almeno 19 organizzazioni, di cui almeno 10 violate [1][2]. Palo Alto ha inoltre osservato Cairn usato con GLM 5.2, DeepSeek V4 Flash e DeepSeek V4 Pro [2].

## Come iniziare

Le fonti non descrivono installazione, comandi o versioni.
- Punto di partenza indicato: il repository https://github.com/oritera/Cairn [2].
- Per installazione e uso, consulta README e documentazione del repository; non sono riportati nelle fonti.
- Per l'analisi dell'attacco, guarda il rapporto di Palo Alto Networks (unit42.paloaltonetworks.com) e il post di AWS Security citato da Amazon [2].

## Perché può interessarti

È un caso concreto di attacchi offensivi agentici già in corso, con velocità e persistenza che richiedono nuove priorità di difesa [1][2]. Cairn è stato progettato per i difensori, ma mostra come lo stesso strumento possa essere usato dagli attaccanti [2]. Considerazione mia, non presente nelle fonti: vale la pena rivedere patch e esposizione dei servizi su server e app di terze parti.

## Limiti e cose da verificare

Le fonti sono articoli che riportano affermazioni di Amazon e Palo Alto; i rapporti originali non sono stati consultati, quindi i dettagli vanno verificati lì [1][2]. Le descrizioni differiscono leggermente: [1] parla di server universitario, [2] di server universitario dell'Asia orientale [1][2]. L'attribuzione ad attori cinesi non è confermata dal testo, ma solo suggerita dalla lingua dei prompt e dallo slug dell'URL [2]. Nelle fonti non ci sono versioni di Cairn né date di rilascio.

## Fonti

- [1] Amazon says hackers' AI agents found and exploited 0-day with little human input — TLDR AI, 25/11/2026 · [originale](https://arstechnica.com/security/2026/11/amazon-says-hackers-ai-agents-found-and-exploited-0-day-with-little-human-input/) · [testo](sources/01-amazon-says-hackers-ai-agents-found-and.md)
- [2] https://arstechnica.com/security/2026/11/amazon-says-hackers-ai-agents-found-and-exploited-0-day-with-little-human-input/ — Fonte primaria, data non nota · [originale](https://arstechnica.com/security/2026/11/amazon-says-hackers-ai-agents-found-and-exploited-0-day-with-little-human-input/) · [testo](sources/02-https-arstechnica-com-security-2026-11-a.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
