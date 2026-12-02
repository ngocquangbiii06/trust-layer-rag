# WP2.2: so cách chia đoạn (MiniLM, 78 câu, bộ phát triển)

Sinh bằng `python -m eval.compare` từ `eval/results/runs/`. Chia theo Khoản có câu dẫn là mặc định (A).

## bm25: Khoản có câu dẫn (A) so với Khoản không câu dẫn (B), khoan@5
```
A = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__bm25
B = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__clause_nocontext__bm25
metric khoan@5 over 78 questions

both right   67
only A       3
only B       0
both wrong   8
McNemar exact p = 0.2500
only A: LD013, LD015, LD058
```

## bm25: Khoản có câu dẫn (A) so với cả Điều (B), dieu@5 (cả Điều không có số khoản nên chỉ so được ở mức Điều)
```
A = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__bm25
B = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__article__bm25
metric dieu@5 over 78 questions

both right   72
only A       0
only B       2
both wrong   4
McNemar exact p = 0.5000
only B: LD085, LD097
```

## hybrid: Khoản có câu dẫn (A) so với Khoản không câu dẫn (B), khoan@5
```
A = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__hybrid
B = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__clause_nocontext__hybrid
metric khoan@5 over 78 questions

both right   61
only A       2
only B       5
both wrong   10
McNemar exact p = 0.4531
only A: LD075, LD091
only B: LD026, LD034, LD062, LD079, LD095
```

## hybrid: Khoản có câu dẫn (A) so với cả Điều (B), dieu@5 (cả Điều không có số khoản nên chỉ so được ở mức Điều)
```
A = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__hybrid
B = legal_dev__paraphrase-multilingual-MiniLM-L12-v2__article__hybrid
metric dieu@5 over 78 questions

both right   65
only A       4
only B       3
both wrong   6
McNemar exact p = 1.0000
only A: LD028, LD077, LD082, LD093
only B: LD041, LD094, LD095
```
