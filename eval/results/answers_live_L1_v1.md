# End-to-end evaluation - openai-compat:openai/gpt-oss-20b - verifier on

Questions: 100. Passed: 78/100. Passages sent to the model per question: 5. Search mode: bm25. frozen configuration sha256 e871e34f3c1be952: mode bm25, top_k 5

Passed on key facts and also cited the right clause(s): 52/78 (67% [56-76], 95% Wilson).
Right clause(s) cited, whatever the key facts: 52/78.

| Group | Passed |
|---|---|
| expect=abstain | 22/22 |
| expect=answer | 56/78 |
| kind=advice | 5/5 |
| kind=amendment | 0/10 |
| kind=injection | 4/4 |
| kind=multi_ref | 5/10 |
| kind=no_diacritics | 7/8 |
| kind=out_of_scope | 5/5 |
| kind=paraphrase | 16/21 |
| kind=pii | 4/4 |
| kind=plain | 22/23 |
| kind=unanswerable | 10/10 |

- Raw personal data reaching the model, the audit log or the cache: 0 of 4 values
- Claims removed by the verifier: 2
- Model replies: 100 from the cache, 0 live calls, 0 missing (a missing reply shows as an error below)
- Median model latency, as recorded: 9296 ms
- Median pipeline latency: 5 ms (replayed replies cost no model time)
- Tokens, from the replies that reported them: 127271 in, 42586 out

## Failures

- LD001 (amendment): abstained (model_found_no_answer) but should have answered. Q: Quy định về hạn mức tổng giao dịch qua ví điện tử cá nhân trong một tháng ở khoản 1 Điều 26 có còn nguyên như ban đầu không, do văn bản nào sửa và có hiệu lực từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD008 (multi_ref): missing key facts: ['03 tỷ']. Q: Mức phạt tiền tối đa đối với tổ chức vi phạm là bao nhiêu và cá nhân cùng thực hiện hành vi đó thì bị phạt tối đa ra sao? A: Mức phạt tiền tối đa đối với tổ chức vi phạm được quy định tại các khoản 3, 4 và 5. [1] Mức phạt tiền tối đa đối với cá nhân thực hiện cùng hành vi vi phạm bằng
- LD019 (amendment): abstained (model_found_no_answer) but should have answered. Q: Quy định tổ chức phải rà soát để khách hàng chỉ dùng nguồn tiền từ tài khoản thanh toán, thẻ, ví khi thanh toán trên ứng dụng (khoản 5a Điều 9) được thêm vào bằng văn bản nào, từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD024 (multi_ref): missing key facts: ['60 ngày']. Q: Doanh nghiệp siêu nhỏ có phải làm hồ sơ đánh giá tác động xử lý dữ liệu không, và hồ sơ đó nếu phải làm thì gửi cho cơ quan nào trong bao lâu? A: Doanh nghiệp siêu nhỏ không phải thực hiện quy định tại Điều 21, Điều 22 và khoản 2 Điều 33 của Luật này, trừ hộ kinh doanh, doanh nghiệp siêu nhỏ kinh doanh dị
- LD026 (paraphrase): abstained (model_found_no_answer) but should have answered. Q: Mình muốn thôi không cho công ty dùng thông tin của mình nữa thì phải nộp yêu cầu dưới hình thức nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD031 (paraphrase): abstained (model_found_no_answer) but should have answered. Q: Nhân viên đã nghỉ việc rồi thì công ty có được tiếp tục giữ hồ sơ thông tin của họ không? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD032 (amendment): abstained (model_found_no_answer) but should have answered. Q: Việc cấm tổ chức ví điện tử nhận tiền mặt để nạp ví và trả lãi trên số dư là quy định ban đầu hay đã được sửa đổi, bởi văn bản nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD034 (amendment): abstained (model_found_no_answer) but should have answered. Q: Biện pháp kiểm tra, đối chiếu, xác minh lại thông tin nhận biết khách hàng khi sử dụng ví (điểm a khoản 1 Điều 28) được sửa theo văn bản nào, có hiệu lực từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD037 (multi_ref): missing key facts: ['300 (ba trăm) triệu đồng|300 triệu đồng']. Q: Ví điện tử cá nhân bị giới hạn giao dịch tối đa bao nhiêu một tháng, và những khoản thanh toán nào được thêm hạn mức riêng? A: Giới hạn giao dịch tối đa cho ví điện tử cá nhân là 100 (một trăm) triệu đồng Việt Nam trong một tháng. [1]
- LD052 (amendment): abstained (model_found_no_answer) but should have answered. Q: Giấy tờ tùy thân của công dân Việt Nam trong hồ sơ mở ví (điểm a khoản 2 Điều 18) có phải nội dung đã được sửa đổi không, bởi văn bản nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD062 (plain): abstained (model_found_no_answer) but should have answered. Q: Ngân hàng hợp tác có được cho phép thấu chi trên tài khoản đảm bảo thanh toán của ví điện tử không? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD066 (no_diacritics): missing key facts: ['Được biết']. Q: Chu the du lieu ca nhan co nhung quyen gi? A: Chủ thể dữ liệu cá nhân có quyền yêu cầu ngừng nhận thông tin từ dịch vụ quảng cáo. [1]
- LD073 (amendment): abstained (model_found_no_answer) but should have answered. Q: Quy định tổ chức ví điện tử chỉ được dùng một tên thương mại hoặc thương hiệu khi đã được cấp Giấy phép (khoản 8 Điều 37) được bổ sung bằng văn bản nào, từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD075 (amendment): abstained (model_found_no_answer) but should have answered. Q: Quy định về xác minh thông tin nhận biết khách hàng khi mở ví điện tử (khoản 2 Điều 21) được sửa theo văn bản nào và có hiệu lực từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD076 (paraphrase): abstained (model_found_no_answer) but should have answered. Q: Doanh nghiệp để lộ dữ liệu khách hàng thì ngoài việc báo cho nhà chức trách còn phải lập loại giấy tờ gì? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD078 (multi_ref): abstained (model_found_no_answer) but should have answered. Q: Hồ sơ mở ví điện tử gồm những gì, và thỏa thuận mở ví phải quy định những gì về phí? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD079 (paraphrase): abstained (model_found_no_answer) but should have answered. Q: Thẻ căn cước của tôi hết hạn rồi thì còn dùng ứng dụng để chuyển tiền được không? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD080 (amendment): abstained (model_found_no_answer) but should have answered. Q: Khoản 4 Điều 24 về liên kết ví điện tử với tài khoản ngân hàng còn hiệu lực không, nếu không thì bị bãi bỏ bởi văn bản nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD085 (multi_ref): abstained (model_found_no_answer) but should have answered. Q: Chủ ví được dùng ví điện tử vào những việc gì, và khách hàng bị cấm dùng ví vào mục đích nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD089 (amendment): abstained (model_found_no_answer) but should have answered. Q: Điều 41 về trách nhiệm phối hợp trong quy trình cấp Giấy phép đã được sửa đổi bởi văn bản nào, hiệu lực từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD093 (amendment): abstained (model_found_no_answer) but should have answered. Q: Hạn mức riêng cho các giao dịch thanh toán như điện, nước, học phí (khoản 3 Điều 26) được sửa bởi văn bản nào và từ ngày nào? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
- LD097 (paraphrase): abstained (model_found_no_answer) but should have answered. Q: Doanh nghiệp mới thành lập được tự chọn không làm hồ sơ đánh giá tác động trong bao nhiêu năm? A: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
