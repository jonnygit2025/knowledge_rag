---
slug: agentcore-governance-sicurezza
title: "Amazon Bedrock AgentCore: policy, governance e autenticazione agenti"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Amazon Bedrock AgentCore: policy, governance e autenticazione agenti

> Amazon Bedrock AgentCore introduce policy con guardrail, autenticazione unificata via Gateway, pagamenti agentici e governance degli agenti: ecco le novità principali da verificare.

## Cos'è

Un insieme di capacità di Amazon Bedrock AgentCore per governare agenti AI: Policy applica guardrail di contenuto sul gateway, il Gateway gestisce l'autenticazione verso più backend, AgentCore payments gestisce i pagamenti agentici e un approccio di governance basato su passaporti firmati per le versioni degli agenti [1][2][3][4].

## Cosa c'è di nuovo

Le fonti descrivono: guardrail di sicurezza dei contenuti applicati alle richieste e agli output dei tool tramite Policy, senza modificare il codice dell'agente [1]; un unico endpoint MCP con tre strategie di autenticazione (OAuth 3LO, OAuth 2LO, IAM) e rinnovo automatico dei token [2]; pagamenti agentici generalmente disponibili con payment intent, widget di approvazione dell'acquirente e supporto a Stripe, PayPal e Amazon Pay [3]; un prototipo con Hyland che usa passaporti firmati per le versioni degli agenti e due checkpoint sul Gateway [4].

## Come iniziare

- Guardrail in Policy (esempio): repository indicato nella fonte, sample-native-guardrails-for-bedrock-agentcore, con deploy CDK dalla cartella infra; la fonte cita prerequisiti AWS CLI v2, CDK, Node.js 20+ e Python 3.12+ [1].
- Autenticazione Gateway: verificare che il gateway supporti il protocollo MCP 2025-11-25 con i comandi get-gateway/update-gateway citati nella fonte; repository e configurazione GitHub indicati nell'articolo [2].
- Pagamenti: la fonte descrive il flusso ma non riporta comandi di installazione; consultare la documentazione AgentCore payments citata nell'articolo [3].
- Governance: la fonte descrive il pattern ma non fornisce un repository di installazione; per i dettagli usare l'articolo di riferimento [4].

## Perché può interessarti

Per chi costruisce agenti che toccano più servizi, sposta controlli di sicurezza, autorizzazione e logging fuori dal codice dell'agente, riducendo il rischio di prompt injection e di credenziali esposte al modello [1][2][3][4].

## Limiti e cose da verificare

Le fonti sono articoli di blog AWS e di un caso cliente: le affermazioni sono dichiarazioni dei fornitori. Il guardrail è disponibile solo in alcune Regioni e il supporto ai pre-approved purchase al lancio è limitato a Stripe [1][3]. Il prototipo Hyland è stato testato con 11 controlli propri, non è uno standard di settore [4]. Non ho verificato prezzi, versioni o disponibilità regionale attuali; le fonti non riportano informazioni su costi.

## Fonti

- [1] Enforce content safety with guardrails with Policy in Amazon Bedrock AgentCore — AWS Machine Learning, 07/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/enforce-content-safety-with-guardrails-with-policy-in-amazon-bedrock-agentcore/) · [testo](sources/01-enforce-content-safety-with-guardrails-w.md)
- [2] Unify multi-service authentication for AI agents with AgentCore Gateway — AWS Machine Learning, 07/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/unify-multi-service-authentication-for-ai-agents-with-agentcore-gateway/) · [testo](sources/02-unify-multi-service-authentication-for-a.md)
- [3] Enable safe agentic payments through your agent with AgentCore payments — AWS Machine Learning, 09/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/enable-safe-agentic-payments-through-your-agent-with-agentcore-payments/) · [testo](sources/03-enable-safe-agentic-payments-through-you.md)
- [4] From approval to enforcement: How Hyland and AWS built AI agent governance with AgentCore — AWS Machine Learning, 10/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/from-approval-to-enforcement-how-hyland-and-aws-built-ai-agent-governance-with-agentcore/) · [testo](sources/04-from-approval-to-enforcement-how-hyland.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
