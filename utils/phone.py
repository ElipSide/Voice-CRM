import re


def normalize_phone(phone: str) -> str:
    cleaned = re.sub(r"[^0-9+]", "", phone.strip())
    if cleaned.startswith("8") and len(cleaned) == 11:
        cleaned = "+7" + cleaned[1:]
    if cleaned.startswith("7") and len(cleaned) == 11:
        cleaned = "+" + cleaned
    return cleaned


def is_valid_phone(phone: str) -> bool:
    normalized = normalize_phone(phone)
    digits = re.sub(r"\D", "", normalized)
    return 10 <= len(digits) <= 15
