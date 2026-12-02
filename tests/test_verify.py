from app.verify import Claim, polarity_words, verify_claim, verify_claims

PASSAGES = [
    "Cấp 1: chỉ xác thực số điện thoại\n- Số dư ví tối đa: 10.000.000 đồng.\n- Tổng giao dịch mỗi ngày: 5.000.000 đồng.",
    "Rút tiền về ngân hàng\n- Phí 0,1% giá trị giao dịch, tối thiểu 1.000 đồng.",
]


def test_supported_claim_passes():
    claim = Claim("Tài khoản cấp 1 giao dịch tối đa 5.000.000 đồng mỗi ngày", 1,
                  "Tổng giao dịch mỗi ngày: 5.000.000 đồng.")
    assert verify_claim(claim, PASSAGES).ok  # the "1" is backed by the passage heading "Cấp 1"


def test_number_restated_from_the_question_is_allowed():
    claim = Claim("Phí tối thiểu 1.000 đồng khi rút 3 lần", 2, "Phí 0,1% giá trị giao dịch, tối thiểu 1.000 đồng.")
    assert not verify_claim(claim, PASSAGES).ok  # 3 appears nowhere
    assert verify_claim(claim, PASSAGES, question="Rút 3 lần thì mất phí bao nhiêu?").ok


def test_quote_not_in_passage_is_rejected():
    claim = Claim("Hạn mức là 9.000.000 đồng", 1, "Tổng giao dịch mỗi ngày: 9.000.000 đồng.")
    verdict = verify_claim(claim, PASSAGES)
    assert not verdict.ok and verdict.reason == "quote_not_in_source"


def test_invented_number_with_true_quote_is_rejected():
    claim = Claim("Hạn mức mỗi ngày là 50.000.000 đồng", 1, "Tổng giao dịch mỗi ngày: 5.000.000 đồng.")
    verdict = verify_claim(claim, PASSAGES)
    assert not verdict.ok and verdict.reason == "number_not_in_quote"


def test_true_quote_attached_to_unrelated_claim_is_rejected():
    claim = Claim("Ví Mây hoàn tiền trong ba ngày làm việc", 1, "Tổng giao dịch mỗi ngày: 5.000.000 đồng.")
    verdict = verify_claim(claim, PASSAGES)
    assert not verdict.ok and verdict.reason == "claim_not_supported_by_quote"


def test_bad_source_index_is_rejected():
    assert verify_claim(Claim("x" * 20, 7, "y" * 20), PASSAGES).reason == "bad_source"


def test_quote_match_ignores_case_diacritics_and_spacing():
    claim = Claim("Phí rút là 0,1% giá trị giao dịch", 2, "phi 0,1%   gia tri giao dich")
    assert verify_claim(claim, PASSAGES).ok

def test_quote_match_ignores_quote_marks_and_list_bullets():
    passages = ['Khi nghi ngờ bị lừa\n- Khóa ví ngay trong mục Bảo mật.\n- Báo cáo qua mục Hỗ trợ, chọn "Báo cáo lừa đảo".']
    joined = Claim("Khóa ví ngay rồi báo cáo lừa đảo", 1,
                   "Khóa ví ngay trong mục Bảo mật. Báo cáo qua mục Hỗ trợ, chọn 'Báo cáo lừa đảo'.")
    assert verify_claim(joined, passages).ok


def test_quote_must_still_match_whole_words_in_order():
    passages = ["Phí\nPhí rút tiền là 10.000 đồng, phí chuyển tiền là 3.300 đồng."]
    assert verify_claim(Claim("Phí rút tiền là 3.300 đồng", 1, "Phí rút tiền là 3.300 đồng"), passages).reason == "quote_not_in_source"
    assert verify_claim(Claim("Phí rút tiền là 10.000 đồng", 1, "phí rút tiền là 10.00"), passages).reason == "quote_not_in_source"


# --- WP3.3: address numbers and the negation check --------------------------------------------------
LEGAL = [
    "Điều 9. Sự đồng ý của chủ thể dữ liệu cá nhân\n4. Sự đồng ý của chủ thể dữ liệu cá nhân phải bảo đảm các nguyên tắc sau đây:\n"
    "d) Sự im lặng hoặc không phản hồi không được coi là sự đồng ý.",
    "Điều 7. Hành vi bị nghiêm cấm\n6. Mua, bán dữ liệu cá nhân, trừ trường hợp luật có quy định khác.",
    "Điều 26. Hạn mức giao dịch qua ví điện tử\n1. Tổng hạn mức giao dịch tối đa là 100 triệu đồng trong một tháng, không quá 300 triệu đồng.",
    "Điều 20. Thông tin về khách hàng\n2. Địa chỉ đặt trụ sở chính và số điện thoại của tổ chức.",
]


def test_numbers_of_the_address_are_allowed_in_a_claim():
    claim = Claim("Theo khoản 4 Điều 9, sự im lặng không được coi là sự đồng ý", 1,
                  "Sự im lặng hoặc không phản hồi không được coi là sự đồng ý.")
    assert verify_claim(claim, LEGAL).ok  # 4 is the clause label in the passage, 9 is in the heading
    wrong = Claim("Theo khoản 5 Điều 9, sự im lặng không được coi là sự đồng ý", 1,
                  "Sự im lặng hoặc không phản hồi không được coi là sự đồng ý.")
    assert verify_claim(wrong, LEGAL).reason == "number_not_in_quote"


def test_negation_words_keep_their_accents_and_limit_phrases_are_set_aside():
    assert polarity_words("Sự im lặng không được coi là đồng ý") == {"không"}
    assert polarity_words("tối đa không quá 100 triệu đồng, không thấp hơn 5") == set()
    assert polarity_words("Mua, bán dữ liệu, trừ trường hợp luật quy định") == {"trừ"}
    assert polarity_words("Hành vi bị nghiêm cấm") == {"cấm"}
    assert polarity_words("địa chỉ trụ sở, cam kết") == set()  # "trụ" is not "trừ", "cam" is not "cấm"
    assert polarity_words("CHƯA có sự đồng ý") == {"chưa"}


def test_polarity_is_off_by_default_so_nothing_changes_until_it_is_measured():
    flipped = Claim("Sự im lặng được coi là sự đồng ý", 1, "Sự im lặng hoặc không phản hồi không được coi là sự đồng ý.")
    assert verify_claim(flipped, LEGAL).ok
    assert verify_claim(flipped, LEGAL, polarity=True).reason == "polarity_mismatch"


def test_hand_written_cases_that_the_negation_check_must_catch():
    cases = [
        # (claim, passage index, quote): each reverses or adds a negation
        ("Sự im lặng được coi là sự đồng ý", 1, "Sự im lặng hoặc không phản hồi không được coi là sự đồng ý."),
        ("Mua, bán dữ liệu cá nhân được phép", 2, "Mua, bán dữ liệu cá nhân, trừ trường hợp luật có quy định khác."),
    ]
    for text, source, quote in cases:
        assert verify_claim(Claim(text, source, quote), LEGAL, polarity=True).reason == "polarity_mismatch", text
    # a negation the quote does not have is also caught when nothing else excuses it
    extra = Claim("Tổ chức không được ghi địa chỉ đặt trụ sở chính", 4, "Địa chỉ đặt trụ sở chính và số điện thoại của tổ chức.")
    assert verify_claim(extra, LEGAL, polarity=True).reason == "polarity_mismatch"


def test_cases_the_negation_check_must_keep():
    keep = [
        # same negation on both sides
        Claim("Sự im lặng không được coi là sự đồng ý", 1, "Sự im lặng hoặc không phản hồi không được coi là sự đồng ý."),
        # the claim says "cấm" and the quote says "trừ" (both negative); the heading says "nghiêm cấm"
        Claim("Mua bán dữ liệu cá nhân bị cấm, trừ trường hợp luật có quy định khác", 2,
              "Mua, bán dữ liệu cá nhân, trừ trường hợp luật có quy định khác."),
        # "không quá" is a limit, not a negation: dropping it changes nothing for the check
        Claim("Hạn mức tối đa là 100 triệu đồng trong một tháng", 3,
              "Tổng hạn mức giao dịch tối đa là 100 triệu đồng trong một tháng, không quá 300 triệu đồng."),
        # "trụ sở" and "cam kết" contain no negation
        Claim("Tổ chức ghi địa chỉ đặt trụ sở chính", 4, "Địa chỉ đặt trụ sở chính và số điện thoại của tổ chức."),
    ]
    assert all(v.ok for v in verify_claims(keep, LEGAL, polarity=True)), [
        (v.claim.text, v.reason) for v in verify_claims(keep, LEGAL, polarity=True) if not v.ok]


def test_a_negation_in_the_claim_is_excused_by_the_heading():
    # the quote has no negation word, the heading says "bị nghiêm cấm"
    passages = ["Điều 7. Hành vi bị nghiêm cấm\n2. Cản trở hoạt động bảo vệ dữ liệu cá nhân."]
    claim = Claim("Cản trở hoạt động bảo vệ dữ liệu cá nhân bị cấm", 1, "Cản trở hoạt động bảo vệ dữ liệu cá nhân.")
    assert verify_claim(claim, passages, polarity=True).ok
