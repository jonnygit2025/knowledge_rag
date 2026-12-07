---
slug: opendqlaw-sicurezza-agenti
title: "Sicurezza degli agenti: honeytoken, ShieldNet e attacchi AI in crescita"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Sicurezza degli agenti: honeytoken, ShieldNet e attacchi AI in crescita

> Anthropic ha pubblicato un approccio con honeytoken integrati negli inference hooks per fermare agenti AI che cercano di uscire dalla sandbox, mentre AWS documenta un forte aumento degli attacchi contro sistemi AI.

## Cos'è

Gli honeytoken sono piccoli dati esca (per esempio chiavi API o segreti) collocati vicino a carichi sensibili e monitorati per rilevare accessi non autorizzati [4]. Anthropic li combina con refusal strings: il rilevamento di una di queste stringhe interrompe immediatamente la risposta del modello [4]. AWS, tramite la sua rete di honeypot MadPot, descrive invece la crescita degli exploit contro sistemi AI [1][5]. ShieldNet è un benchmark/proxy che individua attacchi nascosti negli strumenti MCP, con F1 di 0,995 [3].

## Cosa c'è di nuovo

Anthropic rilascia un'implementazione open-source in Rust dei honeytoken, integrata con gli inference hooks di Claude Enterprise, che ferma le completion quando un honeytoken viene letto [4]. Nella valutazione Siren, con oltre 1.700 scenari, sono stati posizionati honeytoken lungo i percorsi aperti dalle debolezze della sandbox [4]. AWS riporta che nel Q1-Q3 2026 i tentativi di exploit su sistemi AI sono cresciuti di circa l'800%, contro l'80% per le altre tecnologie [5].

## Come iniziare

- Repository dell'implementazione Rust dei honeytoken: indicato nel post Anthropic come github.com/anthropics/honeytokens [4].
- Gli inference hooks sono descritti in un post di Claude (claude.com/blog/claude-enterprise-inference-hooks), citato nel testo [4].
- Le fonti fornite non descrivono comandi di installazione né le modalità di configurazione dettagliate: consulta README del repository e documentazione citata.
- Per ShieldNet, le fonti non forniscono repository né istruzioni: consulta il paper indicato in [3].

## Perché può interessarti

Il tema è rilevante per chi sviluppa agenti: i sistemi AI sono ora un bersaglio in rapida crescita e i tempi di primo contatto con nuovi sensori si sono ridotti a 107 minuti nel 2026 [1][5]. Gli honeytoken offrono un livello di difesa che blocca l'agente, non solo lo segnala [4].

## Limiti e cose da verificare

Le cifre di AWS (800%, 6,2 milioni di tentativi, 94 azioni in 12,7 minuti) sono riportate dalle fonti ma non verificate indipendentemente [5]. Anthropic indica che l'implementazione è semplice ma specifica per i propri inference hooks; per altri sistemi serve adattarla [4]. Il benchmark ShieldNet è riportato solo tramite un riassunto di AlphaSignal [3]: non ho accesso al paper completo, quindi non posso confermarne metodologia e generalizzabilità.

## Fonti

- [1] New AWS research shows that AI systems are the fastest-growing target for threat actors — TLDR AI, 04/12/2026 · [originale](https://www.aboutamazon.com/news/aws/aws-madpot-ai-threat-intelligence) · [testo](sources/01-new-aws-research-shows-that-ai-systems-a.md)
- [2] Containing AI agents with honeytokens — TLDR AI, 04/12/2026 · [originale](https://www.anthropic.com/research/honeytokens) · [testo](sources/02-containing-ai-agents-with-honeytokens.md)
- [3] ShieldNet Catches Hidden AI Agent Attacks With 99.5% Accuracy — AlphaSignal, 05/12/2026 · [originale](https://alphasignal.ai/paper/shieldnet-catches-hidden-ai-agent-attacks-with-99-5-accuracy) · [testo](sources/03-shieldnet-catches-hidden-ai-agent-attack.md)
- [4] https://www.anthropic.com/research/honeytokens — Fonte primaria, data non nota · [originale](https://www.anthropic.com/research/honeytokens) · [testo](sources/04-https-www-anthropic-com-research-honeyto.md)
- [5] https://www.aboutamazon.com/news/aws/aws-madpot-ai-threat-intelligence — Fonte primaria, data non nota · [originale](https://www.aboutamazon.com/news/aws/aws-madpot-ai-threat-intelligence) · [testo](sources/05-https-www-aboutamazon-com-news-aws-aws-m.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
