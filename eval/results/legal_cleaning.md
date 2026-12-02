# Kiểm tra trích chữ hai văn bản pháp luật (WP1.1)

Sinh bởi `scripts/check_legal_text.py`. Tập âm tiết quen: âm tiết xuất hiện ít nhất 3 lần trong 12 tài liệu Ví Mây và hai bản pdfminer.

| Văn bản | Cách trích | Số từ | Âm tiết lạ (tỷ lệ) | Mảnh không phải âm tiết | Cặp bị tách (a+b quen) |
|---|---|---|---|---|---|
| L91 | pypdf mặc định | 12199 | 600 (4.92%) | 65 | 295 |
| L91 | pypdf layout | 11878 | 110 (0.93%) | 0 | 2 |
| L91 | pdfminer.six (văn bản thô) | 11876 | 106 (0.89%) | 0 | 0 |
| L91 | file .md sau làm sạch | 11681 | 101 (0.86%) | 0 | 0 |
| V76 | pypdf mặc định | 31169 | 390 (1.25%) | 41 | 160 |
| V76 | pypdf layout | 31008 | 136 (0.44%) | 2 | 1 |
| V76 | pdfminer.six (văn bản thô) | 31007 | 134 (0.43%) | 1 | 2 |
| V76 | file .md sau làm sạch | 28925 | 94 (0.32%) | 0 | 0 |

Ghi chú: "âm tiết lạ" theo đúng định nghĩa của PLAN đếm cả âm tiết thật nhưng hiếm (xuất hiện dưới 3 lần trong văn bản ngắn), nên không tới được 0,5% ngay cả với bản trích hoàn hảo. Hai cột bên phải mới đo đúng lỗi chèn dấu cách: mảnh không phải âm tiết (đã loại chữ viết tắt trong danh sách trắng) và cặp liền nhau ghép lại thành âm tiết quen.

## Âm tiết hiếm nhất và mảnh còn lại trong file .md

- L91: hiếm [('sống', 2), ('nghiêm', 2), ('tôn', 2), ('trọng', 2), ('chiếm', 2), ('đoạt', 2), ('hậu', 2), ('kề', 2)]; mảnh []
- V76: hiếm [('cuối', 2), ('thấu', 2), ('vướng', 2), ('thiếu', 2), ('vốn', 2), ('so', 2), ('sổ', 2), ('tuyên', 2)]; mảnh []

## Độ phủ độc lập (dòng đã đọc so với `pdfminer.extract_text`, bỏ khoảng trắng)

| Văn bản | Ký tự pdfminer thô | Ký tự lệch hai chiều | Lệch nhiều nhất |
|---|---|---|---|
| L91 | 41375 | 0 | [] |
| V76 | 112296 | 0 | [] |
