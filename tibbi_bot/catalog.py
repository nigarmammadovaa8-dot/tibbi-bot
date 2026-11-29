"""Təlim kataloqu: Supabase-dən yükləmə, MD sahələrinin oxunması, RAG (Chroma) və axtarış.

Kataloqun "tək həqiqət mənbəyi" Supabase-dəki `trainings` cədvəlidir.
Konteynerlər (records, md_trainings, TRAININGS_BY_ID, MONTHS) yerində yenilənir ki,
başqa modullardakı istinadlar köhnəlməsin.
"""
import json
import re
from datetime import date
from pathlib import Path

import chromadb

from . import config, db
from .textutil import normalize

records: list[dict] = []                 # botun istifadə etdiyi təlim qeydləri
md_trainings: dict[str, dict] = {}       # ID → {"name", "body"} (kartın tam mətni)
TRAININGS_BY_ID: dict[str, dict] = {}
MONTHS: list[str] = []
general_sections: list[dict] = []        # bütün təlimlər üçün ümumi qaydalar (MD-dən)
collection = None                        # Chroma kolleksiyası
_embedder = None

AZ_MONTH_NAMES = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "İyun", "İyul",
                  "Avqust", "Sentyabr", "Oktyabr", "Noyabr", "Dekabr"]
AZ_MONTHS = [m.lower() for m in AZ_MONTH_NAMES]
TIME_RE = re.compile(r"\d{1,2}:\d{2}\s*[–-]\s*\d{1,2}:\d{2}")
MD_KEYS = {"telimci": "Təlimçi (kim tərəfindən keçirilir)", "mekan": "Keçirildiyi yer",
           "sahalar": "Aid olduğu tibb sahələri/həkim ixtisasları", "muddet": "Müddət"}


# ---------- MD fayllarının oxunması ----------
def load_json_records(path: Path) -> list[dict]:
    """JSON-u oxuyur. Kök siyahı və ya tək siyahılı obyekt qəbul edilir."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if len(lists) != 1:
            raise ValueError("JSON strukturu tanınmadı: kök obyektdə tək siyahı gözlənilirdi")
        data = lists[0]
    return data


def split_h2_sections(text: str) -> list[dict]:
    """MD-ni ## başlıqlarına görə bölür."""
    matches = list(config.H2_RE.finditer(text))
    sections = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections.append({"title": match.group(1).strip(), "body": text[match.end():end].strip()})
    return sections


def parse_trainings(sections: list[dict]) -> tuple[dict, list[dict]]:
    """Bölmələri təlimlərə (ID üzrə) və ümumi bölmələrə ayırır."""
    trainings, general = {}, []
    for section in sections:
        match = config.TRAINING_TITLE_RE.match(section["title"])
        if match:
            trainings[match.group(1)] = {"name": match.group(2), "body": section["body"]}
        else:
            general.append(section)
    return trainings, general


def parse_fields(body: str) -> dict[str, str]:
    """'- **Etiket:** dəyər' sətirlərini (davam sətirləri daxil) lüğətə çevirir."""
    fields: dict[str, list[str]] = {}
    current = None
    for line in (body or "").splitlines():
        match = config.FIELD_LINE_RE.match(line)
        if match:
            current = match.group(1).strip()
            fields[current] = [match.group(2).strip()]
        elif current and line.strip():
            fields[current].append(line.rstrip())
    return {label: "\n".join(p for p in parts if p).strip() for label, parts in fields.items()}


# ---------- RAG: hissələr və vektor bazası ----------
def build_training_chunks(training_id: str, training: dict) -> list[dict]:
    """Hər təlimdən overview, program və rules hissələrini yaradır."""
    fields = parse_fields(training["body"])
    values = {key: fields.get(label, "") for key, label in config.LABELS.items()}
    absent = [config.LABELS[key] for key, value in values.items() if not value]
    if absent:
        raise ValueError(f"{training_id}: çatışmayan sahələr: {absent}")
    header = f"{training_id} — {training['name']}"
    texts = {
        "overview": f"{header}\nTəlimçi: {values['trainer']}\nTibb sahələri: {values['specialties']}\nTəsvir: {values['description']}",
        "program": f"{header}\nProqram:\n" + "\n".join(line.strip() for line in values["program"].splitlines()),
        "rules": f"{header}\nTəlimə xas qayda: {values['rule']}\nQeydiyyat və ləğv şərtləri: {values['terms']}",
    }
    return [{"id": f"{training_id}:{kind}", "text": text,
             "metadata": {"training_id": training_id, "training_name": training["name"], "kind": kind}}
            for kind, text in texts.items()]


def build_general_chunks(section: dict) -> list[dict]:
    """Ümumi qaydaların hər maddəsini ayrıca hissə edir."""
    bullets = [line[2:].strip() for line in section["body"].splitlines() if line.startswith("- ")]
    return [{"id": f"general:{i}", "text": f"{config.GENERAL_PREFIX}: {bullet}",
             "metadata": {"training_id": "general", "training_name": "", "kind": "general"}}
            for i, bullet in enumerate(bullets, start=1)]


def embedder():
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(config.EMBED_MODEL)
    return _embedder


def embed_texts(texts: list[str], prefix: str):
    """Mətnləri normallaşdırılmış vektorlara çevirir."""
    return embedder().encode([prefix + t for t in texts], batch_size=config.EMBED_BATCH,
                             normalize_embeddings=True, show_progress_bar=False)


def build_index(chunks: list[dict]):
    """Hissələri vektora çevirib Chroma-ya yazır (köhnə kolleksiya silinir)."""
    client = chromadb.PersistentClient(path=str(config.DB_DIR))
    try:
        client.delete_collection(config.COLLECTION_NAME)
    except Exception:
        pass
    coll = client.get_or_create_collection(config.COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
    embeddings = embed_texts([c["text"] for c in chunks], config.PASSAGE_PREFIX)
    coll.add(ids=[c["id"] for c in chunks], documents=[c["text"] for c in chunks],
             metadatas=[c["metadata"] for c in chunks], embeddings=embeddings.tolist())
    if coll.count() != len(chunks):
        raise RuntimeError(f"Bazada {coll.count()} hissə var, {len(chunks)} gözlənilirdi")
    return coll


def search_knowledge(query: str, training_id: str | None = None, k: int = config.TOP_K) -> list[dict]:
    """Suala ən yaxın hissələri qaytarır. training_id verilərsə, yalnız həmin təlimdə və ümumi qaydalarda axtarır."""
    where = {"training_id": {"$in": [training_id, "general"]}} if training_id else None
    result = collection.query(query_embeddings=embed_texts([query], config.QUERY_PREFIX).tolist(),
                              n_results=k, where=where)
    return [{"id": i, "text": t, "metadata": m, "distance": d}
            for i, t, m, d in zip(result["ids"][0], result["documents"][0],
                                  result["metadatas"][0], result["distances"][0])]


# ---------- Axtarış alətlərinin məntiqi ----------
def find_trainings(query: str, limit: int = 3) -> list[dict]:
    """Təlimi ID, ad və ya mənaca yaxınlığa görə tapır (bu ardıcıllıqla)."""
    id_match = config.TRAINING_ID_RE.search(query)
    if id_match:
        found = TRAININGS_BY_ID.get(id_match.group(0))
        return [found] if found else []
    q = normalize(query)
    by_name = [r for r in records if q and (normalize(r["ad"]) in q or q in normalize(r["ad"]))]
    if by_name:
        return by_name[:limit]
    candidate_ids = dict.fromkeys(hit["metadata"]["training_id"] for hit in search_knowledge(query, k=8)
                                  if hit["metadata"]["training_id"] != "general")
    return [TRAININGS_BY_ID[tid] for tid in list(candidate_ids)[:limit] if tid in TRAININGS_BY_ID]


def training_info(query: str) -> list[dict]:
    """Tapılan təlimlərin dəqiq məlumatını qaytarır (ümumi qaydalar çıxarılır)."""
    return [{k: v for k, v in r.items() if k not in config.DROP_FIELDS} for r in find_trainings(query)]


def list_trainings(month: str | None = None) -> list[dict]:
    """Təlimlərin qısa siyahısı, istəyə görə ay üzrə."""
    return [{"id": r["id"], "ad": r["ad"], "baslama": r["baslama"], "qiymet_azn": r["qiymet_azn"]}
            for r in records if month is None or normalize(r["ay"]) == normalize(month)]


def format_dates(start: str, end: str | None) -> str:
    """2026-12-05 → '5 dekabr 2026'; eyni ayda → '12–13 yanvar 2027'."""
    d1 = date.fromisoformat(start[:10])
    d2 = date.fromisoformat(end[:10]) if end else d1
    if d1 == d2:
        return f"{d1.day} {AZ_MONTHS[d1.month - 1]} {d1.year}"
    if (d1.month, d1.year) == (d2.month, d2.year):
        return f"{d1.day}–{d2.day} {AZ_MONTHS[d1.month - 1]} {d1.year}"
    return f"{d1.day} {AZ_MONTHS[d1.month - 1]} – {d2.day} {AZ_MONTHS[d2.month - 1]} {d2.year}"


# ---------- Bazadan yükləmə ----------
def _num(value):
    number = float(value)
    return int(number) if number.is_integer() else number


def row_to_record(row: dict) -> dict:
    """Bazadakı sətri botun istifadə etdiyi formata çevirir."""
    fields = parse_fields(row.get("md_body") or "")
    rec = dict(row.get("data") or {})
    start = str(row["baslama"])[:10]
    rec.update({"id": row["id"], "ad": row["ad"], "baslama": start,
                "bitme": str(row["bitme"])[:10] if row.get("bitme") else start,
                "ay": row.get("ay") or AZ_MONTH_NAMES[int(start[5:7]) - 1],
                "qiymet_azn": _num(row["qiymet_azn"]),
                "ddt_bali": row.get("ddt_bali"), "max_istirakci": row.get("max_istirakci")})
    for key in ("telimci", "mekan", "sahalar"):
        if fields.get(MD_KEYS[key]):
            rec[key] = fields[MD_KEYS[key]]
    time_match = TIME_RE.search(fields.get(MD_KEYS["muddet"], ""))
    if time_match:
        rec["gunluk_saat"] = time_match.group(0)
    return rec


def key_facts(training_id: str) -> dict:
    """Dəyişəndə müştəriyə bildiriş göndərilməli olan əsas məlumatlar."""
    r, f = TRAININGS_BY_ID[training_id], parse_fields(md_trainings[training_id]["body"])
    return {"name": r["ad"], "date": format_dates(r["baslama"], r.get("bitme")),
            "price": f"{r['qiymet_azn']} AZN", "place": f.get(MD_KEYS["mekan"], ""),
            "duration": f.get(MD_KEYS["muddet"], ""), "trainer": f.get(MD_KEYS["telimci"], "")}


def load_general_sections() -> None:
    """Ümumi qaydalar bölməsini MD faylından oxuyur (bütün təlimlər üçün eynidir)."""
    if general_sections or not config.CATALOG_MD.exists():
        return
    _, general = parse_trainings(split_h2_sections(config.CATALOG_MD.read_text(encoding="utf-8")))
    general_sections.extend(general)


def reload_trainings(rebuild_index: bool = True):
    """Aktiv təlimləri bazadan yenidən yükləyir.

    Qaytarır: (yeni ID-lər, çıxan ID-lər, dəyişən təlimlər {id: {sahə: (köhnə, yeni)}}, problemlər).
    """
    global collection
    load_general_sections()
    old = {tid: key_facts(tid) for tid in list(TRAININGS_BY_ID) if tid in md_trainings}
    rows = db.sb.table("trainings").select("*").eq("is_active", True).order("baslama").execute().data
    new_records, new_md, skipped = [], {}, []
    for row in rows:
        if not row.get("md_body"):
            skipped.append(f"{row['id']} (md_body boşdur)")
            continue
        new_records.append(row_to_record(row))
        new_md[row["id"]] = {"name": row["ad"], "body": row["md_body"]}

    records[:] = new_records
    md_trainings.clear(); md_trainings.update(new_md)
    TRAININGS_BY_ID.clear(); TRAININGS_BY_ID.update({str(r["id"]): r for r in records})
    MONTHS[:] = list(dict.fromkeys(r["ay"] for r in records))

    if rebuild_index or collection is None:
        chunks = []
        for tid, t in md_trainings.items():
            try:
                chunks += build_training_chunks(tid, t)
            except ValueError as error:
                skipped.append(f"{tid} (RAG: {error})")
        for section in general_sections[:1]:
            chunks += build_general_chunks(section)
        collection = build_index(chunks)

    new_ids = [t for t in TRAININGS_BY_ID if t not in old]
    removed = [t for t in old if t not in TRAININGS_BY_ID]
    changes = {}
    for tid in TRAININGS_BY_ID:
        if tid in old:
            facts = key_facts(tid)
            diff = {k: (old[tid][k], facts[k]) for k in facts if old[tid][k] != facts[k]}
            if diff:
                changes[tid] = diff
    return new_ids, removed, changes, skipped
