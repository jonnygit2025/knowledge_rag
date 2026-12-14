---
slug: gpt-6-3-astra-lancio
title: "OpenAI presenta GPT-6.3 Astra"
weeks: [2026-W50]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# OpenAI presenta GPT-6.3 Astra

> OpenAI ha presentato GPT-6.3 Astra, il nuovo modello di punta: più forte in coding, design e lavoro professionale, con audio e video nativi e costi per task più bassi.

## Cos'è

GPT-6.3 Astra è il nuovo modello flagship di OpenAI, pensato per i compiti più complessi. Secondo OpenAI migliora coding, design visivo e lavoro professionale, e può elaborare audio e video direttamente come token, senza doverli prima trascrivere o estrarre in fotogrammi [3]. Non sono disponibili dalle fonti dettagli su nome commerciale delle API o modalità di accesso oltre a quanto indicato sopra.

## Cosa c'è di nuovo

Rispetto a GPT-6.2 Astra, OpenAI riporta un uso aumentato di 3x per gli utenti ChatGPT Plus, Pro e Business, e una velocità di servizio più alta del 25% in API per le modalità standard e fast [3]. Sul benchmark Vals AI Code Migration raggiunge l'89,6% [3]. Su Terminal-Bench 4.1 supera Gemini 4 Neon e Claude Fable 5.2 a un decimo del costo per task di Fable [3]. Terze parti riportano: Vals Index con 10 benchmark vinti [4], un modo persistente per task di più giorni [5], e integrazione in Devin di Cognition con costi per task ridotti [6], in GitHub Copilot [7] e in Perplexity [8].

## Come iniziare

Le fonti non descrivono come installare o chiamare il modello via API, né indicano un repository. Per i primi passi consultate la documentazione ufficiale di OpenAI (la pagina di presentazione citata come [3]) e, per l'integrazione con strumenti terzi, le note dei rispettivi prodotti [6][7][8].

## Perché può interessarti

Per uno sviluppatore interessano i risultati dichiarati su coding e migrazione di codice (ad esempio la traduzione di shader da DirectX/Vulkan a Metal [3]) e il caso Mazda, dove un agente ha ottimizzato un componente di crash e la resistenza aerodinamica tramite simulazioni [1].

## Limiti e cose da verificare

Tutti i dati di prestazione e costo sono affermazioni del fornitore o di terzi non verificate indipendentemente dalle fonti. I casi Mazda [1] e cryo-EM [2] riguardano GPT-6.2 Astra o test di laboratorio, non provano il comportamento del modello 6.3 in produzione. Il miglioramento di aerodinamica di Mazda (12,8% sul pannello, 9,3% sulla vettura) è in simulazione e il pannello isolato ha mostrato un aumento di resistenza complessiva a livello veicolo [1]. Le fonti non dicono se i confronti di costo siano a parità di condizioni.

## Fonti

- [1] How Mazda and OpenAI are rethinking automotive design with Astra — OpenAI News, 09/12/2026 · [originale](https://openai.com/index/mazda-openai-automotive-design-astra) · [testo](sources/01-how-mazda-and-openai-are-rethinking-auto.md)
- [2] Reconstructing molecular structures with AI — OpenAI News, 10/12/2026 · [originale](https://openai.com/index/reconstructing-molecular-structures-with-ai) · [testo](sources/02-reconstructing-molecular-structures-with.md)
- [3] Introducing GPT‑6.3 Astra — OpenAI News, 11/12/2026 · [originale](https://openai.com/index/introducing-gpt-6-3-astra) · [testo](sources/03-introducing-gpt6-3-astra.md)
- [4] OpenAI's GPT-6.3 Astra Tops 35 Models With Coding Gains at No Extra Cost — AlphaSignal, 11/12/2026 · [originale](https://alphasignal.ai/news/openai-s-gpt-6-3-astra-tops-35-models-with-coding-gains-at-no-extra-cost) · [testo](sources/04-openai-s-gpt-6-3-astra-tops-35-models-wi.md)
- [5] OpenAI's GPT-6.3 Astra Runs Day-Long Tasks at 11x Lower Cost — AlphaSignal, 11/12/2026 · [originale](https://alphasignal.ai/news/openai-s-gpt-6-3-astra-runs-day-long-tasks-at-11x-lower-cost) · [testo](sources/05-openai-s-gpt-6-3-astra-runs-day-long-tas.md)
- [6] Cognition's GPT-6.3 Astra Cuts Devin's Coding Costs by 52% — AlphaSignal, 11/12/2026 · [originale](https://alphasignal.ai/news/cognition-s-gpt-6-3-astra-cuts-devin-s-coding-costs-by-52) · [testo](sources/06-cognition-s-gpt-6-3-astra-cuts-devin-s-c.md)
- [7] GitHub Ships GPT-6.3 Astra to Copilot, Catching Twice as Many Code Bugs — AlphaSignal, 12/12/2026 · [originale](https://alphasignal.ai/news/github-ships-gpt-6-3-astra-to-copilot-catching-twice-as-many-code-bugs) · [testo](sources/07-github-ships-gpt-6-3-astra-to-copilot-ca.md)
- [8] Perplexity Adds GPT-6.3 Astra, Slashing Research Costs by 75% — AlphaSignal, 12/12/2026 · [originale](https://alphasignal.ai/news/perplexity-adds-gpt-6-3-astra-slashing-research-costs-by-75) · [testo](sources/08-perplexity-adds-gpt-6-3-astra-slashing-r.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
