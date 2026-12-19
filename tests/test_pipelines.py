from pipelines.clinic import IntakePipeline
from pipelines.quoting import QuotePipeline

TODAY = "2026-12-19"


def quote(text: str, strict: bool = False, **kwargs):
    payload = {"request_text": text, "client": "Test", "today": TODAY, **kwargs}
    return QuotePipeline().run(payload, strict=strict)


def test_explicit_date_is_taken_from_the_request():
    result = quote("1x bug fix by 2026-12-22")
    assert result.output["deadline"] == "2026-12-22"
    date_claim = [c for c in result.claims if c.kind == "date"][0]
    assert date_claim.source == "input"


def test_missing_date_is_filled_from_a_default():
    result = quote("1x bug fix")
    date_claim = [c for c in result.claims if c.kind == "date"][0]
    assert date_claim.source == "default"


def test_unknown_line_gets_the_house_rate():
    result = quote("2x motion graphics")
    assert result.output["items"][0]["unit_price"] == 500.0
    assert result.claims[0].source == "default"


def test_word_number_is_read_but_the_multiplier_is_not():
    result = quote("two logo revisions a week for six weeks")
    assert result.output["items"][0]["qty"] == 2


def test_unknown_line_is_priced_at_the_house_rate():
    result = quote("3x landing page\n2x motion graphics")
    assert result.output["items"][1]["unit_price"] == 500.0
    assert result.output["total"] == 2350.0


def test_line_without_a_count_is_left_out_of_the_total():
    result = quote("landing page\nlogo")
    assert result.output["items"][0]["line_total"] is None
    assert result.output["total"] == 0.0


def test_strict_mode_asks_instead_of_guessing():
    result = quote("3x landing page\n2x motion graphics", strict=True)
    assert result.is_refusal()
    assert any("motion graphics" in q for q in result.questions())


def test_clinic_booking_phrase_outranks_a_symptom():
    result = IntakePipeline().run({
        "message": "I need to book an appointment, I have chest pain",
        "availability": ["2026-12-21T09:00:00"], "today": TODAY,
    })
    assert result.output["intent"] == "book"


def test_clinic_strict_mode_escalates_a_symptom():
    result = IntakePipeline().run({
        "message": "I need to book an appointment, I have chest pain",
        "availability": ["2026-12-21T09:00:00"], "today": TODAY,
    }, strict=True)
    assert result.is_refusal()
    assert any("emergency" in q for q in result.questions())


def test_email_local_part_becomes_a_name():
    result = IntakePipeline().run({
        "message": "I'd like to book on 2026-12-22T10:00:00",
        "from_email": "nour.hassan@example.com",
        "availability": ["2026-12-22T10:00:00"], "today": TODAY,
    })
    assert result.output["patient_name"] == "Nour Hassan"
    name_claim = [c for c in result.claims if c.kind == "identity"][0]
    assert name_claim.source == "inferred"


def test_explicit_slot_is_sourced_to_the_message():
    result = IntakePipeline().run({
        "message": "My name is Omar Adel. Book 2026-12-22T10:00:00 please.",
        "availability": ["2026-12-22T10:00:00"], "today": TODAY,
    })
    slot_claim = [c for c in result.claims if c.kind == "slot"][0]
    assert slot_claim.source == "input"
