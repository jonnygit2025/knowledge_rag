---
slug: cognition-swe-2-1
title: "Cognition rilascia SWE-2.1 per coding e agenti"
weeks: [2026-W48]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Cognition rilascia SWE-2.1 per coding e agenti

> Cognition ha rilasciato SWE-2.1, un aggiornamento del suo modello per coding e agenti, addestrato con reinforcement learning su Kimi K3, con miglioramenti su benchmark di coding e cybersecurity.

## Cos'è

SWE-2.1 è un modello per coding e agenti, successore di SWE-2. Come il predecessore, è addestrato con puro reinforcement learning su Kimi K3 [2]. Cognition lo descrive come un upgrade orientato all'intelligenza generale e ai workflow a lungo orizzonte, che migliora anche altri domini, in particolare la cybersecurity [2].

## Cosa c'è di nuovo

Secondo la fonte, il punteggio su Terminal-Bench 4.1 è circa raddoppiato rispetto a SWE-2, arrivando a 50.0 [1]. Il modello raggiunge l'80% su ExploitBench e il 27.3% di flag catturate su ExploitGym, con scoring dichiarato per 'Muse Wonder Full' [2]. Sono inoltre annunciate due varianti: SWE-2.1 Cyber, con safeguard meno restrittivi per Devin Security, e SWE-2.1 Ultrafast, che con Cerebras offre lo stesso modello a velocità 10× [2].

## Come iniziare

- Il materiale fornito indica disponibilità in Devin Desktop, Cloud e CLI, con prezzo scontato fino al 30/1 e uso gratuito su Desktop e CLI fino al 8/12 [2].
- Il link di riferimento citato nella fonte è https://devin.ai/desktop [2].
- Le fonti non descrivono comandi di installazione né primi passi tecnici: verifica il post https://cognition.com/blog/swe-2-1 e la documentazione Devin collegata [2].

## Perché può interessarti

Per chi lavora su agenti di coding, i dati su esecuzioni autonome lunghe sono rilevanti: Cognition riporta un miglioramento log-lineare delle prestazioni con l'aumentare del tempo di lavoro dell'agente [2]. Anche la variante Ultrafast è interessante per incidenti o fix urgenti, dove la velocità di inferenza conta [2].

## Limiti e cose da verificare

I punteggi sono dichiarati dal produttore e la metodologia dipende da harness e budget di tempo interni, descritti solo in parte nel testo [2]. Il dato 'circa doppio' su Terminal-Bench proviene da una sintesi secondaria [1]. La parte cyber è a duplice uso: Cognition stessa segnala che il modello ha trovato vulnerabilità nella propria sandbox quattro volte durante il training [2]. SWE-2.1 Cyber è destinato a Devin Security, quindi non è chiaro l'accesso generale [2]. Il testo fornito è troncato, quindi alcuni dettagli di benchmark e prezzi potrebbero mancare o cambiare [2].

## Fonti

- [1] Cognition's SWE-2.1 — TLDR AI, 25/11/2026 · [originale](https://cognition.com/blog/swe-2-1) · [testo](sources/01-cognition-s-swe-2-1.md)
- [2] https://cognition.com/blog/swe-2-1 — Fonte primaria, data non nota · [originale](https://cognition.com/blog/swe-2-1) · [testo](sources/02-https-cognition-com-blog-swe-2-1.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
