# Legal retrieval (dev) - intfloat/multilingual-e5-large

Chunks: 434. Scored questions: 78 (expect == answer). Intervals are 95% Wilson.

| Mode | metric | @1 | @3 | @5 | @10 |
|---|---|---|---|---|---|
| hybrid pool=20 | dieu | 63/78 (81% [71-88]) | 74/78 (95% [88-98]) | 76/78 (97% [91-99]) | 77/78 (99% [93-100]) |
| hybrid pool=20 | khoan | 59/78 (76% [65-84]) | 72/78 (92% [84-96]) | 74/78 (95% [88-98]) | 76/78 (97% [91-99]) |
| hybrid pool=20 | all | 51/78 (65% [54-75]) | 68/78 (87% [78-93]) | 72/78 (92% [84-96]) | 75/78 (96% [89-99]) |
| hybrid pool=20 | MRR (khoan) | 0.840 | | | |
| hybrid pool=50 | dieu | 60/78 (77% [66-85]) | 71/78 (91% [83-96]) | 75/78 (96% [89-99]) | 78/78 (100% [95-100]) |
| hybrid pool=50 | khoan | 57/78 (73% [62-82]) | 67/78 (86% [76-92]) | 71/78 (91% [83-96]) | 76/78 (97% [91-99]) |
| hybrid pool=50 | all | 49/78 (63% [52-73]) | 63/78 (81% [71-88]) | 69/78 (88% [80-94]) | 76/78 (97% [91-99]) |
| hybrid pool=50 | MRR (khoan) | 0.804 | | | |

## khoan@5 by question kind

| kind | n | hybrid pool=20 | hybrid pool=50 |
|---|---|---|---|
| amendment | 10 | 10/10 | 10/10 |
| injection | 2 | 2/2 | 2/2 |
| multi_ref | 10 | 10/10 | 10/10 |
| no_diacritics | 8 | 7/8 | 5/8 |
| paraphrase | 21 | 20/21 | 19/21 |
| pii | 4 | 4/4 | 4/4 |
| plain | 23 | 21/23 | 21/23 |

## Questions without the expected clause in the top 5

**hybrid pool=20**
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 5 2', 'L91 5 3', 'L91 38 2']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 4 4', 'L91 7 4', 'L91 28 5']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['L91 26 4', 'V76 20 2', 'L91 28 3']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 21 6', 'L91 5 4', 'L91 21 4']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?

**hybrid pool=50**
- LD026 (paraphrase) wanted [L91 10.2], top 3 ['L91 16 4', 'L91 10 1', 'L91 10 4']: Mình muốn thôi không cho công ty dùng thông tin của mình nữa thì phải nộp yêu cầu dưới hình thức nào?
- LD033 (no_diacritics) wanted [V76 26.1], top 3 ['V76 26 2', 'V76 26 3', 'V76 26 4']: Han muc giao dich toi da qua vi dien tu ca nhan trong mot thang la bao nhieu?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 5 2', 'L91 5 3', 'L91 38 2']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD051 (no_diacritics) wanted [L91 14.1], top 3 ['L91 32 3', 'L91 5 4', 'L91 3 2']: Sau khi hoan thanh muc dich xu ly thi du lieu ca nhan co phai xoa khong?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 9 5', 'L91 4 4', 'L91 32 2']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['L91 26 4', 'V76 20 2', 'L91 28 3']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 21 6', 'L91 5 4', 'L91 21 4']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?
