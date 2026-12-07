---
slug: amazon-project-c2-bug
title: "AWS Project C2 trova 800 bug in progetti open source"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# AWS Project C2 trova 800 bug in progetti open source

> AWS ha presentato Project C2, un approccio che combina LLM e ragionamento automatico per trovare bug rari, con 800+ bug trovati in 22 progetti open source.

## Cos'è

Project Code Confidence (Project C2) combina large language models con automated reasoning per trovare bug difficili da individuare [1][2]. Il ragionamento automatico usa logica matematica per dimostrare o analizzare il comportamento dei sistemi [2].

## Cosa c'è di nuovo

AWS ha testato l'approccio su 22 progetti open source popolari, trovando oltre 800 bug, dalle race condition ai problemi di thread-safety, e ha condiviso le correzioni con i maintainer [1][2]. Il metodo legge codice e documentazione per costruire una comprensione del sistema [2]. Viene inoltre applicato a servizi come Amazon Aurora, DynamoDB ed EBS [2].

## Come iniziare

- Richiesta di accesso: la pagina indicata nella fonte permette di registrarsi, e l'accesso è riservato a un numero limitato di clienti [2].
- Installazione, repository e API: le fonti non descrivono come installare o usare Project C2; consultare la pagina di registrazione e la documentazione AWS citate in [2].

## Perché può interessarti

I bug in codice di gestione errori e sistemi distribuiti sono rari ma possono causare perdita di dati o interruzioni complete; secondo le fonti sono anche i più difficili da trovare con i test tradizionali o con i modelli AI da soli [2].

## Limiti e cose da verificare

Le informazioni provengono dal comunicato di AWS e da un riassunto di terze parti [1][2]: i risultati (800 bug, 22 progetti) non sono verificati indipendentemente dalle fonti fornite. Non è noto il tasso di falsi positivi, i costi, né i dettagli tecnici di implementazione. L'accesso è limitato e il piano di espansione non ha date precise [1][2].

## Fonti

- [1] Project C2: new AWS technique spots the rare bugs the most advanced models miss — TLDR AI, 01/12/2026 · [originale](https://www.aboutamazon.com/news/aws/aws-project-c2-finds-bugs-ai-models-miss) · [testo](sources/01-project-c2-new-aws-technique-spots-the-r.md)
- [2] https://www.aboutamazon.com/news/aws/aws-project-c2-finds-bugs-ai-models-miss — Fonte primaria, data non nota · [originale](https://www.aboutamazon.com/news/aws/aws-project-c2-finds-bugs-ai-models-miss) · [testo](sources/02-https-www-aboutamazon-com-news-aws-aws-p.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
