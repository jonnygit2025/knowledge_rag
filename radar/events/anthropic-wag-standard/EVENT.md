---
slug: anthropic-wag-standard
title: "Standard WAG per l'identità degli agenti"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Standard WAG per l'identità degli agenti

> Ciao, ti segnalo WAG (Workload Authorization Grant), uno standard aperto basato su OAuth che dà a ogni agente AI una propria credenziale a breve durata, al posto delle chiavi API condivise.

## Cos'è

WAG è uno standard aperto, costruito su OAuth, che permette agli agenti di accedere a strumenti e sistemi con un'identità tracciabile e accesso limitato (scoped) [2][3]. Il dato chiave: l'agente presenta la propria credenziale a un authorization server del sistema, che verifica la provenienza da una piattaforma fidata e restituisce un access token [3]. È proposto come draft IETF e co-firmato da Anthropic, Defakto, Okta, OpenAI e Ping Identity [3].

## Cosa c'è di nuovo

Rispetto alle chiavi API condivise o agli account di servizio, WAG lega ogni richiesta a un singolo agente: si sa quale agente chiama, gli si concedono solo i permessi necessari e lo si può revocare senza toccare gli altri [3]. Supportato in beta in Claude Tag e Claude Managed Agents, e già adottato da Datadog e PostHog nei rispettivi server MCP [2][3].

## Come iniziare

- Claude Tag (beta pubblica): documentazione amministratori sull'accesso federato e sull'authorization server [3].
- Claude Managed Agents (beta privata, hosted e self-hosted): richiesta di accesso tramite il modulo indicato nella fonte [3].
- Se sviluppi un server MCP: guida 'accept workload authorization grants' e l'estensione del protocollo nel repository ext-auth di MCP [3].
- Per adottarlo in una piattaforma: leggere la specifica IETF e seguire il repository GitHub del draft [3].
- Le fonti non riportano comandi di installazione o esempi di codice: vanno verificati nella documentazione citata [3].

## Perché può interessarti

Se gestisci agenti in azienda, il problema di chiavi condivise, permessi eccessivi e revoca difficile è concreto, e WAG propone un modello standard su OAuth, uno standard già diffuso [3]. Per chi sviluppa server MCP, supportare WAG significa fidarsi del provider di identità invece di ogni piattaforma singolarmente [3].

## Limiti e cose da verificare

Le fonti descrivono WAG come beta e in parte privata, quindi non ancora generalmente disponibile [2][3]. Okta sta ancora costruendo il supporto, quindi non è ancora disponibile [3]. Il fatto che sia 'uno standard aperto' è affermato dalle fonti ma è un draft IETF, non uno standard approvato [3]. I riferimenti alle cifre di adozione (es. CVS Health) provengono da comunicazioni del fornitore e non sono verificate indipendentemente [3]. La fonte [1] è un aggregatore e non aggiunge dettagli oltre la fonte primaria [1][3].

## Fonti

- [1] Anthropic's WAG Gives Every Background AI Agent its Own Secure Identity — AlphaSignal, 08/12/2026 · [originale](https://alphasignal.ai/news/anthropic-s-wag-gives-every-background-ai-agent-its-own-secure-identity) · [testo](sources/01-anthropic-s-wag-gives-every-background-a.md)
- [2] Workload Authorization Grant: an open standard for secure agent access — TLDR AI, 09/12/2026 · [originale](https://claude.com/resources/articles/workload-authorization-grant) · [testo](sources/02-workload-authorization-grant-an-open-sta.md)
- [3] https://claude.com/resources/articles/workload-authorization-grant — Fonte primaria, data non nota · [originale](https://claude.com/resources/articles/workload-authorization-grant) · [testo](sources/03-https-claude-com-resources-articles-work.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
