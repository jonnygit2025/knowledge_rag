---
slug: gpt-6-cyber-mozilla
title: "Mozilla trova 146 bug in Firefox con GPT-6 Cyber"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Mozilla trova 146 bug in Firefox con GPT-6 Cyber

> Mozilla ha usato un flusso agentico basato su GPT-6 Cyber per trovare 146 bug in Firefox in circa tre settimane, 17 dei quali ad alta gravità.

## Cos'è

Un workflow agentico costruito da Mozilla attorno a GPT-6 Cyber: un agente per ogni target analizza il codice Firefox, formula ipotesi di vulnerabilità e le testa con gli strumenti di fuzzing già in uso al team di sicurezza, producendo test case riproducibili e patch suggerite [1]. Un wrapper Python sottile sopra il Codex SDK gestisce l'orchestrazione [1].

## Cosa c'è di nuovo

Il flusso prevede due controlli: un test deterministico (ad esempio un test case che fa crashare Firefox) e un secondo agente che verifica la validità del finding, inclusa l'eventuale alterazione del codice per provocare il crash, e ne valuta la gravità secondo il threat model di Mozilla [1]. Le varianti di bug noti (variant scan) hanno prodotto la maggior parte dei bug trovati a settembre [1].

## Come iniziare

- Le fonti non descrivono un prodotto pubblico installabile né comandi di installazione: non sono indicati repository, versioni o passi di setup.
- Per i dettagli tecnici consultare l'articolo originale citato [1] e la documentazione di Mozilla che la fonte menziona (documentazione tecnica e threat model), non riportati nel testo fornito.

## Perché può interessarti

Mostra un modo concreto di integrare modelli AI in una pipeline di sicurezza con verifica deterministica e revisione umana: Mozilla riporta circa 8 volte più bug trovati e corretti rispetto al 2025 [1], e un tasso di falsi positivi molto basso grazie ai due gate [1].

## Limiti e cose da verificare

Le affermazioni provengono da un unico articolo di un cliente OpenAI, quindi sono riportate dal fornitore del modello e non verificate indipendentemente. Non è specificato il costo, la disponibilità di GPT-6 Cyber né la quota di bug effettivamente rilasciata nelle versioni pubbliche. Il riferimento a Pwn2Own e l'assenza di compromissioni da parte dei concorrenti sono un'affermazione riportata da Grinstead, non verificata [1].

## Fonti

- [1] How Mozilla used GPT-6 Cyber to find 146 Firefox bugs — OpenAI News, 11/12/2026 · [originale](https://openai.com/business/customer-stories/mozilla-firefox-security) · [testo](sources/01-how-mozilla-used-gpt-6-cyber-to-find-146.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
