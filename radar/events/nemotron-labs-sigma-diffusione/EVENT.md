---
slug: nemotron-labs-sigma-diffusione
title: "NVIDIA rilascia Nemotron-Labs-Sigma e Nemotron-Labs-Image"
weeks: [2026-W49]
model: claude-haiku-5-5
prompt_version: explain-v2
---

# NVIDIA rilascia Nemotron-Labs-Sigma e Nemotron-Labs-Image

> NVIDIA ha rilasciato i pesi di Nemotron-Labs-Image-30B-A3B, un generatore di immagini raster da 30B parametri (3B attivi per step), insieme al tokenizer visivo e al codice di inferenza.

## Cos'è

Nemotron-Labs-Image-30B-A3B è il componente di generazione di immagini raster di Nemotron-Labs-VisualCreation, un framework agentico per creare immagini e artefatti visivi modificabili (pagine web, presentazioni, grafici, figure scientifiche) [1][2]. Genera le immagini un token visivo alla volta [1]. Il modello è inizializzato da Nemotron 3 Nano e include un tokenizer visivo con codebook di 196.560 vettori del reticolo di Leech [2].

## Cosa c'è di nuovo

Rispetto ai generatori precedenti, la novità è l'approccio "Pixel as Code": token visivi discreti per l'aspetto raster e rappresentazioni esplicite (SVG, HTML/CSS, markup di documenti) per struttura e testo modificabili, con un ciclo di rendering e ispezione visiva [2]. Il framework più ampio per le pagine e le slide modificabili, invece, non è ancora rilasciato in attesa di chiarimenti legali [1].

## Come iniziare

- Pesi su Hugging Face: repository nvidia/Nemotron-Labs-Image-30B-A3B [2].
- Caricamento con Transformers: la fonte mostra l'esempio con AutoTokenizer e AutoModelForCausalLM, con trust_remote_code=True e device_map="auto" [2].
- Notebook disponibili su Google Colab e Kaggle [2].
- Non è indicato nelle fonti come usare la generazione di immagini vera e propria con questi caricatori: consulta la model card e il paper citato (2611.31358) [2].
- Per l'esecuzione su infrastruttura gestita, la fonte cita HF Jobs [2].

## Perché può interessarti

Interessa chi lavora su generazione di immagini con modelli autoregressivi di taglia media-grande con parametri attivi ridotti, e chi valuta pipeline in cui immagini e artefatti editabili vengono prodotti e verificati insieme [1][2].

## Limiti e cose da verificare

Le fonti riportano solo i pesi del generatore raster e del tokenizer: il framework completo (pagine, slide, figure) non è ancora disponibile [1]. Le tabelle dei risultati nella fonte sono troncate, quindi non posso citare metriche di confronto con altri modelli. Il codice di inferenza è citato come rilasciato, ma i dettagli di installazione non sono nelle fonti fornite. Le affermazioni sulla qualità restano da verificare nel paper e nella galleria indicata [2].

## Fonti

- [1] NVIDIA Releases Nemotron's 30B Image Generator — TLDR AI, 30/11/2026 · [originale](https://huggingface.co/nvidia/Nemotron-Labs-Image-30B-A3B) · [testo](sources/01-nvidia-releases-nemotron-s-30b-image-gen.md)
- [2] https://huggingface.co/nvidia/Nemotron-Labs-Image-30B-A3B — Fonte primaria, data non nota · [originale](https://huggingface.co/nvidia/Nemotron-Labs-Image-30B-A3B) · [testo](sources/02-https-huggingface-co-nvidia-nemotron-lab.md)

---
_Generato dal Knowledge RAG. Il testo spiega ciò che dicono le fonti: verifica i dettagli (comandi, versioni) nel repository o nella documentazione ufficiale._
