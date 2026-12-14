---
slug: claude-managed-agents-bedrock
title: "Claude Managed Agents per Amazon Bedrock in preview"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Claude Managed Agents per Amazon Bedrock in preview

> Claude Managed Agents for Amazon Bedrock è in preview: AWS gestisce il loop degli agenti e lo stato delle sessioni, mentre noi definiamo cosa fa l'agente e quali tool usa.

## Cos'è

È un servizio gestito su AWS che esegue il loop di un agente basato su Claude: chiamata al modello, esecuzione dei tool, conservazione della conversazione e streaming dei progressi [1]. Il servizio è descritto come preview, annunciata il 1 dicembre [1].

## Cosa c'è di nuovo

Il servizio dà un'API compatibile con la Claude API ma firmata con le credenziali AWS invece di una API key [1]. Ha quattro elementi: Agent, Environment, Session ed Events; l'esecuzione dei tool avviene in un tool runner che si connette in uscita al servizio, senza porte aperte [1]. Il ruolo IAM dell'agente deve avere il tag ManagedAgentsExecutionRole=enabled [1].

## Come iniziare

- Il testo fornito è troncato prima della sezione di setup, quindi non posso indicare comandi di installazione né i passi esatti.
- Il post riporta che l'autore illustra la configurazione del primo agente, ma i passi non sono nel materiale disponibile [1].
- Per i dettagli consultare il post AWS Machine Learning citato come fonte [1] e la documentazione di Amazon Bedrock AgentCore a cui il post rimanda [1].

## Perché può interessarti

Chi sviluppa agenti spesso riscrive lo stesso codice di loop, sandbox e gestione sessione; il servizio sposta questo strato su AWS, lasciando al team logica e tool [1]. Controlli IAM, PrivateLink e fatturazione sull'account AWS esistente sono un vantaggio per chi già opera su AWS [1].

## Limiti e cose da verificare

È in preview, quindi soggetta a cambiamenti [1]. Sessione e memoria restano archiviate da AWS finché non vengono cancellate, aspetto da valutare per la privacy [1]. Il ruolo di sessione non può essere cambiato dopo la creazione [1]. Le prestazioni, i costi e i limiti reali non sono nel materiale fornito e non sono verificati.

## Fonti

- [1] Introducing Claude Managed Agents for Amazon Bedrock (preview) — AWS Machine Learning, 11/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/introducing-claude-managed-agents-for-amazon-bedrock-preview/) · [testo](sources/01-introducing-claude-managed-agents-for-am.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
