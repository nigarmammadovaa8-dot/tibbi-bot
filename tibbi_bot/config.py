"""Layihənin parametrləri.

Gizli açarlar koda yazılmır: .env faylından və ya mühit dəyişənlərindən oxunur.
.env faylının yeri TIBBI_ENV_FILE mühit dəyişəni ilə dəyişdirilə bilər (məs. Colab-da Drive-dakı fayl).
"""
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(os.environ.get("TIBBI_ENV_FILE", ROOT / ".env"))


def _env(name: str, default=None, required: bool = False):
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(f"{name} təyin olunmayıb (.env faylına bax)")
    return value


# ---------- Açarlar və xarici xidmətlər ----------
OPENROUTER_API_KEY = _env("OPENROUTER_API_KEY", required=True)
OPENROUTER_URL = "https://openrouter.ai/api/v1"
MODEL = _env("MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
TELEGRAM_TOKEN = _env("TELEGRAM_TOKEN")                      # yalnız bot üçün lazımdır
SUPABASE_URL = _env("SUPABASE_URL", required=True).strip().rstrip("/").removesuffix("/rest/v1")
SUPABASE_KEY = _env("SUPABASE_KEY", required=True)
ADMIN_CHAT_ID = int(_env("ADMIN_CHAT_ID")) if _env("ADMIN_CHAT_ID") else None

# ---------- Afişa və post ----------
BOT_LINK = _env("BOT_LINK", "t.me/BOTUN_ADI")
CONTACT_PHONE = _env("CONTACT_PHONE", "+994 00 000 00 00")   # nümunə (fake)
CONTACT_EMAIL = _env("CONTACT_EMAIL", "info@example.com")    # nümunə (fake)
CONTACT_SITE = _env("CONTACT_SITE", "www.example.com")       # nümunə (fake)
POSTER_TEMPLATE = Path(_env("POSTER_TEMPLATE", ROOT / "assets" / "afisa_sablon.png"))
FONTS_DIR = Path(_env("FONTS_DIR", ROOT / "assets" / "fonts"))
POSTER_WIDTH = 2160                                          # yüksək keyfiyyət üçün iş ölçüsü (px)

# ---------- Fayllar ----------
DATA_DIR = Path(_env("DATA_DIR", ROOT / "data"))             # nümunə data (repozitoriyada)
RUNTIME_DIR = Path(_env("RUNTIME_DIR", ROOT / "runtime"))    # loqlar, vektor bazası (repozitoriyada deyil)
CATALOG_JSON = DATA_DIR / "telimler_2027.json"
CATALOG_MD = DATA_DIR / "telimler_2027.md"
DB_DIR = RUNTIME_DIR / "chroma"
LOG_DIR = RUNTIME_DIR / "logs"
HANDOFF_LOG = LOG_DIR / "handoffs.jsonl"
CONVERSATION_LOG = LOG_DIR / "conversations.jsonl"
EVAL_LOG = LOG_DIR / "eval_log.jsonl"
GENERAL_RULES_TR = RUNTIME_DIR / "general_rules_tr.json"
for _dir in (RUNTIME_DIR, DB_DIR, LOG_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# ---------- RAG ----------
EMBED_MODEL = "intfloat/multilingual-e5-base"
QUERY_PREFIX, PASSAGE_PREFIX = "query: ", "passage: "
EMBED_BATCH = 32
TOP_K = 4
COLLECTION_NAME = "telimler"

# ---------- Agent ----------
MAX_FACT_TRAININGS = 4          # bir alət çağırışında ən çox neçə təlim qaytarılır
ANSWER_MAX_TOKENS = 1500        # bir model cavabının token limiti
ANSWER_RETRIES = 3              # boş cavabda təkrar cəhd sayı
RETRY_DELAY_SEC = 3
TEMPERATURE = 0.2
MAX_TOOL_ROUNDS = 4             # agent dövrünün maksimum addım sayı (sonsuz dövrün qarşısı)
MAX_HISTORY_MESSAGES = 8        # qısamüddətli yaddaş: son 4 sual-cavab cütü
SHOW_STEPS = _env("SHOW_STEPS", "1") == "1"   # agentin addımları (alətlər) istifadəçiyə göstərilsin

# ---------- Vaxt ----------
BAKU = ZoneInfo("Asia/Baku")
REMINDER_HOUR = 10
PAYMENT_REMINDER_AFTER_HOURS = 24
WAITLIST_OFFER_HOURS = 24       # gözləmə siyahısından təklif olunan yer neçə saat saxlanılır

# ---------- Kataloqun (MD) quruluşu ----------
TRAINING_ID_RE = re.compile(r"TLM-\d{4}-\d{2}-\d+")
H2_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
TRAINING_TITLE_RE = re.compile(r"^(TLM-[\w-]+)\s+—\s+(.+)$")
FIELD_LINE_RE = re.compile(r"^- \*\*(.+?):\*\*\s*(.*)$")
LABELS = {
    "trainer": "Təlimçi (kim tərəfindən keçirilir)",
    "specialties": "Aid olduğu tibb sahələri/həkim ixtisasları",
    "description": "Təsvir",
    "program": "Proqram",
    "rule": "Təlimə xas qayda",
    "terms": "Qeydiyyat və ləğv şərtləri",
}
CONDUCT_LABEL = "Ümumi davranış qaydaları (təlimin keçirildiyi müəssisədə)"
GENERAL_PREFIX = "Ümumi qaydalar (bütün təlimlər üçün)"
DROP_FIELDS = ("umumi_qaydalar",)

# ---------- Qeydiyyat statusları ----------
ACTIVE_STATUSES = {"qeydiyyatdan keçdi", "çek göndərdi", "çek rədd edildi", "ödəniş təsdiqləndi",
                   "məlumat göndərildi", "ləğv tələbi"}
UNPAID_STATUSES = {"qeydiyyatdan keçdi", "çek rədd edildi"}          # ləğvdə dərhal bağlanır
AWAITING_PAYMENT = {"qeydiyyatdan keçdi", "çek rədd edildi"}
PAID_STATUSES = {"ödəniş təsdiqləndi", "məlumat göndərildi"}
PAID_LIKE = {"çek göndərdi", "ödəniş təsdiqləndi", "məlumat göndərildi", "ləğv tələbi"}
PAID_OK = {"ödəniş təsdiqləndi", "məlumat göndərildi", "iştirak etdi", "rəy verdi"}
CANCELLED_ALL = {"ləğv edildi", "ləğv təsdiqləndi", "geri ödənildi", "təlim ləğv edildi"}
