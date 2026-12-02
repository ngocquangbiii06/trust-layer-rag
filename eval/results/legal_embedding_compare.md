# WP2.3: so ba embedding (78 câu, bộ phát triển, khoan@5)

Sinh bởi `python scripts/report_embeddings.py` từ `eval/results/runs/`. Thời gian lập chỉ mục là nạp model và nhúng 434 đoạn trên CPU; độ trễ là một lần tìm (nhúng câu hỏi, tìm, hợp nhất).

| Embedding | lập chỉ mục (giây) | dense khoan@5 | hybrid khoan@5 | trễ trung vị hybrid (ms) | p95 (ms) |
|---|---|---|---|---|---|
| MiniLM-L12 (0,22 GB) | 10.1 | 50/78 | 63/78 | 13.7 | 19.9 |
| mpnet-base (1 GB) | 85.5 | 57/78 | 65/78 | 45.55 | 128.2 |
| e5-large (2,2 GB) | 408.7 | 67/78 | 73/78 | 78.4 | 120.0 |

BM25 (không embedding): khoan@5 70/78.

## So cặp theo McNemar chính xác (khoan@5)

| A | B | cả hai đúng | chỉ A | chỉ B | cả hai sai | p |
|---|---|---|---|---|---|---|
| hybrid paraphrase-multilingual-MiniLM-L12-v2 | hybrid multilingual-e5-large | 63 | 0 | 10 | 5 | 0.0020 |
| hybrid paraphrase-multilingual-mpnet-base-v2 | hybrid multilingual-e5-large | 65 | 0 | 8 | 5 | 0.0078 |
| hybrid paraphrase-multilingual-MiniLM-L12-v2 | hybrid paraphrase-multilingual-mpnet-base-v2 | 59 | 4 | 6 | 9 | 0.7539 |
| BM25 | hybrid multilingual-e5-large | 68 | 2 | 5 | 3 | 0.4531 |
| dense paraphrase-multilingual-MiniLM-L12-v2 | dense multilingual-e5-large | 49 | 1 | 18 | 10 | 0.0001 |
| dense paraphrase-multilingual-mpnet-base-v2 | dense multilingual-e5-large | 56 | 1 | 11 | 10 | 0.0063 |
