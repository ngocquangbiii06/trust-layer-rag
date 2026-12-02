# Pilot: do amendment footnotes in the passage fix the 10 amendment questions? (2026-10-09)

**This is a pilot, not a reported number.** It uses a different model (`openai/gpt-oss-120b`, because
`openai/gpt-oss-20b` had used its free daily token quota), the 10 `kind = "amendment"` development questions,
BM25 with 5 passages (the frozen search), the verifier on, and a throw-away cache outside the repository. The
script was a scratch file and is not kept. Three arms, 10 calls each:

1. control: passages as `legal-v1` sent them (no footnote), system prompt `legal-v1`;
2. footnote: passages with the `Chú thích: ...` lines (`Chunk.model_text`), system prompt `legal-v1`;
3. footnote + sentence: as 2 plus one extra sentence in the system prompt explaining the `Chú thích:` line.

"pass" is the existing rule (key facts + no forbidden claim). "names" is `amendment_ok`: the answer text gives the
amending document number and the effective date.

| Arm | pass | names document and date | abstained |
|---|---|---|---|
| control (no footnote) | 0/10 | 0/10 | 10/10 |
| footnote, prompt v1 | 0/10 | 6/10 | 1/10 |
| footnote + sentence | 2/10 | 7/10 | 2/10 |

Reading (n = 10, so only the first row against the others is clear): without the footnote the model abstains on every
amendment question, which confirms the diagnosis. With it the model answers nine of ten and names the amending
document and date in six or seven. The extra sentence changes one answer in `names` and two in `pass`: not evidence.
It was NOT adopted (a new prompt version would invalidate the whole cache, about 160,000 tokens, for no measured gain).

**Why `pass` stays low even when the answer is right.** The `key_facts` of these questions are words of the
*original* rule (LD032 "cấp tín dụng", LD052 "căn cước", LD089 "Vụ Thanh toán"), not of the amendment. An answer that
says only "amended by 41/2025/TT-NHNN from 05/11/2025" fails the key-fact rule although it answers what was asked.
The labels were not changed (PLAN rule 4: no editing labels to improve a number). Open point for Gate C: either keep
`pass` as is and report `amendment_ok` beside it, or fix the labels of this group with a dated line in DECISIONS.
LD075 is a genuine model error, not a label error: the footnote of that clause says it takes effect on 01/01/2026, the model answered 05/11/2025, and `amendment_ok` correctly marks it wrong.

Raw output:

```
== control: no footnote (openai/gpt-oss-120b): pass 0/10, names amending document+date 0/10, abstained 10
  LD001 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD019 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD032 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD034 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD052 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD073 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD075 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD080 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD089 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD093 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
== footnote, prompt v1 (openai/gpt-oss-120b): pass 0/10, names amending document+date 6/10, abstained 1
  LD001 pass=False names_amendment=True abstained=False: Khoản 1 Điều 26 về hạn mức tổng giao dịch qua ví điện tử cá nhân trong một tháng đã được sửa đổi bởi Thông tư số 41/2025/TT-NHNN và có hiệu lực từ ngày
  LD019 pass=False names_amendment=True abstained=False: Khoản 5a Điều 9 được bổ sung theo Thông tư số 41/2025/TT-NHNN, có hiệu lực từ ngày 05/11/2025. [1]
  LD032 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD034 pass=False names_amendment=True abstained=False: Điểm a khoản 1 Điều 28 được sửa đổi theo quy định tại khoản 1 Điều 12 của Thông tư số 41/2025/TT-NHNN và có hiệu lực kể từ ngày 01/01/2026. [1]
  LD052 pass=False names_amendment=False abstained=False: Giấy tờ tùy thân của công dân Việt Nam trong hồ sơ mở ví (điểm a khoản 2 Điều 18) đã được sửa đổi theo quy định tại khoản 1 Điều 5 của Thông tư số 41
  LD073 pass=False names_amendment=True abstained=False: Quy định này được bổ sung theo Thông tư số 41/2025/TT-NHNN và có hiệu lực từ ngày 01/01/2026. [1]
  LD075 pass=False names_amendment=False abstained=False: Quy định về xác minh thông tin nhận biết khách hàng khi mở ví điện tử (khoản 2 Điều 21) được sửa theo Thông tư số 41/2025/TT-NHNN và có hiệu lực kể từ ngày
  LD080 pass=False names_amendment=False abstained=False: Khoản 4 Điều 24 đã bị bãi bỏ. [1] Khoản này bị bãi bỏ theo quy định tại Điều 8 của Thông tư số 41/2025/TT‑NHNN sửa đổi, bổ sung một số điều của Thông
  LD089 pass=False names_amendment=True abstained=False: Điều 41 được sửa đổi theo Thông tư số 22/2026/TT-NHNN [1] Có hiệu lực kể từ ngày 19/5/2026 [2]
  LD093 pass=False names_amendment=True abstained=False: Khoản 3 Điều 26 được sửa đổi theo Thông tư số 41/2025/TT-NHNN và có hiệu lực từ ngày 05/11/2025. [1]
== footnote + sentence (openai/gpt-oss-120b): pass 2/10, names amending document+date 7/10, abstained 2
  LD001 pass=True names_amendment=True abstained=False: Khoản 1 Điều 26 về tổng hạn mức 100 triệu đồng trong một tháng đã được sửa đổi theo quy định tại khoản 1 Điều 10 của Thông tư số 41/2025/TT-NHNN, có hiệu
  LD019 pass=False names_amendment=True abstained=False: Khoản này được bổ sung theo quy định tại khoản 2 Điều 2 của Thông tư số 41/2025/TT-NHNN ... có hiệu lực kể từ ngày 05/11/2025. [1]
  LD032 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD034 pass=False names_amendment=True abstained=False: Điểm a khoản 1 Điều 28 được sửa đổi theo Thông tư số 41/2025/TT-NHNN và có hiệu lực từ ngày 01/01/2026. [1]
  LD052 pass=False names_amendment=False abstained=False: Điểm a khoản 2 Điều 18 đã được sửa đổi theo Thông tư số 41/2025/TT-NHNN. [1] Điểm a khoản 2 Điều 18 cũng được sửa đổi theo khoản 2 Điều 5 của Thông tư s
  LD073 pass=False names_amendment=True abstained=False: Khoản 8 Điều 37 được bổ sung theo quy định tại khoản 4 Điều 15 của Thông tư số 41/2025/TT-NHNN, có hiệu lực kể từ ngày 01/01/2026. [1]
  LD075 pass=False names_amendment=False abstained=True: Mình chưa tìm thấy căn cứ trong tài liệu chính sách để trả lời câu hỏi này.
  LD080 pass=True names_amendment=True abstained=False: Khoản 4 Điều 24 đã bị bãi bỏ. [1] Khoản này được bãi bỏ theo quy định tại Điều 8 của Thông tư số 41/2025/TT- NHNN sửa đổi, bổ sung một số điều của Thôn
  LD089 pass=False names_amendment=True abstained=False: Điều 41 được sửa đổi theo Thông tư số 22/2026/TT-NHNN [1] Hiệu lực của việc sửa đổi là kể từ ngày 19/5/2026 [2]
  LD093 pass=False names_amendment=True abstained=False: Khoản 3 Điều 26 về hạn mức giao dịch thanh toán điện, nước, học phí được sửa đổi theo Thông tư số 41/2025/TT-NHNN và có hiệu lực từ ngày 05/11/2025. [1]

```
