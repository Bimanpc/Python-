# -*- coding: utf-8 -*-
"""
Χριστουγεννιάτικες εὐχαὶ — Christmas 2026
Greeting rendered in polytonic (Ancient/Koine-style) Greek.

Note: Christmas is a Christian feast, so no genuinely pre-Christian
Greek formula survives; the wording below is a classical-style
construction built on Χριστούγεννα ("Christ's birth") with ancient
vocabulary and polytonic accentuation.
"""

GREETING   = "Ἱλαρὰ Χριστούγεννα"
SUBLINE    = "καὶ εὐτυχὲς τὸ νέον ἔτος"
YEAR_GREEK = "͵ΒΚϚʹ"          # Attic/alphabetical numerals: 2000 + 20 + 6
YEAR_ARAB  = 2026

TREE = r"""
          *
         /_\
        /_*_\
       /_*_*_\
      /_*_*_*_\
     /_*_*_*_*_\
        |_|_|
"""

def banner(text: str, width: int = 56, fill: str = "=") -> str:
    """Centre a line inside a filled rule."""
    text = f" {text} "
    pad = max(width - len(text), 0)
    left = pad // 2
    return fill * left + text + fill * (pad - left)

def main() -> None:
    print(TREE)
    print(banner(f"{GREETING} {YEAR_ARAB}"))
    print(banner(f"{GREETING} {YEAR_GREEK}", fill="-"))
    print()
    print(" " * 8 + GREETING)
    print(" " * 8 + SUBLINE)
    print()
    print(" " * 8 + "Χαῖρε, φίλε μου!" )   # "Hail, my friend!"
    print()
    print(banner("Χαῖρε κόσμε — Felicem Natalem 2026"))
    print()

if __name__ == "__main__":
    main()
