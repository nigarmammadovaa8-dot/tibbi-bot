"""Supabase bazası ilə iş: qeydiyyatlar, ötürmələr, söhbət jurnalı, hadisələr.

Bot server tərəfində secret key ilə işləyir; cədvəllərdə RLS açıqdır (bax: supabase/schema.sql).
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from supabase import create_client

from . import config

sb = create_client(config.SUPABASE_URL, config.SUPABASE_KEY)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- Lokal loq faylları ----------
def append_jsonl(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------- Qeydiyyatlar ----------
def all_registrations() -> list[dict]:
    return sb.table("registrations").select("*").order("created_at").execute().data


def insert_registration(record: dict) -> None:
    sb.table("registrations").insert(record).execute()


def get_registration(reg_id: str) -> dict | None:
    rows = sb.table("registrations").select("*").eq("id", reg_id).execute().data
    return rows[0] if rows else None


def update_registration(reg_id: str, **changes) -> None:
    sb.table("registrations").update(changes).eq("id", reg_id).execute()


def active_registrations(training_id: str) -> list[dict]:
    return (sb.table("registrations").select("*").eq("training_id", training_id)
            .in_("status", list(config.ACTIVE_STATUSES)).execute().data)


def user_regs(user_id: int, statuses: set) -> list[dict]:
    return (sb.table("registrations").select("*").eq("telegram_user_id", user_id)
            .in_("status", list(statuses)).order("created_at").execute().data)


# ---------- Gözləmə siyahısı ----------
WAIT_ACTIVE = ("gözləyir", "təklif göndərildi")


def active_offers(training_id: str) -> list[dict]:
    """Yer təklif olunmuş, hələ qeydiyyatdan keçməmiş şəxslər (yer onlar üçün saxlanılır)."""
    return (sb.table("waitlist").select("*").eq("training_id", training_id)
            .eq("status", "təklif göndərildi").execute().data)


def waiting_list(training_id: str) -> list[dict]:
    return (sb.table("waitlist").select("*").eq("training_id", training_id)
            .eq("status", "gözləyir").order("id").execute().data)


def free_seats(training: dict, exclude_user: int | None = None) -> int:
    """Boş yer = maksimum − aktiv qeydiyyatlar − başqalarına saxlanılan təkliflər."""
    taken = len(active_registrations(str(training["id"])))
    reserved = sum(o["telegram_user_id"] != exclude_user for o in active_offers(str(training["id"])))
    return max((training.get("max_istirakci") or 0) - taken - reserved, 0)


# ---------- Loqlar ----------
def log_handoff(question: str, reason: str) -> dict:
    """Komandaya ötürülən sualı fayla və bazaya yazır."""
    append_jsonl(config.HANDOFF_LOG, {"time": now_iso(), "question": question, "reason": reason})
    try:
        sb.table("handoffs").insert({"question": question, "reason": reason}).execute()
    except Exception as error:
        print("Ötürmə bazaya yazılmadı:", error)
    return {"status": "komandaya ötürüldü"}


def log_conversation(session_id: str, question: str, result: dict) -> None:
    """Hər sual-cavabı söhbət jurnalına yazır (hesabat və qiymətləndirmə üçün)."""
    record = {"time": now_iso(), "session": session_id, "question": question,
              "answer": result["answer"], "tools_used": result["tools_used"], "handoff": result["handoff"]}
    append_jsonl(config.CONVERSATION_LOG, record)
    try:
        sb.table("conversations").insert({
            "created_at": record["time"], "session": session_id, "question": question,
            "answer": record["answer"], "tools_used": record["tools_used"], "handoff": record["handoff"]}).execute()
    except Exception as error:
        print("Söhbət bazaya yazılmadı:", error)


def log_event(user_id: int, event: str, training_id: str | None = None) -> None:
    """Müştərinin hərəkətini qeyd edir (yalnız istifadəçi ID-si və təlim ID-si)."""
    try:
        sb.table("events").insert({"telegram_user_id": user_id, "event": event, "training_id": training_id}).execute()
    except Exception as error:
        print("Hadisə yazılmadı:", error)
