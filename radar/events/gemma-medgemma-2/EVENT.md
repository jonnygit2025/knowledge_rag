---
slug: gemma-medgemma-2
title: "Google rilascia MedGemma 2 per l'AI medica su dispositivi"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Google rilascia MedGemma 2 per l'AI medica su dispositivi

> Google ha rilasciato MedGemma 2, una famiglia di modelli medici open che può girare su dispositivi e server, anche offline.

## Cos'è

MedGemma 2 è una famiglia di modelli di AI medica open, costruita su Gemma 4, pensata per applicazioni cliniche [1]. Include un modello MoE da 26B e un modello compatto E4B pensato per app cliniche completamente offline [1][2]. Le fonti lo descrivono come un modello per l'AI medica open, con reasoning e tool calling [2].

## Cosa c'è di nuovo

Rispetto ai modelli precedenti, le fonti evidenziano il supporto a ragionamento, tool calling e comprensione di EHR (cartelle cliniche elettroniche) con contesto lungo [2]. Un titolo riporta un punteggio di 82,3 su benchmark medici, ma le fonti non dettagliano quali benchmark né le condizioni di valutazione [2]. Il modello edge viene indicato come 4B in una fonte e come E4B in un'altra [1][2].

## Come iniziare

- Le fonti non indicano repository, pesi scaricabili, comandi di installazione o API.
- Per iniziare, cercare la documentazione ufficiale di Google sui modelli Gemma/MedGemma, non citata nelle fonti fornite.
- Verificare la licenza d'uso prima di integrare il modello in applicazioni cliniche.

## Perché può interessarti

Un modello medico open eseguibile su dispositivi può interessare chi sviluppa app sanitarie che devono funzionare offline o trattare dati sensibili in locale [1]. Il supporto a EHR e tool calling è rilevante per integrazioni con sistemi clinici [2].

## Limiti e cose da verificare

Le fonti sono brevi notizie aggregate e non riportano paper, model card o benchmark dettagliati. Il punteggio 82,3 non è verificabile dalle fonti fornite. Le specifiche (26B MoE, E4B/4B) sono riportate in modo non uniforme. Non è chiaro se il modello sia adatto a uso clinico reale: serve validazione indipendente e conformità normativa.

## Fonti

- [1] Google Releases MedGemma 2 to Run Medical AI on Phones and Servers — AlphaSignal, 03/12/2026 · [originale](https://alphasignal.ai/news/google-releases-medgemma-2-to-run-medical-ai-on-phones-and-servers) · [testo](sources/01-google-releases-medgemma-2-to-run-medica.md)
- [2] Google Releases MedGemma 2, Scoring 82.3 on Medical Benchmarks — AlphaSignal, 06/12/2026 · [originale](https://alphasignal.ai/model/google-releases-medgemma-2-scoring-82-3-on-medical-benchmarks) · [testo](sources/02-google-releases-medgemma-2-scoring-82-3.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
