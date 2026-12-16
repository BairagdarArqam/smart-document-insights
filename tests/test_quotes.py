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


def test_a_full_stop_added_at_the_end_of_a_quote_is_ignored():
    text = "Range anxiety is named by 54% of those not considering an electric vehicle, followed by cost."
    assert quote_in_text("named by 54% of those not considering an electric vehicle.", text)
    assert quote_in_text('"named by 54% of those not considering an electric vehicle."', text)
    # Only at the end: punctuation inside the quote must still match.
    assert not quote_in_text("named by 54%. of those not considering", text)


TABLE = ("| Owners' rating | Satisfied (%) |\n| --- | --- |\n"
         "| Running cost | 91 |\n| Ride and comfort | 82 |")


def test_a_table_row_copied_without_bars_matches_that_row():
    assert quote_in_text("Running cost 91", TABLE)
    assert quote_in_text("Ride and comfort 82.", TABLE)


def test_a_quote_without_bars_never_joins_two_table_rows():
    assert not quote_in_text("Running cost 82", TABLE)       # number from the next row
    assert not quote_in_text("91 Ride and comfort", TABLE)   # end of one row + start of the next
    assert not quote_in_text("Running cost 91 Ride and comfort", TABLE)


def test_a_paraphrase_is_still_dropped():
    text = "Test rides matter: 64% said they would not buy without one."
    assert not quote_in_text("64% said they would not buy without a test ride", text)
