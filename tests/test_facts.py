"""Afişa və Instagram postundakı hər faktın kataloqdan gəldiyini yoxlayan test (hədəf: 0 uyğunsuzluq).

Hər aktiv təlim üçün yoxlanılır:
- afişa: ad, tarix, təlimçi kataloqdakı dəyərlərlə eynidir;
- post: ad, tarix, qiymət, yer kataloqdakı dəyərlərlə eynidir; mətndə başqa qiymət (AZN) yoxdur.
İşə salmaq: python -m tests.test_facts   (və ya pytest tests/test_facts.py)
"""
import re

from tibbi_bot import catalog
from tibbi_bot.poster import make_caption, poster_texts


def check_training(training_id: str) -> list[str]:
    r = catalog.TRAININGS_BY_ID[training_id]
    dates = catalog.format_dates(r["baslama"], r.get("bitme"))
    problems = []

    poster = poster_texts(training_id)
    expected_poster = {"title": r["ad"].upper(), "dates": dates, "trainer": str(r.get("telimci", ""))}
    for key, value in expected_poster.items():
        if poster[key] != value:
            problems.append(f"{training_id} afişa/{key}: '{poster[key]}' ≠ kataloq '{value}'")

    caption = make_caption(training_id)
    for label, value in {"ad": r["ad"], "tarix": dates, "qiymət": f"{r['qiymet_azn']} AZN",
                         "yer": str(r.get("mekan", "—"))}.items():
        if value not in caption:
            problems.append(f"{training_id} post/{label}: '{value}' tapılmadı")
    prices = set(re.findall(r"(\d+(?:\.\d+)?)\s*AZN", caption))
    if prices - {str(r["qiymet_azn"])}:
        problems.append(f"{training_id} post: kataloqda olmayan qiymət {prices}")
    return problems


def run() -> list[str]:
    if not catalog.records:
        catalog.reload_trainings(rebuild_index=False)
    return [p for tid in catalog.TRAININGS_BY_ID for p in check_training(tid)]


def test_all_facts_come_from_catalog():
    assert run() == []


if __name__ == "__main__":
    problems = run()
    print(f"Yoxlanılan təlim: {len(catalog.TRAININGS_BY_ID)} | Uyğunsuz fakt: {len(problems)}")
    for p in problems:
        print("-", p)
