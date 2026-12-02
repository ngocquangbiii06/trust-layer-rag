# WP2.5: chọn cấu hình tìm kiếm pháp lý (78 câu, bộ phát triển, khoan@5)

Luật chọn đặt trước khi đo (PLAN, WP2.5): chọn khoan@5 cao nhất; hai cấu hình chênh không quá 2 câu hoặc
McNemar p > 0,1 thì hoà và chọn cái nhanh hơn, nhỏ hơn.

| Cấu hình | khoan@5 | so với cấu hình cao nhất (chỉ A / chỉ B, p) | kích thước thêm | độ trễ |
|---|---|---|---|---|
| e5-large + jina pool 5 (cao nhất; xem ghi chú 1) | 75 | | 3,3 GB | 2,8 s |
| e5-large hybrid, ứng viên 20 mỗi danh sách | 74 | chênh 1 câu: hoà | 2,2 GB | chưa đo được (lượt đo bị nhiễu) |
| e5-large hybrid, mặc định | 73 | chênh 2 câu: hoà | 2,2 GB | 0,08 s |
| BM25 | 70 | 6 / 1, p = 0,125 (chênh 5 câu nhưng p > 0,1): hoà | 0 | dưới 0,01 s |
| mpnet hybrid | 65 | thua rõ | 1 GB | 0,05 s |
| MiniLM hybrid | 63 | thua rõ | 0,22 GB | 0,014 s |

Mọi cấu hình hoà với cấu hình cao nhất đều không phân biệt được trên 78 câu, nên chọn cái nhanh nhất và nhỏ nhất:
**BM25 một mình**. Ghi ở `eval/frozen_config.json`.

Bảng thử bỏ từng phần của BM25 ở `legal_ablation_bm25.md`. Số ứng viên mỗi danh sách trước khi hợp nhất cho e5 hybrid:
20 ứng viên 74/78, mặc định (30) 73/78, 50 ứng viên 71/78; 20 so với mặc định p = 1,0, 50 so với mặc định p = 0,5.
Độ trễ của lượt đo hai pool này không dùng được vì chạy cùng lúc với lượt thử bỏ từng phần.

Ghi chú 1. Ở pool 5, tập 5 đoạn đầu do bước lấy ứng viên (5 đoạn mỗi danh sách, hợp nhất RRF) quyết định hoàn toàn; Jina chỉ đổi thứ tự trong 5 đoạn đó. Số 75 vì vậy là của "e5 hybrid với 5 ứng viên mỗi danh sách", không quy được cho Jina, và có thể đạt được mà không cần 1,1 GB hay 2,8 giây của Jina.
Ghi chú 2. BM25 hoà nhưng chỉ cách ngưỡng một câu: 1 câu chỉ BM25 và 6 câu chỉ Jina cho p = 0,125; nếu là 7 câu thì p = 0,070 và luật sẽ chọn e5 hybrid. Cả 5 câu chỉ e5 hybrid đúng đều không phải nhóm plain, cả 2 câu chỉ BM25 đúng đều là plain.
