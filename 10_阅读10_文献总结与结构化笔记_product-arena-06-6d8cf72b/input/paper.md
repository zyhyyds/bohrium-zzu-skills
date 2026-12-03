# Scaling Laws for Sparse Retrieval

## Abstract
We study sparse retrieval at scale and report a 12.5% nDCG gain over BM25 on three benchmarks.

## 1 Introduction
Retrieval quality degrades as corpora grow. However, prior work has not isolated the effect of
vocabulary size. We propose a sparse-dense hybrid that keeps latency under 40 ms per query.

## 2 Method
We combine BM25 scores with a 768-dimensional dense encoder. The mixing weight is tuned on a
held-out set of 5,000 queries. All experiments run on 8 A100 GPUs for 3 days.

## 3 Results
Our method reaches nDCG@10 of 0.482 versus 0.428 for BM25, a 12.5% relative improvement.
Table 1: Retrieval quality across three datasets. Latency stays below 40 ms.

## 4 Limitations
We only evaluate English corpora and do not test multilingual transfer.

## References
[1] Robertson, S. (2009). The Probabilistic Relevance Framework. Foundations and Trends in IR.
[2] Karpukhin, V. et al. (2020). Dense Passage Retrieval for Open-Domain QA. EMNLP.
