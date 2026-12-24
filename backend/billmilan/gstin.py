"""GST numbers (GSTIN) contain their own spelling check.

Example: 27AAPFU0939F1ZV = state 27, PAN AAPFU0939F, 1st registration, Z, check character V.
The last character is calculated from the other 14, so most typing mistakes can be caught
without asking anyone.
"""

import re

CHARACTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
SHAPE = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]{3}")


def check_character(first_14: str) -> str:
    total = 0
    for position, character in enumerate(first_14):
        value = CHARACTERS.index(character) * (1 if position % 2 == 0 else 2)
        total += value // 36 + value % 36
    return CHARACTERS[-total % 36]


def is_valid(gstin: str) -> bool:
    return bool(SHAPE.fullmatch(gstin)) and check_character(gstin[:14]) == gstin[14]


# Characters that look alike in a photo. The place in the number says which one is possible.
TO_DIGIT = str.maketrans("OQDILZSGB", "000112568")
TO_LETTER = str.maketrans("012568", "OIZSGB")


def repair(text: str) -> str:
    """Fix look-alike characters (O and 0, S and 5), but only if the check character then agrees."""
    gstin = "".join(c for c in text.upper() if c.isalnum())
    if is_valid(gstin) or len(gstin) != 15:
        return gstin
    digit, letter = gstin.translate(TO_DIGIT), gstin.translate(TO_LETTER)
    fixed = digit[:2] + letter[2:7] + digit[7:11] + letter[11] + gstin[12] + "Z" + gstin[14]
    return fixed if is_valid(fixed) else gstin
