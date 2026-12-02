# Negation check (WP3.3b) measured on the legal-v1 L1 replies, 2026-10-09

Replayed from `eval/llm_cache/` with the passages exactly as v1 sent them (no amendment footnotes), model openai/gpt-oss-20b, 100 development questions, BM25, 5 passages. No model call. Rule fixed in advance (PLAN, WP3.3): keep the check only if it catches every hand-written case and wrongly removes at most 2 true claims on the development set.

```
verifier off: 79/100  cache misses 0
verifier on, no polarity: 78/100  cache misses 0
verifier on + polarity: 73/100  cache misses 0
claims removed only by the negation check: 5
- LD036 pass True->False
    claim: Bạn cần cung cấp Thẻ căn cước công dân (hoặc thẻ căn cước điện tử).
    quote: Thẻ căn cước công dân, thẻ căn cước hoặc căn cước điện tử hoặc giấy khai sinh đối với người dưới 14 tuổi chưa có thẻ căn cước
- LD048 pass True->False
    claim: đồng Việt Nam
    quote: Các giao dịch thanh toán không dùng tiền mặt thực hiện qua dịch vụ trung gian thanh toán trên lãnh thổ Việt Nam phải được thực hiện bằng đồng Việt Nam, trừ các trường hợp được sử dụng ngoại hối trên lãnh thổ Việt Nam tuân thủ quy 
- LD063 pass True->False
    claim: Mức phạt tiền tối đa trong xử phạt vi phạm hành chính đối với tổ chức có hành vi vi phạm quy định chuyển dữ liệu cá nhân xuyên biên giới là 5% doanh thu của năm trước liền kề của tổ chức đó;
    quote: Mức phạt tiền tối đa trong xử phạt vi phạm hành chính đối với tổ chức có hành vi vi phạm quy định chuyển dữ liệu cá nhân xuyên biên giới là 5% doanh thu của năm trước liền kề của tổ chức đó; trường hợp không có doanh thu của năm t
- LD098 pass True->False
    claim: Chủ thể dữ liệu cá nhân có quyền yêu cầu rút lại sự đồng ý cho phép xử lý dữ liệu cá nhân.
    quote: Chủ thể dữ liệu cá nhân có quyền yêu cầu rút lại sự đồng ý cho phép xử lý dữ liệu cá nhân, yêu cầu hạn chế xử lý dữ liệu cá nhân của mình khi có nghi ngờ phạm vi, mục đích xử lý dữ liệu cá nhân hoặc tính chính xác của dữ liệu cá n
- LD099 pass True->False
    claim: Hồ sơ đánh giá tác động xử lý dữ liệu cá nhân phải được gửi cho cơ quan chuyên trách trong thời gian 60 ngày kể từ ngày đầu tiên xử lý dữ liệu cá nhân.
    quote: Bên kiểm soát dữ liệu cá nhân, bên kiểm soát và xử lý dữ liệu cá nhân lập, lưu trữ hồ sơ đánh giá tác động xử lý dữ liệu cá nhân và gửi 01 bản chính cho cơ quan chuyên trách bảo vệ dữ liệu cá nhân trong thời gian 60 ngày kể từ ngà
questions whose result changed: [('LD036', True, False), ('LD048', True, False), ('LD063', True, False), ('LD098', True, False), ('LD099', True, False)]
```

Verdict: 5 true claims removed (more than 2), so the check stays OFF. Each removed claim is a true statement cut from a longer quotation whose other half contains "chưa", "không" or "trừ".
