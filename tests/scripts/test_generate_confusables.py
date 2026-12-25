"""`scripts/generate_confusables.py` and the lookalike table it writes for the secret matcher."""

from pathlib import Path

from notte_core.credentials.confusables import LETTERS, SYMBOLS

from scripts.generate_confusables import generate

# a few lines in the format of Unicode's confusables.txt
SAMPLE = """\ufeff# confusables.txt
# Version: 99.0.0
0430 ;\t0061 ;\tMA\t# ( а → a ) CYRILLIC SMALL LETTER A → LATIN SMALL LETTER A
0406 ;\t006C ;\tMA\t# ( І → l ) CYRILLIC CAPITAL LETTER BYELORUSSIAN-UKRAINIAN I → LATIN SMALL LETTER L
04CF ;\t006C ;\tMA\t# ( ӏ → l ) CYRILLIC SMALL LETTER PALOCHKA → LATIN SMALL LETTER L
217F ;\t0072 006E ;\tMA\t# ( ⅿ → rn ) SMALL ROMAN NUMERAL ONE THOUSAND → LATIN SMALL LETTER R, LATIN SMALL LETTER N
0661 ;\t006C ;\tMA\t# ( ١ → l ) ARABIC-INDIC DIGIT ONE → LATIN SMALL LETTER L
0C02 ;\t006F ;\tMA\t# ( ం → o ) TELUGU SIGN ANUSVARA → LATIN SMALL LETTER O
222A ;\t0055 ;\tMA\t# ( ∪ → U ) UNION → LATIN CAPITAL LETTER U
0031 ;\t006C ;\tMA\t# ( 1 → l ) DIGIT ONE → LATIN SMALL LETTER L
2010 ;\t002D ;\tMA\t# ( ‐ → - ) HYPHEN → HYPHEN-MINUS
"""


def test_the_generator_reads_each_prototype_as_ascii(tmp_path: Path) -> None:
    source = tmp_path / "confusables.txt"
    _ = source.write_text(SAMPLE, encoding="utf-8")
    namespace: dict[str, object] = {}
    exec(generate(source), namespace)  # noqa: S102 - the module the generator writes
    assert namespace["UNICODE_VERSION"] == "99.0.0"
    # `rn` is read as `m`; an uppercase source's `l` as `I`, case-folded
    assert namespace["LETTERS"] == {"\u0406": "i", "\u0430": "a", "\u04cf": "l", "\u217f": "m"}
    # a symbol is kept apart; ASCII, decimal digits, marks and prototypes that are no letters are left out
    assert namespace["SYMBOLS"] == {"\u222a": "u"}


def test_the_table_holds_only_ascii_readings_of_characters_outside_ascii() -> None:
    for table in (LETTERS, SYMBOLS):
        assert table
        for source, reading in table.items():
            assert len(source) == 1 and not source.isascii(), source
            assert reading.isascii() and reading.isalnum() and reading == reading.casefold(), (source, reading)
    assert not LETTERS.keys() & SYMBOLS.keys()
