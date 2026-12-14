---
title: "Nine strange things Qwen4 did on one rented GPU"
source: "TLDR AI"
url: "https://siddhantkhare.com/writing/nine-strange-things-qwen4-did"
date: "08/12/2026"
document_id: "504b8f16-bcc4-4da3-9383-084fd0ceed52"
---

# Nine strange things Qwen4 did on one rented GPU

Nine strange things Qwen4 did on one rented GPU

Qwen4 demonstrates inconsistency and counting issues in LLM runs despite using the same input at temperature 0, notably failing to provide consistent summaries or accurate article counts. Sparse attention and block order changes starting from token 2,052 lead to different model responses due to floating-point addition errors affecting expert paths. Despite memory optimizations with quantization, Chinese language outputs show more significant variances, and efforts to fix determinism only partially succeeded, particularly when prefix caching is involved.
Discuss on TLDR →
👨‍💻
