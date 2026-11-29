"""Təlim məzmununun RU/EN tərcüməsi: bir dəfə model ilə tərcümə olunur, Supabase-də saxlanılır.

Tərcümə strukturlu JSON cavabla alınır: {"ru": {AzSahə: dəyər}, "en": {...}}.
"""
import json

from openai import RateLimitError

from . import agent, catalog, config, db
from .prompts import TRANSLATION_SYSTEM_PROMPT

TRANSLATIONS: dict[str, dict] = {}


def _ask_json(payload: dict) -> dict:
    text = agent.client.chat.completions.create(
        model=agent.MODEL, temperature=0.1, max_tokens=6000,
        messages=[{"role": "system", "content": TRANSLATION_SYSTEM_PROMPT},
                  {"role": "user", "content": "Translate the values (keep keys unchanged). Output format: "
                                              '{"ru": {...}, "en": {...}}\n\n' + json.dumps(payload, ensure_ascii=False)}],
    ).choices[0].message.content or ""
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(text)


def load_translations() -> dict:
    rows = db.sb.table("trainings").select("id, translations").execute().data
    TRANSLATIONS.clear()
    TRANSLATIONS.update({r["id"]: r["translations"] for r in rows if r.get("translations")})
    return TRANSLATIONS


def translate_batch(limit: int = 30) -> int:
    """Hələ tərcümə olunmamış təlimləri tərcümə edir. Limit dolanda dayanır."""
    load_translations()
    todo = [tid for tid in catalog.md_trainings if tid not in TRANSLATIONS][:limit]
    count = 0
    for tid in todo:
        fields = {k: v for k, v in catalog.parse_fields(catalog.md_trainings[tid]["body"]).items()
                  if k != config.CONDUCT_LABEL}
        try:
            result = _ask_json(fields)
            if not all(isinstance(result.get(l), dict) for l in ("ru", "en")):
                raise ValueError("format səhvdir")
            for l in ("ru", "en"):                       # model sahə adlarını dəyişibsə, Azərbaycan adlarını bərpa et
                values = list(result[l].values())
                if set(result[l]) != set(fields) and len(values) == len(fields):
                    result[l] = dict(zip(fields.keys(), values))
            db.sb.table("trainings").update({"translations": result}).eq("id", tid).execute()
            count += 1
            print(f"✓ {tid}")
        except RateLimitError:
            print("Gündəlik limit doldu. Sabah davam et.")
            break
        except Exception as error:
            print(f"✗ {tid}: {error}")
    if not config.GENERAL_RULES_TR.exists() and catalog.md_trainings:      # ümumi qaydalar: bir dəfə
        try:
            rules = catalog.parse_fields(next(iter(catalog.md_trainings.values()))["body"]).get(config.CONDUCT_LABEL, "")
            config.GENERAL_RULES_TR.write_text(json.dumps(_ask_json({"rules": rules}), ensure_ascii=False), encoding="utf-8")
            print("✓ ümumi qaydalar")
        except Exception as error:
            print("✗ ümumi qaydalar:", error)
    load_translations()
    print(f"Bu dəfə: {count} | Cəmi tərcümə olunub: {len(TRANSLATIONS)}/{len(catalog.md_trainings)}")
    return count


def tr_field(training_id: str, lang: str, label: str, default: str) -> str:
    """Sahənin tərcüməsi; model sahə adlarını dəyişibsə, sıraya görə uyğunlaşdırır."""
    if lang == "az":
        return default
    data = (TRANSLATIONS.get(training_id) or {}).get(lang) or {}
    if label in data:
        return data[label] or default
    labels = [k for k in catalog.parse_fields(catalog.md_trainings[training_id]["body"]) if k != config.CONDUCT_LABEL]
    values = list(data.values())
    if label in labels and len(values) == len(labels):
        return values[labels.index(label)] or default
    return default


def name_for(training_id: str, lang: str) -> str:
    return tr_field(training_id, lang, "Təlimin adı", catalog.md_trainings[training_id]["name"])


def general_rules(lang: str, default: str) -> str:
    if lang != "az" and config.GENERAL_RULES_TR.exists():
        data = json.loads(config.GENERAL_RULES_TR.read_text(encoding="utf-8"))
        return (data.get(lang) or {}).get("rules", default)
    return default
