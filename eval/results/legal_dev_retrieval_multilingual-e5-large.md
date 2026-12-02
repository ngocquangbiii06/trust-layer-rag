# Legal retrieval (dev) - intfloat/multilingual-e5-large

Chunks: 434. Scored questions: 78 (expect == answer). Intervals are 95% Wilson.

| Mode | metric | @1 | @3 | @5 | @10 |
|---|---|---|---|---|---|
| dense | dieu | 64/78 (82% [72-89]) | 68/78 (87% [78-93]) | 69/78 (88% [80-94]) | 71/78 (91% [83-96]) |
| dense | khoan | 61/78 (78% [68-86]) | 67/78 (86% [76-92]) | 67/78 (86% [76-92]) | 69/78 (88% [80-94]) |
| dense | all | 52/78 (67% [56-76]) | 63/78 (81% [71-88]) | 66/78 (85% [75-91]) | 69/78 (88% [80-94]) |
| dense | MRR (khoan) | 0.821 | | | |
| hybrid | dieu | 61/78 (78% [68-86]) | 73/78 (94% [86-97]) | 76/78 (97% [91-99]) | 78/78 (100% [95-100]) |
| hybrid | khoan | 58/78 (74% [64-83]) | 70/78 (90% [81-95]) | 73/78 (94% [86-97]) | 76/78 (97% [91-99]) |
| hybrid | all | 50/78 (64% [53-74]) | 66/78 (85% [75-91]) | 71/78 (91% [83-96]) | 75/78 (96% [89-99]) |
| hybrid | MRR (khoan) | 0.826 | | | |

## khoan@5 by question kind

| kind | n | dense | hybrid |
|---|---|---|---|
| amendment | 10 | 10/10 | 10/10 |
| injection | 2 | 2/2 | 2/2 |
| multi_ref | 10 | 10/10 | 10/10 |
| no_diacritics | 8 | 0/8 | 7/8 |
| paraphrase | 21 | 20/21 | 19/21 |
| pii | 4 | 4/4 | 4/4 |
| plain | 23 | 21/23 | 21/23 |

## Questions without the expected clause in the top 5

**dense**
- LD002 (no_diacritics) wanted [V76 18.2], top 3 ['L91 7 4', 'V76 26 2', 'L91 7 3']: Ho so mo vi dien tu cua nguoi nuoc ngoai can nhung giay to gi?
- LD010 (no_diacritics) wanted [V76 25.5], top 3 ['L91 7 4', 'L91 7 3', 'L91 7 2']: To chuc vi dien tu co duoc cap tin dung cho khach hang khong?
- LD033 (no_diacritics) wanted [V76 26.1], top 3 ['V76 26 2', 'L91 7 4', 'V76 7 4']: Han muc giao dich toi da qua vi dien tu ca nhan trong mot thang la bao nhieu?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 5 2', 'L91 5 3', 'L91 1 1']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD045 (no_diacritics) wanted [L91 2.2], top 3 ['V76 26 2', 'V76 25 1', 'L91 7 4']: Du lieu ca nhan co ban la gi?
- LD051 (no_diacritics) wanted [L91 14.1], top 3 ['L91 7 4', 'L91 7 3', 'V76 26 2']: Sau khi hoan thanh muc dich xu ly thi du lieu ca nhan co phai xoa khong?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 7 4', 'V76 26 2', 'L91 9 5']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['V76 20 2', 'L91 26 4', 'V76 18 5']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD082 (no_diacritics) wanted [L91 8.3], top 3 ['V76 26 2', 'L91 7 4', 'L91 7 2']: Muc phat toi da khi mua ban du lieu ca nhan la bao nhieu?
- LD083 (no_diacritics) wanted [V76 3.11], top 3 ['V76 26 2', 'V76 25 1', 'L91 7 4']: Ngan hang hop tac la gi?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 21 3', 'L91 21 2', 'L91 21 4']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?

**hybrid**
- LD026 (paraphrase) wanted [L91 10.2], top 3 ['L91 16 4', 'L91 10 1', 'L91 10 4']: Mình muốn thôi không cho công ty dùng thông tin của mình nữa thì phải nộp yêu cầu dưới hình thức nào?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 5 2', 'L91 5 3', 'L91 38 2']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 32 2', 'L91 4 4', 'L91 7 4']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['L91 26 4', 'V76 20 2', 'L91 28 3']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 21 6', 'L91 5 4', 'L91 21 4']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?
