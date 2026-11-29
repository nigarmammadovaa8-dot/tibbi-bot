"""Mətn köməkçiləri: Azərbaycan hərfləri, fərqli şriftlər."""
import unicodedata


def normalize(text: str) -> str:
    """Azərbaycan hərflərinə uyğun kiçik hərfə çevirir (İ/I problemi üçün)."""
    return (text or "").replace("İ", "i").replace("I", "ı").lower().strip()


def clean_text(text: str) -> str:
    """Fərqli şriftləri (𝐒𝐚𝐥𝐚𝐦) adi hərflərə çevirir və artıq boşluqları silir."""
    return " ".join(unicodedata.normalize("NFKC", text or "").split())
