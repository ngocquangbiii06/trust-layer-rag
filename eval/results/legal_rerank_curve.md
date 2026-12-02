# WP2.4: bộ xếp hạng lại (e5-large + hybrid, 78 câu, bộ phát triển)

Sinh bởi `python -m scripts.report_rerank`. Xếp hạng lại bằng `jinaai/jina-reranker-v2-base-multilingual` (CC BY-NC 4.0) trên CPU, lấy `pool` ứng viên mỗi danh sách (dense, BM25), hợp nhất RRF, cắt còn `pool` rồi xếp lại và giữ tối đa 10: ở pool 5, tập 5 đoạn do bước lấy ứng viên quyết định hoàn toàn, Jina chỉ đổi thứ tự. Độ trễ đo sau một lần tìm làm nóng, mỗi câu một lần tìm đã gồm nhúng câu hỏi. Khi pool nhỏ hơn 10 thì @10 bị chặn bởi pool.

| cấu hình | khoan@1 | khoan@3 | khoan@5 | MRR | trễ trung vị (ms) | p95 (ms) | so với không xếp lại (p, chỉ A/chỉ B) |
|---|---|---|---|---|---|---|---|
| e5-large hybrid, không xếp lại | 58 | 70 | 73 | 0.826 | 78.4 | 120.0 | |
| + jina, pool 5 | 60 | 70 | 75 | 0.838 | 2783.9 | 7184.0 | 0.500 (0/2) |
| + jina, pool 10 | 59 | 68 | 70 | 0.828 | 9040.7 | 12791.9 | 0.453 (5/2) |
| + jina, pool 20 | 59 | 68 | 69 | 0.817 | 16674.6 | 23170.7 | 0.344 (7/3) |
