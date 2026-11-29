"""Aylıq hesabat: bütün rəqəmlər bazadan kodla hesablanır."""
import re
from collections import Counter, defaultdict
from datetime import datetime

from . import catalog, config, db
from .textutil import normalize


def _areas(value) -> list[str]:
    items = value if isinstance(value, list) else re.split(r"[,;]", str(value or ""))
    return [a.strip() for a in items if a and a.strip()]


def _all_trainings() -> dict:
    """Bütün təlimlər (ləğv olunanlar da), sahələri ilə."""
    info = {}
    for r in db.sb.table("trainings").select("id, ad, data, md_body").execute().data:
        fields = catalog.parse_fields(r.get("md_body") or "")
        areas = fields.get(catalog.MD_KEYS["sahalar"]) or (r.get("data") or {}).get("sahalar")
        info[r["id"]] = {"ad": r["ad"], "areas": _areas(areas)}
    return info


def month_bounds(month: str | None = None, year=None):
    now = datetime.now(config.BAKU)
    if month:
        m = next((i + 1 for i, n in enumerate(catalog.AZ_MONTH_NAMES) if normalize(n) == normalize(month)), None)
        if m is None:
            raise ValueError(f"Ay tanınmadı: «{month}». Nümunə: /hesabat Noyabr 2026")
    else:
        m = now.month
    y = int(year) if year else now.year
    start = datetime(y, m, 1, tzinfo=config.BAKU)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=config.BAKU)
    return start, end, f"{catalog.AZ_MONTH_NAMES[m - 1]} {y}"


def build_report(month: str | None = None, year=None) -> str:
    start, end, title = month_bounds(month, year)

    def rows(table, cols="*"):
        return (db.sb.table(table).select(cols).gte("created_at", start.isoformat())
                .lt("created_at", end.isoformat()).limit(5000).execute().data)

    events, regs = rows("events"), rows("registrations")
    convs, handoffs = rows("conversations", "session"), rows("handoffs", "question, reason")
    info = _all_trainings()

    users = ({e["telegram_user_id"] for e in events} | {r["telegram_user_id"] for r in regs}
             | {int(c["session"]) for c in convs if str(c["session"]).lstrip("-").isdigit()})

    t_users, t_views, t_regs = defaultdict(set), Counter(), Counter()
    for e in events:
        if e["event"] == "view" and e.get("training_id"):
            t_users[e["training_id"]].add(e["telegram_user_id"])
            t_views[e["training_id"]] += 1
    for r in regs:
        t_users[r["training_id"]].add(r["telegram_user_id"])
        t_regs[r["training_id"]] += 1

    a_users, a_views, a_regs, a_name = defaultdict(set), Counter(), Counter(), {}
    for tid, people in t_users.items():
        for area in info.get(tid, {}).get("areas") or ["Digər"]:
            key = normalize(area)
            a_name.setdefault(key, area)
            a_users[key] |= people
            a_views[key] += t_views[tid]
            a_regs[key] += t_regs[tid]

    def top(users_map, views, regs_count, name_of, limit=10):
        order = sorted(users_map, key=lambda k: (len(users_map[k]), views[k], regs_count[k]), reverse=True)[:limit]
        return [f"{i}. {name_of(k)} — {len(users_map[k])} nəfər ({views[k]} baxış, {regs_count[k]} qeydiyyat)"
                for i, k in enumerate(order, 1)] or ["—"]

    unanswered = [h["question"] for h in handoffs if h.get("reason") != "müştəri operator istədi"]
    lines = [f"📊 Aylıq hesabat — {title}", "",
             f"👥 Botdan istifadə edən: {len(users)} nəfər",
             f"👁 Təlim kartına baxış: {sum(t_views.values())}",
             f"📝 Qeydiyyat: {len(regs)} (ödəniş təsdiqlənib: {sum(r['status'] in config.PAID_OK for r in regs)}, "
             f"ləğv: {sum(r['status'] in config.CANCELLED_ALL for r in regs)})",
             f"💬 Bota verilən sual: {len(convs)} (komandaya ötürülən: {len(unanswered)})", "",
             "🔥 Ən çox maraq göstərilən sahələr:",
             *top(a_users, a_views, a_regs, lambda k: a_name[k]), "",
             "🏆 Ən çox maraq göstərilən təlimlər:",
             *top(t_users, t_views, t_regs, lambda k: info.get(k, {}).get("ad", k)), "",
             "❓ Cavab verilə bilməyən suallar (son 5):",
             *([f"- {q[:120]}" for q in unanswered[-5:]] or ["—"])]
    return "\n".join(lines)
