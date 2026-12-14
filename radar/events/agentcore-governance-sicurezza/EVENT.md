---
slug: agentcore-governance-sicurezza
title: "Amazon Bedrock AgentCore: policy, governance e autenticazione agenti"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Amazon Bedrock AgentCore: policy, governance e autenticazione agenti

> Amazon Bedrock AgentCore introduce policy con guardrail al gateway, autenticazione unificata verso più backend, pagamenti agentici, governance con passaporti per agenti e insight continui sui fallimenti: vale la pena dare un'occhiata.

## Cos'è

Un insieme di funzionalità di Amazon Bedrock AgentCore per governare agenti AI in produzione. Policy in AgentCore applica guardrail su input e output delle chiamate al gateway, fuori dal codice dell'agente [1]. AgentCore Gateway gestisce l'autenticazione verso più backend con un unico endpoint MCP [2]. AgentCore payments aggiunge checkout agentico con approvazione dell'acquirente [3]. Il caso Hyland/AWS descrive un prototipo di governance con passaporti firmati per versione di agente e doppio checkpoint [4]. Continuous insights raggruppa i fallimenti degli agenti nel tempo [5].

## Cosa c'è di nuovo

Le novità riguardano: guardrail applicati dal gateway senza codice nell'agente, con blocco o soppressione dell'output sopra soglia [1]; tre strategie di autenticazione (OAuth 3LO, 2LO e IAM) su un solo gateway, con verifica della versione MCP 2025-11-25 [2]; pagamenti con payment intent, widget di approvazione ospitato e pre-approvazione (al lancio solo con Stripe) [3]; passaporti per agenti con sospensione e revoca a due checkpoint [4]; insight continui con ID e nome stabili che aggregano i fallimenti tra batch diversi [5].

## Come iniziare

- Guardrail: il repository di esempio citato è sample-native-guardrails-for-bedrock-agentcore; si deploya con CDK (cd infra, npm ci, npx cdk deploy) e si eseguono gli scenari con run_scenarios.py [1].
- Autenticazione: serve un gateway con protocollo MCP 2025-11-25, verificabile con aws bedrock-agentcore-control get-gateway; i dettagli di configurazione sono nel repository GitHub indicato nel post [2].
- Pagamenti e governance: il testo fornito non riporta comandi di installazione; consultare la documentazione AgentCore citata nei post [3][4].
- Insight continui: funzionano in background sulle sessioni valutate con il valutatore Failure Analysis, senza scheduling manuale [5].

## Perché può interessarti

Permettono di applicare sicurezza dei contenuti, autorizzazione e tracciabilità fuori dal codice dell'agente, riducendo la gestione manuale di credenziali e token scaduti [1][2]. La governance con passaporti e checkpoint offre un modello di approvazione e revoca verificabile [4]. Gli insight continui rendono confrontabili i fallimenti tra release [5].

## Limiti e cose da verificare

Le guardrail in policy non sono supportate in tutte le Regioni AWS: va verificata la disponibilità nella guida per sviluppatori [1]. Il pre-approved purchase al lancio funziona solo con Stripe [3]. Nel caso Hyland si tratta di un prototipo testato su 11 criteri propri, non di un prodotto in produzione [4]. Per i comandi di installazione di payments e governance il testo fornito non indica passaggi: non è stato verificato come installarli. Le affermazioni sui benefici sono riportate dai post AWS e da citazioni di clienti, non verificate indipendentemente.

## Fonti

- [1] Enforce content safety with guardrails with Policy in Amazon Bedrock AgentCore — AWS Machine Learning, 07/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/enforce-content-safety-with-guardrails-with-policy-in-amazon-bedrock-agentcore/) · [testo](sources/01-enforce-content-safety-with-guardrails-w.md)
- [2] Unify multi-service authentication for AI agents with AgentCore Gateway — AWS Machine Learning, 07/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/unify-multi-service-authentication-for-ai-agents-with-agentcore-gateway/) · [testo](sources/02-unify-multi-service-authentication-for-a.md)
- [3] Enable safe agentic payments through your agent with AgentCore payments — AWS Machine Learning, 09/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/enable-safe-agentic-payments-through-your-agent-with-agentcore-payments/) · [testo](sources/03-enable-safe-agentic-payments-through-you.md)
- [4] From approval to enforcement: How Hyland and AWS built AI agent governance with AgentCore — AWS Machine Learning, 10/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/from-approval-to-enforcement-how-hyland-and-aws-built-ai-agent-governance-with-agentcore/) · [testo](sources/04-from-approval-to-enforcement-how-hyland.md)
- [5] Track agent failures with continuous insights in Amazon Bedrock AgentCore — AWS Machine Learning, 10/12/2026 · [originale](https://aws.amazon.com/blogs/machine-learning/track-agent-failures-with-continuous-insights-in-amazon-bedrock-agentcore/) · [testo](sources/05-track-agent-failures-with-continuous-ins.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
