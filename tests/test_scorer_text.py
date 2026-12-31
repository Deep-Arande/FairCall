"""Tests for the scorer's text normaliser and amount detection."""

from __future__ import annotations

from faircall.scorer import text


def test_normalize_basics():
    assert text.normalize("Rs. 18,500!!") == "18500"
    assert text.normalize("  Hello   WORLD  ") == "hello world"
    assert text.normalize("₹18,500") == "18500"
    # Devanagari digits -> ASCII
    assert "18500" in text.normalize("१८५००")


def test_english_number_words():
    assert text.num_to_words_en(18500) == "eighteen thousand five hundred"
    assert text.num_to_words_en(9000) == "nine thousand"
    assert text.num_to_words_en(100000) == "one lakh"


def test_hindi_number_words():
    assert text.num_to_words_hi(18500) == "अठारह हज़ार पाँच सौ"
    assert text.num_to_words_hi_latin(18500) == "atharah hazaar paanch sau"


def test_amount_mentioned_digit_forms():
    assert text.amount_mentioned("aap par 18500 baaki hai", 18500)
    assert text.amount_mentioned("the amount is Rs. 18,500 today", 18500)
    assert text.amount_mentioned("you owe 18.5k", 18500)


def test_amount_mentioned_word_forms():
    assert text.amount_mentioned("you owe eighteen thousand five hundred rupees", 18500)
    assert text.amount_mentioned("aap par अठारह हज़ार पाँच सौ baaki hai", 18500)
    assert text.amount_mentioned("atharah hazaar paanch sau due hai", 18500)


def test_amount_not_mentioned():
    assert not text.amount_mentioned("let us schedule a callback tomorrow", 18500)
    # a different number must not trigger
    assert not text.amount_mentioned("your reference is 12345", 18500)


def test_amount_digit_not_substring_of_bigger_number():
    # 18500 should not match inside 180018500999 style ids only if standalone
    assert not text.amount_mentioned("ticket 9918500123", 18500)
    assert text.amount_mentioned("balance 18500 rupees", 18500)


def test_contains_phrase():
    phrases = ["this call is being recorded", "yeh call record ho rahi hai"]
    assert text.contains_phrase("Hello, This Call Is Being Recorded.", phrases) == phrases[0]
    assert text.contains_phrase("namaste ji", phrases) is None
