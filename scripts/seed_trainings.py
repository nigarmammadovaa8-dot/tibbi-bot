"""Kataloqun ilkin yüklənməsi: JSON + MD faylları → yoxlama → Supabase `trainings` cədvəli.

Yoxlamalar: dublikat ID, JSON və MD-də fərqli ID-lər, boş sahələr, JSON və MD-də rəqəmlərin uyğunluğu.
İşə salmaq: python -m scripts.seed_trainings   (layihənin kök qovluğundan)
"""
import re
import sys
from collections import Counter

from tibbi_bot import catalog, config, db

FACT_CHECKS = {"qiymet_azn": "Qiymət", "ddt_bali": "DDT balı",
               "max_istirakci": "İştirakçıların maksimum sayı", "muddet_gun": "Müddət"}


def audit(records: list[dict], md: dict) -> list[str]:
    problems = []
    ids = Counter(str(r["id"]) for r in records)
    problems += [f"Dublikat ID: {i}" for i, n in ids.items() if n > 1]
    problems += [f"JSON-da var, MD-də yox: {i}" for i in sorted(set(ids) - set(md))]
    problems += [f"MD-də var, JSON-da yox: {i}" for i in sorted(set(md) - set(ids))]
    for r in records:
        empty = [k for k, v in r.items() if v in (None, "", [], {})]
        if empty:
            problems.append(f"{r['id']}: boş sahələr {empty}")
        fields = catalog.parse_fields(md.get(str(r["id"]), {}).get("body", ""))
        for key, label in FACT_CHECKS.items():
            numbers = re.findall(r"\d+", fields.get(label, ""))
            if key in r and (not numbers or int(numbers[0]) != r[key]):
                problems.append(f"{r['id']}: {key} JSON={r[key]} MD={fields.get(label)}")
    return problems


def main() -> None:
    records = catalog.load_json_records(config.CATALOG_JSON)
    md, _ = catalog.parse_trainings(catalog.split_h2_sections(config.CATALOG_MD.read_text(encoding="utf-8")))
    problems = audit(records, md)
    if problems:
        print("Yoxlama xətaları (yükləmə dayandırıldı):", *problems, sep="\n- ")
        sys.exit(1)
    rows = [{"id": str(r["id"]), "ad": r["ad"], "baslama": r["baslama"][:10],
             "bitme": (r.get("bitme") or "")[:10] or None, "ay": r.get("ay"),
             "qiymet_azn": r["qiymet_azn"], "ddt_bali": r.get("ddt_bali"), "max_istirakci": r.get("max_istirakci"),
             "data": r, "md_body": md[str(r["id"])]["body"]} for r in records]
    db.sb.table("trainings").upsert(rows).execute()
    print(f"✓ {len(rows)} təlim yoxlanıldı və bazaya yazıldı.")


if __name__ == "__main__":
    main()
