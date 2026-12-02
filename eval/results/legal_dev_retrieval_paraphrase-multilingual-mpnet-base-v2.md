# Legal retrieval (dev) - sentence-transformers/paraphrase-multilingual-mpnet-base-v2

Chunks: 434. Scored questions: 78 (expect == answer). Intervals are 95% Wilson.

| Mode | metric | @1 | @3 | @5 | @10 |
|---|---|---|---|---|---|
| dense | dieu | 46/78 (59% [48-69]) | 56/78 (72% [61-81]) | 64/78 (82% [72-89]) | 67/78 (86% [76-92]) |
| dense | khoan | 37/78 (47% [37-58]) | 49/78 (63% [52-73]) | 57/78 (73% [62-82]) | 61/78 (78% [68-86]) |
| dense | all | 30/78 (38% [28-50]) | 44/78 (56% [45-67]) | 53/78 (68% [57-77]) | 57/78 (73% [62-82]) |
| dense | MRR (khoan) | 0.576 | | | |
| hybrid | dieu | 58/78 (74% [64-83]) | 68/78 (87% [78-93]) | 70/78 (90% [81-95]) | 77/78 (99% [93-100]) |
| hybrid | khoan | 50/78 (64% [53-74]) | 62/78 (79% [69-87]) | 65/78 (83% [74-90]) | 71/78 (91% [83-96]) |
| hybrid | all | 41/78 (53% [42-63]) | 57/78 (73% [62-82]) | 61/78 (78% [68-86]) | 69/78 (88% [80-94]) |
| hybrid | MRR (khoan) | 0.728 | | | |

## khoan@5 by question kind

| kind | n | dense | hybrid |
|---|---|---|---|
| amendment | 10 | 8/10 | 9/10 |
| injection | 2 | 2/2 | 2/2 |
| multi_ref | 10 | 10/10 | 10/10 |
| no_diacritics | 8 | 1/8 | 6/8 |
| paraphrase | 21 | 14/21 | 16/21 |
| pii | 4 | 3/4 | 3/4 |
| plain | 23 | 19/23 | 19/23 |

## Questions without the expected clause in the top 5

**dense**
- LD010 (no_diacritics) wanted [V76 25.5], top 3 ['V76 7 1', 'V76 7 2', 'V76 7 4']: To chuc vi dien tu co duoc cap tin dung cho khach hang khong?
- LD019 (amendment) wanted [V76 9.5a], top 3 ['V76 27 3', 'V76 25 5', 'V76 27 2']: Quy định tổ chức phải rà soát để khách hàng chỉ dùng nguồn tiền từ tài khoản thanh toán, thẻ, ví khi thanh toán trên ứng dụng (khoản 5a Điều 9) được thêm vào bằng văn bản nào, từ ngày nào?
- LD022 (paraphrase) wanted [L91 31.3], top 3 ['V76 22 2', 'V76 37 1', 'V76 22 2']: Ứng dụng trên điện thoại lấy vị trí của người dùng thì có nghĩa vụ gì với người dùng?
- LD026 (paraphrase) wanted [L91 10.2], top 3 ['L91 28 5', 'L91 16 5', 'L91 10 3']: Mình muốn thôi không cho công ty dùng thông tin của mình nữa thì phải nộp yêu cầu dưới hình thức nào?
- LD029 (paraphrase) wanted [V76 18.2], top 3 ['V76 21 1', 'V76 21 4', 'V76 25 1']: Con tôi còn nhỏ chưa có thẻ căn cước thì dùng giấy tờ nào để làm thủ tục mở ví?
- LD033 (no_diacritics) wanted [V76 26.1], top 3 ['V76 7 1', 'V76 7 2', 'V76 7 4']: Han muc giao dich toi da qua vi dien tu ca nhan trong mot thang la bao nhieu?
- LD036 (pii) wanted [V76 18.2], top 3 ['V76 21 4', 'V76 20 2', 'V76 21 1']: CCCD của tôi là 079012345678, khi mở ví điện tử tôi cần đưa những giấy tờ gì?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 5 2', 'L91 5 3', 'L91 8 7']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD044 (plain) wanted [L91 19.1], top 3 ['L91 32 3', 'L91 30 5', 'L91 30 1']: Trường hợp nào được xử lý dữ liệu cá nhân mà không cần sự đồng ý để bảo vệ tính mạng của chủ thể dữ liệu?
- LD045 (no_diacritics) wanted [L91 2.2], top 3 ['L91 7 7', 'L91 7 2', 'L91 7 3']: Du lieu ca nhan co ban la gi?
- LD049 (paraphrase) wanted [V76 37.1], top 3 ['V76 37 3', 'V76 27 3', 'V76 17 2']: Tiền bị chuyển nhầm vào tài khoản của một người dùng ứng dụng thì bên cung cấp ứng dụng có trách nhiệm gì?
- LD051 (no_diacritics) wanted [L91 14.1], top 3 ['V76 3 8', 'L91 2 5', 'V76 43 2']: Sau khi hoan thanh muc dich xu ly thi du lieu ca nhan co phai xoa khong?
- LD058 (paraphrase) wanted [V76 21.2], top 3 ['V76 17 1', 'V76 25 6', 'V76 21 4']: Người nước ngoài đang ở nước ngoài muốn mở ví thì công ty ví xác minh danh tính họ bằng cách nào?
- LD062 (plain) wanted [V76 39.2], top 3 ['V76 27 3', 'V76 27 1', 'V76 27 2']: Ngân hàng hợp tác có được cho phép thấu chi trên tài khoản đảm bảo thanh toán của ví điện tử không?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['V76 7 4', 'V76 7 2', 'V76 7 1']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['V76 18 3', 'L91 16 3', 'L91 16 5']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD079 (paraphrase) wanted [V76 28.3], top 3 ['V76 27 3', 'V76 25 1', 'V76 25 5']: Thẻ căn cước của tôi hết hạn rồi thì còn dùng ứng dụng để chuyển tiền được không?
- LD082 (no_diacritics) wanted [L91 8.3], top 3 ['V76 25 1', 'V76 26 2', 'L91 2 5']: Muc phat toi da khi mua ban du lieu ca nhan la bao nhieu?
- LD083 (no_diacritics) wanted [V76 3.11], top 3 ['V76 3 8', 'L91 2 5', 'L91 20 3']: Ngan hang hop tac la gi?
- LD093 (amendment) wanted [V76 26.3], top 3 ['V76 1', 'V76 26 2', 'V76 52 5']: Hạn mức riêng cho các giao dịch thanh toán như điện, nước, học phí (khoản 3 Điều 26) được sửa bởi văn bản nào và từ ngày nào?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 21 3', 'L91 21 5', 'L91 21 4']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?

**hybrid**
- LD026 (paraphrase) wanted [L91 10.2], top 3 ['L91 10 1', 'L91 16 4', 'L91 28 3']: Mình muốn thôi không cho công ty dùng thông tin của mình nữa thì phải nộp yêu cầu dưới hình thức nào?
- LD029 (paraphrase) wanted [V76 18.2], top 3 ['V76 21 1', 'V76 21 4', 'V76 21 5']: Con tôi còn nhỏ chưa có thẻ căn cước thì dùng giấy tờ nào để làm thủ tục mở ví?
- LD031 (paraphrase) wanted [L91 25.2], top 3 ['L91 39 1', 'V76 45 2', 'V76 41 1']: Nhân viên đã nghỉ việc rồi thì công ty có được tiếp tục giữ hồ sơ thông tin của họ không?
- LD036 (pii) wanted [V76 18.2], top 3 ['V76 20 2', 'V76 18 5', 'V76 21 1']: CCCD của tôi là 079012345678, khi mở ví điện tử tôi cần đưa những giấy tờ gì?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 5 2', 'L91 5 3', 'L91 8 1']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD044 (plain) wanted [L91 19.1], top 3 ['L91 15 2', 'L91 32 3', 'L91 29 5']: Trường hợp nào được xử lý dữ liệu cá nhân mà không cần sự đồng ý để bảo vệ tính mạng của chủ thể dữ liệu?
- LD045 (no_diacritics) wanted [L91 2.2], top 3 ['L91 10 1', 'L91 14 5', 'L91 14 6']: Du lieu ca nhan co ban la gi?
- LD058 (paraphrase) wanted [V76 21.2], top 3 ['V76 25 6', 'V76 20 1', 'V76 18 2']: Người nước ngoài đang ở nước ngoài muốn mở ví thì công ty ví xác minh danh tính họ bằng cách nào?
- LD062 (plain) wanted [V76 39.2], top 3 ['V76 27 3', 'V76 27 1', 'V76 27 2']: Ngân hàng hợp tác có được cho phép thấu chi trên tài khoản đảm bảo thanh toán của ví điện tử không?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 4 4', 'V76 7 4', 'L91 28 5']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['V76 20 2', 'L91 26 4', 'L91 28 3']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD093 (amendment) wanted [V76 26.3], top 3 ['V76 26 2', 'V76 11 2', 'V76 11 2']: Hạn mức riêng cho các giao dịch thanh toán như điện, nước, học phí (khoản 3 Điều 26) được sửa bởi văn bản nào và từ ngày nào?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 21 4', 'L91 21 5', 'L91 21 7']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?
