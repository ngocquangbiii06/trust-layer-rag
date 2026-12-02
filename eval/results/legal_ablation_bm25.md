# WP2.5: thử bỏ từng phần của BM25 (78 câu, bộ phát triển)

Sinh bởi `python -m eval.ablation_bm25`. So với BM25 đầy đủ (A).

| bỏ | khoan@1 | khoan@5 | khoan@10 | chỉ A | chỉ B | p |
|---|---|---|---|---|---|---|
| full | 61 | 70 | 72 | 0 | 0 | 1.000 |
| no_bigram | 51 | 66 | 73 | 5 | 1 | 0.219 |
| no_folding | 52 | 63 | 68 | 7 | 0 | 0.016 |
| k1_0_b_0 | 49 | 66 | 70 | 5 | 1 | 0.219 |
| text_only | 54 | 64 | 67 | 6 | 0 | 0.031 |
