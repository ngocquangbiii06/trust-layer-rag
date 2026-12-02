# Legal retrieval (dev) - intfloat/multilingual-e5-large

Chunks: 434. Scored questions: 78 (expect == answer). Intervals are 95% Wilson.

| Mode | metric | @1 | @3 | @5 | @10 |
|---|---|---|---|---|---|
| hybrid pool=5 | dieu | 68/78 (87% [78-93]) | 74/78 (95% [88-98]) | 76/78 (97% [91-99]) | 76/78 (97% [91-99]) |
| hybrid pool=5 | khoan | 60/78 (77% [66-85]) | 70/78 (90% [81-95]) | 75/78 (96% [89-99]) | 75/78 (96% [89-99]) |
| hybrid pool=5 | all | 51/78 (65% [54-75]) | 69/78 (88% [80-94]) | 74/78 (95% [88-98]) | 74/78 (95% [88-98]) |
| hybrid pool=5 | MRR (khoan) | 0.838 | | | |
| hybrid pool=10 | dieu | 65/78 (83% [74-90]) | 73/78 (94% [86-97]) | 75/78 (96% [89-99]) | 77/78 (99% [93-100]) |
| hybrid pool=10 | khoan | 59/78 (76% [65-84]) | 68/78 (87% [78-93]) | 70/78 (90% [81-95]) | 76/78 (97% [91-99]) |
| hybrid pool=10 | all | 50/78 (64% [53-74]) | 67/78 (86% [76-92]) | 70/78 (90% [81-95]) | 76/78 (97% [91-99]) |
| hybrid pool=10 | MRR (khoan) | 0.828 | | | |
| hybrid pool=20 | dieu | 65/78 (83% [74-90]) | 70/78 (90% [81-95]) | 74/78 (95% [88-98]) | 76/78 (97% [91-99]) |
| hybrid pool=20 | khoan | 59/78 (76% [65-84]) | 68/78 (87% [78-93]) | 69/78 (88% [80-94]) | 73/78 (94% [86-97]) |
| hybrid pool=20 | all | 50/78 (64% [53-74]) | 67/78 (86% [76-92]) | 69/78 (88% [80-94]) | 73/78 (94% [86-97]) |
| hybrid pool=20 | MRR (khoan) | 0.817 | | | |

## khoan@5 by question kind

| kind | n | hybrid pool=5 | hybrid pool=10 | hybrid pool=20 |
|---|---|---|---|---|
| amendment | 10 | 10/10 | 9/10 | 9/10 |
| injection | 2 | 2/2 | 2/2 | 2/2 |
| multi_ref | 10 | 10/10 | 10/10 | 10/10 |
| no_diacritics | 8 | 7/8 | 3/8 | 3/8 |
| paraphrase | 21 | 20/21 | 20/21 | 20/21 |
| pii | 4 | 4/4 | 4/4 | 3/4 |
| plain | 23 | 22/23 | 22/23 | 22/23 |

## Questions without the expected clause in the top 5

**hybrid pool=5**
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 4 3', 'L91 28 5', 'L91 4 4']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['V76 18 5', 'L91 26 4', 'V76 20 2']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD094 (plain) wanted [L91 38.3], top 3 ['L91 5 4', 'L91 21 6', 'L91 21 2']: Hộ kinh doanh có phải thực hiện đánh giá tác động xử lý dữ liệu cá nhân không?

**hybrid pool=10**
- LD002 (no_diacritics) wanted [V76 18.2], top 3 ['L91 7 4', 'V76 18 4', 'V76 18 6']: Ho so mo vi dien tu cua nguoi nuoc ngoai can nhung giay to gi?
- LD010 (no_diacritics) wanted [V76 25.5], top 3 ['V76 28 4', 'L91 7 4', 'L91 7 7']: To chuc vi dien tu co duoc cap tin dung cho khach hang khong?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 39 2', 'L91 39 1', 'L91 5 3']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD045 (no_diacritics) wanted [L91 2.2], top 3 ['V76 25 1', 'L91 23 1', 'L91 19 2']: Du lieu ca nhan co ban la gi?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 19 1', 'L91 4 3', 'L91 28 5']: Chu the du lieu ca nhan co nhung quyen gi?
- LD076 (paraphrase) wanted [L91 23.2], top 3 ['V76 18 3', 'V76 18 5', 'L91 26 4']: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì?
- LD083 (no_diacritics) wanted [V76 3.11], top 3 ['L91 7 4', 'V76 25 1', 'L91 7 6']: Ngan hang hop tac la gi?
- LD089 (amendment) wanted [V76 41.1], top 3 ['V76 41 3', 'V76 41 5', 'V76 41 5']: Điều 41 về trách nhiệm phối hợp trong quy trình cấp Giấy phép đã được sửa đổi bởi văn bản nào, hiệu lực từ ngày nào?

**hybrid pool=20**
- LD002 (no_diacritics) wanted [V76 18.2], top 3 ['L91 7 5', 'V76 39 1', 'L91 7 7']: Ho so mo vi dien tu cua nguoi nuoc ngoai can nhung giay to gi?
- LD010 (no_diacritics) wanted [V76 25.5], top 3 ['V76 28 4', 'L91 7 5', 'L91 7 4']: To chuc vi dien tu co duoc cap tin dung cho khach hang khong?
- LD031 (paraphrase) wanted [L91 25.2], top 3 ['L91 39 1', 'L91 39 2', 'L91 22 2']: Nhân viên đã nghỉ việc rồi thì công ty có được tiếp tục giữ hồ sơ thông tin của họ không?
- LD036 (pii) wanted [V76 18.2], top 3 ['V76 18 4', 'V76 18 1', 'V76 20 2']: CCCD của tôi là 079012345678, khi mở ví điện tử tôi cần đưa những giấy tờ gì?
- LD041 (plain) wanted [L91 38.1], top 3 ['L91 39 2', 'L91 39 1', 'L91 5 3']: Luật Bảo vệ dữ liệu cá nhân có hiệu lực thi hành từ ngày nào?
- LD045 (no_diacritics) wanted [L91 2.2], top 3 ['V76 25 1', 'L91 17 2', 'L91 10 1']: Du lieu ca nhan co ban la gi?
- LD066 (no_diacritics) wanted [L91 4.1], top 3 ['L91 19 1', 'L91 10 1', 'V76 25 1']: Chu the du lieu ca nhan co nhung quyen gi?
- LD083 (no_diacritics) wanted [V76 3.11], top 3 ['L91 7 4', 'V76 25 1', 'L91 7 7']: Ngan hang hop tac la gi?
- LD089 (amendment) wanted [V76 41.1], top 3 ['V76 41 3', 'V76 41 5', 'V76 41 5']: Điều 41 về trách nhiệm phối hợp trong quy trình cấp Giấy phép đã được sửa đổi bởi văn bản nào, hiệu lực từ ngày nào?
