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
    cols = "id, ad, baslama, qiymet_azn, max_istirakci, data, md_body"
    for r in db.sb.table("trainings").select(cols).execute().data:
        fields = catalog.parse_fields(r.get("md_body") or "")
        data = r.get("data") or {}
        areas = fields.get(catalog.MD_KEYS["sahalar"]) or data.get("sahalar")
        certificate = str(fields.get("Sertifikat") or data.get("sertifikat") or "")
        info[r["id"]] = {"ad": r["ad"], "areas": _areas(areas), "baslama": str(r["baslama"])[:10],
                         "price": float(r["qiymet_azn"] or 0), "max": r.get("max_istirakci") or 0,
                         "trainer": fields.get(catalog.MD_KEYS["telimci"]) or data.get("telimci") or "—",
                         "certificate": normalize(certificate).startswith(("bəli", "beli", "true", "var", "yes"))}
    return info


ENROLLED = config.ACTIVE_STATUSES | {"iştirak etdi", "rəy verdi"}


def _training_section(info: dict, start, end) -> list[str]:
    """Bu ayda başlayan təlimlər: doluluq, gəlir, ləğv, populyar təlimçilər, sertifikat siyahısı."""
    month_ids = [tid for tid, t in info.items() if start.date().isoformat() <= t["baslama"] < end.date().isoformat()]
    if not month_ids:
        return ["📈 Bu ayda başlayan təlim yoxdur."]
    regs = db.sb.table("registrations").select("training_id, full_name, status").in_("training_id", month_ids).execute().data
    by_training = defaultdict(list)
    for r in regs:
        by_training[r["training_id"]].append(r)

    lines, trainers, certificates, total_revenue = ["📈 Bu ayda başlayan təlimlər:"], Counter(), [], 0.0
    for tid in sorted(month_ids, key=lambda t: info[t]["baslama"]):
        t, items = info[tid], by_training[tid]
        enrolled = sum(r["status"] in ENROLLED for r in items)
        paid = [r for r in items if r["status"] in config.PAID_OK]
        cancelled = sum(r["status"] in config.CANCELLED_ALL for r in items)
        revenue = len(paid) * t["price"]
        total_revenue += revenue
        fill = round(100 * enrolled / t["max"]) if t["max"] else 0
        trainers[t["trainer"]] += enrolled
        waiting = len(db.waiting_list(tid))
        lines.append(f"- {t['ad']} ({t['baslama']}): qeydiyyat {enrolled}/{t['max']} ({fill}%), "
                     f"ödəniş {len(paid)}, gəlir {revenue:g} AZN, ləğv {cancelled}, gözləmə {waiting}")
        if t["certificate"] and paid:
            certificates.append(f"- {t['ad']}: " + ", ".join(r["full_name"] for r in paid))
    lines.append(f"💰 Ümumi gəlir (təsdiqlənmiş ödənişlər): {total_revenue:g} AZN")
    lines += ["", "👨‍⚕️ Ən populyar təlimçilər:"]
    lines += [f"{i}. {name} — {n} iştirakçı" for i, (name, n) in enumerate(trainers.most_common(5), 1)] or ["—"]
    lines += ["", "🎓 Sertifikat alacaqlar (ödənişi təsdiqlənənlər):"] + (certificates or ["—"])
    return lines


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
             *([f"- {q[:120]}" for q in unanswered[-5:]] or ["—"]), "",
             *_training_section(info, start, end)]
    return "\n".join(lines)
