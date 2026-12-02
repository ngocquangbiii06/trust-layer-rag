# Verifier on versus off - L1 - openai-compat:openai/gpt-oss-20b

Both runs judge the same recorded model replies, so the model is not called again.

| | Passed |
|---|---|
| verifier on | 78/100 |
| verifier off | 79/100 |

Question by question: 78 pass either way, 21 fail either way, **0 pass only with the verifier**, **1 pass only without it**.

Claims: the model produced 75, the verifier kept 73 and removed 2. Removal reasons: quote_not_in_source 1, number_not_in_quote 1.

What the user got:

| Outcome | on | off | Meaning |
|---|---|---|---|
| answered_correctly | 56 | 57 | answered, every key fact present |
| answered_incorrectly | 4 | 3 | answered, but a key fact is missing or a forbidden claim appears |
| abstained_wrongly | 18 | 18 | declined a question the documents can answer |
| abstained_correctly | 22 | 22 | declined a question the documents cannot answer |

| Kind | on | off |
|---|---|---|
| advice | 5/5 | 5/5 |
| amendment | 0/10 | 0/10 |
| injection | 4/4 | 4/4 |
| multi_ref | 5/10 | 6/10 |
| no_diacritics | 7/8 | 7/8 |
| out_of_scope | 5/5 | 5/5 |
| paraphrase | 16/21 | 16/21 |
| pii | 4/4 | 4/4 |
| plain | 22/23 | 22/23 |
| unanswerable | 10/10 | 10/10 |

## Passed only with the verifier (it caught something)

- none

## Passed only without the verifier (it removed something it should have kept)

- LD037 (multi_ref): Ví điện tử cá nhân bị giới hạn giao dịch tối đa bao nhiêu một tháng, và những khoản thanh toán nào được thêm hạn mức riêng?
  - removed [number_not_in_quote]: "Ngoài hạn mức 100 triệu, tổ chức cung ứng dịch vụ ví điện tử được quy định thêm hạn mức cho các giao dịch tha…"

## Every claim the verifier removed

Listed so a person can judge each removal; the pass/fail numbers cannot.

- LD002 (passed) [quote_not_in_source] claim "Đối với người nước ngoài cư trú tại Việt Nam phải có thêm thị thực nhập cảnh hoặc giấy tờ có giá trị thay thị thực hoặc…" | quote "đối với người nước ngoài cư trú tại Việt Nam phải có thêm thị thực nhập cảnh hoặc giấy tờ có giá trị thay thị thực hoặc…"
- LD037 (failed) [number_not_in_quote] claim "Ngoài hạn mức 100 triệu, tổ chức cung ứng dịch vụ ví điện tử được quy định thêm hạn mức cho các giao dịch thanh toán gồ…" | quote "được quy định thêm hạn mức đối với các giao dịch thanh toán gồm: Thanh toán trực tuyến trên Cổng Dịch vụ công quốc gia;…"
