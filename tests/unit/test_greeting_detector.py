"""
Tests: greeting_detector — detect messages that are just greetings.
"""
import pytest

from wiki.utils.greeting_detector import is_greeting


# ── English ───────────────────────────────────────────────────────────────────

def test_hi():
    assert is_greeting("hi") is True


def test_hello():
    assert is_greeting("hello") is True


def test_hey():
    assert is_greeting("hey") is True


def test_hello_trailing_punct():
    assert is_greeting("hello!") is True


def test_hello_trailing_period():
    assert is_greeting("hello.") is True


def test_good_morning():
    assert is_greeting("good morning") is True


def test_good_evening():
    assert is_greeting("good evening") is True


def test_greetings():
    assert is_greeting("greetings") is True


# ── Chinese ───────────────────────────────────────────────────────────────────

def test_nihao():
    assert is_greeting("你好") is True


def test_zao():
    assert is_greeting("早安") is True


def test_zaima():
    assert is_greeting("在吗") is True


# ── Japanese ─────────────────────────────────────────────────────────────────

def test_konnichiwa():
    assert is_greeting("こんにちは") is True


def test_ohayo():
    assert is_greeting("おはよう") is True


# ── Korean ───────────────────────────────────────────────────────────────────

def test_annyeong():
    assert is_greeting("안녕") is True


def test_annyeonghaseyo():
    assert is_greeting("안녕하세요") is True


# ── Vietnamese ───────────────────────────────────────────────────────────────

def test_xin_chao():
    assert is_greeting("xin chào") is True


def test_chao():
    assert is_greeting("chào") is True


# ── European ─────────────────────────────────────────────────────────────────

def test_hola():
    assert is_greeting("hola") is True


def test_bonjour():
    assert is_greeting("bonjour") is True


def test_ciao():
    assert is_greeting("ciao") is True


# ── Not greetings ─────────────────────────────────────────────────────────────

def test_not_question():
    assert is_greeting("what is machine learning?") is False


def test_not_long_hi():
    assert is_greeting("hi, how do I train a transformer?") is False


def test_not_empty():
    assert is_greeting("") is False


def test_not_whitespace():
    assert is_greeting("   ") is False


def test_not_long_string():
    assert is_greeting("a" * 21) is False


def test_not_partial_greeting():
    """A greeting must match the whole string, not a substring."""
    assert is_greeting("hello world what is going on") is False


def test_uppercase_hi():
    assert is_greeting("HI") is True


def test_hi_with_spaces():
    assert is_greeting("  hi  ") is True
