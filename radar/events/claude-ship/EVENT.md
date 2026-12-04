---
slug: claude-ship
title: "Anthropic presenta Claude Ship per rendere pronte al merge le pull request"
weeks: [2026-W48]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Anthropic presenta Claude Ship per rendere pronte al merge le pull request

> Anthropic ha presentato Claude Ship, un insieme di agenti che aiutano a portare le pull request GitHub pronte al merge, tra revisione, correzioni e controllo delle approvazioni.

## Cos'è

Claude Ship include tre agenti. Code Review cerca problemi come errori di logica, vulnerabilità di sicurezza ed edge case rotti, e pubblica commenti inline ordinati per gravità [2]. PR Steward lavora su feedback di revisione e check falliti e pubblica commit con le correzioni [1][2]. Claude Approvals verifica la PR rispetto a una policy scritta dal team in un file del repository e segnala chi deve ancora approvare [2].

## Cosa c'è di nuovo

La novità è il coordinamento: i tre agenti accompagnano la PR attraverso revisione, correzioni e decisione di approvazione, senza gestire ogni passaggio a mano [2]. Code Review è generalmente disponibile, mentre PR Steward e Claude Approvals sono in public beta [2]. Il comando /ship, da eseguire in Claude Code sulle proprie PR, permette di ottenere revisione e correzioni in locale [2].

## Come iniziare

- Requisiti: piani Team o Enterprise; per le impostazioni serve il ruolo Owner, in Organization settings > Claude Ship [2].
- Attivazione: un agente alla volta, in un solo repository, in quest'ordine: Code Review, poi PR Steward (inizialmente in modalità Manual, @claude steward), poi Claude Approvals (inizialmente in observe mode) [2].
- In locale: su una tua PR esegui /ship in Claude Code [2].
- Dettagli: le fonti non descrivono comandi di installazione né come scrivere il file di policy. Consulta le pagine della documentazione citate, ad esempio /docs/en/code-review-setup, /docs/en/pr-steward-setup e /docs/en/approvals-setup su code.claude.com [2].

## Perché può interessarti

Il ciclo revisione, correzione e approvazione di molte PR è lento e ripetitivo. Qui gli agenti svolgono i passaggi ripetitivi, mentre il merge resta governato dalle impostazioni del team e dalle regole di branch [2]. Code Review legge la modifica insieme al codice circostante, quindi può trovare problemi che un diff isolato non mostra [2].

## Limiti e cose da verificare

Claude Ship usa l'AI e può non individuare bug o vulnerabilità: la revisione umana resta necessaria [2]. PR Steward è progettato per non approvare né fare merge; per imporre approvazioni serve la branch protection [2]. Claude Approvals blocca un merge solo se lo rendi check obbligatorio in GitHub, e di norma non in observe mode [2]. Ogni agente è a consumo tramite usage credits, separati dal piano, e l'observe mode è fatturata [2]. Non è disponibile con Zero Data Retention, configurazione HIPAA o chiavi gestite dal cliente [2]. Un file .claude/approvals.yml sul branch di default ferma di norma le review automatiche, salvo regole che includono il classifier [2]. I crediti promozionali riguardano solo alcuni Enterprise [2]. Non ho trovato nelle fonti versioni, date di rilascio precise o un repository open source da cui partire: non verificato [1][2].

## Fonti

- [1] Claude Ship — TLDR AI, 24/11/2026 · [originale](https://code.claude.com/docs/en/claude-ship) · [testo](sources/01-claude-ship.md)
- [2] https://code.claude.com/docs/en/claude-ship — Fonte primaria, data non nota · [originale](https://code.claude.com/docs/en/claude-ship) · [testo](sources/02-https-code-claude-com-docs-en-claude-shi.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
