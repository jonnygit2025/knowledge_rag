---
slug: google-antigravity-aggiornamenti
title: "Google Antigravity: agenti paralleli, Colab, /teamwork e plugin"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# Google Antigravity: agenti paralleli, Colab, /teamwork e plugin

> Google ha ampliato Antigravity con agenti paralleli, integrazione in Colab, la modalità /teamwork e nuovi plugin: vale la pena dargli un'occhiata.

## Cos'è

Antigravity è lo strumento agentico di Google che, secondo le fonti, sta evolvendo verso una sorta di "super app" capace di competere con le applicazioni desktop di ChatGPT e Claude [6]. Le fonti descrivono anche un'interfaccia "Knowledge Work" pensata per lavoro non di programmazione [7], che però non è approfondita nelle fonti fornite.

## Cosa c'è di nuovo

Secondo AlphaSignal, gli agenti cloud di Antigravity includono ora terminali, Git, browser, oltre 80 plugin, esecuzioni pianificate e orchestrazione di agenti paralleli [5]. L'agente, alimentato da Gemini 4, è integrato direttamente nei notebook Colab per eseguire codice agentico nel browser [3]. La modalità /teamwork abbina agenti paralleli a valutatori proxy veloci: nel caso riportato, ha ottenuto accelerazioni fino a 2,69× su kernel TPU in 9 giorni [4]. In arrivo ci sono anche "Bundles", raccolte curate di plugin per ruoli professionali, e una schermata per creare agenti personalizzati, ancora in sviluppo iniziale [6].

## Come iniziare

- Le fonti non riportano comandi di installazione né passaggi precisi per attivare /teamwork o l'integrazione Colab.
- Punto di partenza suggerito: le pagine ufficiali di Antigravity, linkate nei termini di servizio [7] (https://antigravity.google/terms/ per le condizioni d'uso).
- Per l'annuncio dei modelli, consultare il blog Google citato da [6] sul rilascio di Gemini 4 Neon.
- Per i dettagli su Colab e /teamwork, verificare la documentazione ufficiale di Google, che le fonti non riportano direttamente.

## Perché può interessarti

Le fonti indicano che Antigravity supporta interfacce di terze parti, uso in modalità headless della CLI, agenti personalizzati, server MCP, skill e plugin [7]: utile per integrarlo nei propri flussi di lavoro. La combinazione di agenti paralleli e valutazione rapida è interessante per chi ottimizza codice dove i benchmark richiedono ore [4].

## Limiti e cose da verificare

I dati sulle prestazioni (2,69×) provengono da un singolo riassunto AlphaSignal e non sono verificati con fonti primarie. Le funzioni Bundles e creazione agenti sono in sviluppo e non ancora disponibili. Sul fronte termini, la versione aggiornata limita le sospensioni all'accesso ad Antigravity, senza impatto sull'account Google [7], ma l'uso di credenziali OAuth fuori dal runtime ufficiale resta vietato [7]. Tra le fonti ci sono anche articoli di contesto sul mercato degli agenti personali, che non riguardano direttamente questa novità.

## Fonti

- [1] Google develops Bundles and Agent creation for Antigravity — TLDR AI, 30/11/2026 · [originale](https://www.testingcatalog.com/google-develops-bundles-and-agent-creation-for-antigravity/) · [testo](sources/01-google-develops-bundles-and-agent-creati.md)
- [2] Google updates Antigravity terms to prevent account bans, allow ‘supported interfaces' — TLDR AI, 02/12/2026 · [originale](https://9to5google.com/2026/11/30/google-antigravity-terms-account-bans/) · [testo](sources/02-google-updates-antigravity-terms-to-prev.md)
- [3] Google Brings Antigravity Into Colab so AI Agents Run Your Code — AlphaSignal, 02/12/2026 · [originale](https://alphasignal.ai/news/google-brings-antigravity-into-colab-so-ai-agents-run-your-code) · [testo](sources/03-google-brings-antigravity-into-colab-so.md)
- [4] Google's Antigravity /teamwork Makes TPU Kernels 2.69× Faster in 9 Days — AlphaSignal, 05/12/2026 · [originale](https://alphasignal.ai/news/google-s-antigravity-teamwork-makes-tpu-kernels-2-69-faster-in-9-days) · [testo](sources/04-google-s-antigravity-teamwork-makes-tpu.md)
- [5] Google's Antigravity Gains Parallel AI Agents, Terminal and 80 Plugins — AlphaSignal, 05/12/2026 · [originale](https://alphasignal.ai/news/google-s-antigravity-gains-parallel-ai-agents-terminal-and-80-plugins) · [testo](sources/05-google-s-antigravity-gains-parallel-ai-a.md)
- [6] https://www.testingcatalog.com/google-develops-bundles-and-agent-creation-for-antigravity/ — Fonte primaria, data non nota · [originale](https://www.testingcatalog.com/google-develops-bundles-and-agent-creation-for-antigravity/) · [testo](sources/06-https-www-testingcatalog-com-google-deve.md)
- [7] https://9to5google.com/2026/11/30/google-antigravity-terms-account-bans/ — Fonte primaria, data non nota · [originale](https://9to5google.com/2026/11/30/google-antigravity-terms-account-bans/) · [testo](sources/07-https-9to5google-com-2026-11-30-google-a.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
