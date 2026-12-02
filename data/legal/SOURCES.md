# Nguồn và cách làm sạch hai văn bản pháp luật

Bản chụp tại **2026-10-04**. Văn bản có thể đã đổi sau ngày này. Đây là công cụ tra cứu chữ trong
văn bản, không phải tư vấn pháp lý.

## Hai file gốc (`raw/`)

| Mã | Văn bản | File | Dung lượng | sha256 | Nguồn |
|---|---|---|---|---|---|
| L91 | Luật Bảo vệ dữ liệu cá nhân, 91/2025/QH15 | `raw/L91_91-2025-QH15.pdf` | 357.221 byte, 25 trang | `226dd6da66a6eea348e04db0f8c496d884021b730298991c6f6683720a0dfa2e` | Công báo số 971+972 ngày 24-7-2025 (trang 13-37 của số Công báo), congbao.chinhphu.vn. URL tải chính xác không được ghi lại lúc tải. |
| V76 | Thông tư 40/2024/TT-NHNN, văn bản hợp nhất 76/VBHN-NHNN (đã sửa bởi TT 41/2025 và TT 22/2026) | `raw/V76_76-vbhn-nhnn.pdf` | 1.489.025 byte, 62 trang | `0cf5991e9871e876313b719dfa75eb7d1bbfe496ea956849722a7ee79b51b4b6` | https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/76-vbhn-nhnn.signed.pdf (ngày 2026-10-08 yêu cầu HEAD trả `Content-Length: 1489025`, đúng bằng file đã tải) |

vbpl.vn trả 403 cho công cụ tải tự động nên không dùng.

## File sạch và cách đọc

`L91_bao-ve-du-lieu-ca-nhan.md`, `V76_trung-gian-thanh-toan.md`. Phần đầu giữa hai dòng `---` là các
cặp `khoá: giá trị` (mỗi khoá một dòng; `sua_doi_boi` có thể lặp). Ngày lấy từ chính văn bản.

Thân văn bản, mỗi dòng một đoạn:

- `Chương <số La Mã> <TÊN>`, `Mục <số> <TÊN>`, `Điều <số>. <tên điều>`, khoản `<số>. ...`, điểm
  `<chữ>) ...`, tiểu điểm `(i) ...`. Đoạn không có nhãn sau một Điều hay khoản (câu dẫn, đoạn nối) là
  một dòng riêng.
- **Dòng chú thích sửa đổi** (chỉ có ở V76, 49 dòng): `@@ <loại> | <số hiệu văn bản sửa> | <ngày hiệu
  lực ISO> | <vị trí trong văn bản sửa> | <nguyên văn chú thích>`. Loại là `sửa đổi`, `bổ sung`,
  `bãi bỏ` hoặc `ghi chú`. Dòng này thuộc về đoạn **ngay trước nó**: chú thích đặt sau dòng `Điều ...`
  là của cả Điều, sau một khoản là của khoản đó, sau một điểm là của điểm đó. Số hiệu có chỗ bản gốc viết
  `TT- NHNN` (có dấu cách), trường số hiệu đã bỏ dấu cách; nguyên văn chú thích giữ nguyên.
  Điều 52 có hai dòng `ghi chú` (chú thích 50, 51) trích điều khoản hiệu lực của TT 41/2025 và TT 22/2026.
- Điểm, khoản mang chữ `(được bãi bỏ)` là chữ của văn bản hợp nhất và vẫn được giữ, kèm dòng `@@ bãi bỏ`.

## Cách làm sạch (`scripts/pdf_lines.py`, `scripts/ingest_legal.py`)

Thư viện: `pdfminer.six` 20260107. Hai file đều có lớp chữ, không OCR, không dùng model. Chữ lấy từ
PDF rồi gom theo dòng; chỉ bỏ và nối, không sửa câu chữ. Chú thích được nhận ra bằng cỡ chữ: số chú
thích trong thân văn bản là chữ cỡ 9, chú thích cuối trang cỡ 12 (thân văn bản cỡ 14).

Đã bỏ (không đưa vào file sạch):
- Tiêu đề trang ("CÔNG BÁO/Số 971 + 972/Ngày 24-7-2025") và số trang.
- Phần đầu trước "Chương I": quốc hiệu, tiêu ngữ, tên văn bản, các dòng "Căn cứ ...". Các thông tin ngày,
  số hiệu cần thiết đã tách vào phần đầu file. Hai chú thích số 1 và 2 của V76 (trích căn cứ ban hành của
  TT 41/2025 và TT 22/2026) gắn vào đoạn "Căn cứ" nên không có trong file sạch.
- L91: dòng "Luật này được Quốc hội ... thông qua ngày 26 tháng 6 năm 2025", chức danh và tên người ký.
- V76: từ "Phụ lục số 01" trở đi (hai phụ lục biểu mẫu, hướng dẫn lập bảng, khối "xác thực văn bản
  hợp nhất") và chú thích số 52, 53 của hai tiêu đề phụ lục.
- Dấu chú thích (số chỉ số trên) trong thân văn bản; nội dung chú thích còn nguyên ở dòng `@@`.

## Điều cần biết khi dùng

- V76: PDF để trống số văn bản, ngày và tháng trong khối xác thực ("Số: /VBHN-NHNN", "ngày tháng năm
  2026"). Số `76/VBHN-NHNN` lấy từ tên file ở nguồn (`76-vbhn-nhnn`), không từ nội dung PDF; ngày ban hành
  hợp nhất không biết nên trường `ngay_ban_hanh_goc` là ngày ban hành **văn bản gốc** (TT 40/2024). Ngày
  hiệu lực ghi ở đầu file là ngày hiệu lực của văn bản gốc; Điều 52 ghi thêm các mốc riêng (15/8/2024,
  01/10/2024, 01/01/2025, 01/07/2025).
- L91: văn bản chỉ ghi ngày Quốc hội thông qua (26/6/2025), nên trường là `ngay_thong_qua`, không phải
  ngày ban hành. Ngày hiệu lực lấy từ Điều 38.
- V76, Điều 37 khoản 1: văn bản đi từ điểm g) sang i) (không có h)). Đây là chữ của nguồn, đã đối chiếu
  trực tiếp trong PDF (cả hai bản trích đều không có điểm h)), không phải lỗi trích.
- Kết quả đo chất lượng trích chữ: `eval/results/legal_cleaning.md`.
