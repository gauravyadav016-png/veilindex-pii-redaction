<div align="center">

# VeilIndex

**Hide personal details before your documents reach AI search.**

A private document search tool that runs entirely on one laptop, and a benchmark of what redaction really costs a RAG system.

[![Stars](https://img.shields.io/github/stars/gauravyadav016-png/veilindex-pii-redaction?color=2B3A8C)](https://github.com/gauravyadav016-png/veilindex-pii-redaction/stargazers)
![Runs locally](https://img.shields.io/badge/runs-100%25_locally-2B3A8C)
![Python 3.12](https://img.shields.io/badge/Python-3.12-555)
[![MIT licence](https://img.shields.io/badge/licence-MIT-555)](LICENSE)
![Synthetic data only](https://img.shields.io/badge/tested_on-synthetic_data-555)

<img src="images/before-after.png" width="860" alt="A scanned chat on the left with the name, phone, birth date and card number highlighted. On the right, the copy to be indexed has each one replaced by REDACTED, and a leftover order number is flagged in red.">

</div>

RAG systems turn documents into embeddings, and [embeddings can be turned back into text](https://arxiv.org/abs/2310.06816). So VeilIndex removes names, phone numbers, Aadhaar, PAN, card numbers and more **before** anything is embedded, and a person checks the result first.

## Try it

You need Windows and [Python 3.12](https://www.python.org/downloads/).

```powershell
git clone https://github.com/gauravyadav016-png/veilindex-pii-redaction
cd veilindex-pii-redaction
.\run.bat
```

The first run downloads about 2 GB: Python packages, the search model and the trained detector. After that it works offline at `http://localhost:8501`. Choose **Open a sample scan** to see it work without a document of your own.

To clean one file from the command line, without a review:

```powershell
.venv\Scripts\python.exe -m veilindex.cli sanitise letter.pdf
```

Or use the detector in your own Python code, from this folder:

```python
from veilindex.detect import default_detector

text = "Hello, this is Omkar Hegde. Mail omkar@example.com."
for s in default_detector()(text):
    print(s.label, text[s.start:s.end])
```

## Three things I learned building it

### 1. A 95% F1 score hid a detector that misses repeated names

My fine-tuned DistilBERT found 94% of names mentioned once. When the same name appeared four times, it found **10%**. Four *different* names in the same sentences were fine, so repetition was the cause.

<img src="images/repeated-names.png" width="860" alt="Two line charts. For the same person mentioned one to six times, whole-document recall falls from 94 percent to 4 percent, while reading the document twice stays above 95 percent. For different people, both stay above 94 percent.">

Reading each document a second time, sentence by sentence, brought it back to **96%**. If you fine-tune a model for PII, test it on repeated names.

### 2. Smart aliases did not beat plain `[REDACTED]`

Replacing a name with `[Person A]` keeps more meaning than `[REDACTED]`, so it should search better. Over 1,440 questions, it did not.

| Encoder | Change in MRR@10 when aliases replace `[REDACTED]` | 95% interval |
|---|---|---|
| MiniLM | +0.003 | −0.016 to +0.022 |
| BGE small | **−0.054** | −0.071 to −0.036 |

When I gave every alias the same letter, so that nobody could be told apart, BGE's score moved by only 0.001. The encoder was not using the identity at all.

### 3. Hiding names made topic search better

On questions about a subject, BGE scored **0.787** on masked text and **0.650** on the original (MRR@10). Names are noise when you ask about a topic. The price: searching for a named person stops working, which is also the point.

## How well it finds personal details

1,020 synthetic documents, from 182 document types kept out of training.

| Detector | F1 | Sensitive characters left visible |
|---|---|---|
| Regex | 46.6% | 68.32% |
| Presidio | 39.7% | 20.11% |
| Regex + trained spaCy | 93.1% | 1.90% |
| **Regex + trained DistilBERT (VeilIndex)** | **94.1%** | **0.38%** |

**Read this fairly.** Presidio was not trained on these labels and covers seven of the ten categories. On those seven its F1 is 54.1%, against 93.8% for VeilIndex. On Indian forms with unseen layouts, VeilIndex scores 91.5%, and 7.1% of documents still have some leak. That is why a person must approve every document.

## How it works

```mermaid
flowchart LR
  A[PDF, scan or text] --> B[Read<br>OCR if needed]
  B --> C[Find<br>rules + DistilBERT]
  C --> D[You review]
  D --> E[Replace]
  E --> F[(Search)]
  Q[Your question] --> G[Same detector] --> F
  F ~~~ S[" "]:::hide
  classDef hide fill:none,stroke:none
```

- **Local.** OCR, detection, embeddings and search run on your computer. No paid API, no cloud.
- **Nothing kept.** Document text is never written to disk, logged or cached.
- **Your question is cleaned too**, before it is searched.
- **Checked by tests.** Unique fake values are planted in documents, and the tests confirm that they never reach the encoder, the index, the logs or the disk.
- **Built for Indian documents as well:** Aadhaar, PAN, GSTIN, IFSC, UPI and Indian addresses.

| Review | Search |
|---|---|
| ![Review page](images/review.png) | ![Search page](images/search.png) |

## Limits

- Every number comes from **synthetic** data. It does not predict the leak rate on your documents.
- This is not anonymisation. Context can still point to a person, and anything missed by both the detector and the reviewer is indexed.
- On poor photocopies, 28% of values were misread by OCR while its confidence stayed high.
- The default settings were chosen on the same benchmark reported here.

## What is in this repository

The app, its tests (`test.bat`) and the trained detector, which is on the [Releases](https://github.com/gauravyadav016-png/veilindex-pii-redaction/releases) page. The experiment and training scripts are not included, so the tables above cannot be reproduced from here.

Questions, corrections and similar findings are welcome in [Issues](https://github.com/gauravyadav016-png/veilindex-pii-redaction/issues).

If the repeated-names result saves you from shipping a leaky detector, a star helps others find it.

## Licence and credits

The code and trained detector are under the [MIT licence](LICENSE). The detector is a fine-tuned DistilBERT, so the Apache 2.0 licence of its base model and training data also applies to it. The fonts in `static/` use the Open Font License.

[Gretel PII Masking EN v1](https://huggingface.co/datasets/gretelai/gretel-pii-masking-en-v1), [Microsoft Presidio](https://github.com/microsoft/presidio), DistilBERT, all-MiniLM-L6-v2, BGE small, RapidOCR, FAISS, spaCy, Streamlit and the Atkinson Hyperlegible typefaces.

Built by [Gaurav Yadav](https://github.com/gauravyadav016-png), M.Tech Cyber Security, Delhi Technological University.
