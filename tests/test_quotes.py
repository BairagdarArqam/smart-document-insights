"""The evidence quote check: normalised the same way extraction cleans text."""

from app.services.quotes import normalise_for_match, quote_in_text

CHUNK = ("The Licensee shall pay a licence fee of Rs 25,000 per month.\n"
         "The halluci-\nnation rate fell, and ₹१२,००,०००/- is paid in two instalments.")


def test_exact_quote_is_found():
    assert quote_in_text("licence fee of Rs 25,000 per month", CHUNK)


def test_whitespace_line_breaks_and_case_do_not_matter():
    assert quote_in_text("THE LICENSEE   shall pay\na licence fee", CHUNK)


def test_a_word_split_at_a_line_end_matches_the_whole_word():
    assert quote_in_text("The hallucination rate fell", CHUNK)


def test_devanagari_and_western_digits_match_each_other():
    assert quote_in_text("₹12,00,000/- is paid in two instalments", CHUNK)
    assert quote_in_text("Rs २५,००० per month", CHUNK)


def test_curly_quotes_dashes_and_wrapping_quotation_marks_are_ignored():
    assert quote_in_text("“licence fee of Rs 25,000 per month”", CHUNK)
    assert normalise_for_match("a–b — c") == "a-b - c"


def test_pieces_around_an_ellipsis_must_appear_in_order():
    assert quote_in_text("The Licensee shall pay ... per month", CHUNK)
    assert quote_in_text("The Licensee … two instalments", CHUNK)
    assert not quote_in_text("per month ... The Licensee shall pay", CHUNK)


def test_made_up_or_too_short_quotes_fail():
    assert not quote_in_text("licence fee of Rs 30,000 per month", CHUNK)
    assert not quote_in_text("Rs 25", CHUNK)
    assert not quote_in_text("", CHUNK)
    assert not quote_in_text("...", CHUNK)


def test_a_table_quote_may_skip_cells_of_one_row():
    table = "| City | Interviews | Planning an EV (%) |\n| Nashik | 640 | 31 |\n| Solapur | 500 | 24 |"
    assert quote_in_text("Nashik | 31", table)
    assert quote_in_text("Nashik | 640 | 31", table)
    assert not quote_in_text("Nashik | 24", table)  # 24 is in another row
    assert not quote_in_text("31 | Nashik", table)  # wrong order
