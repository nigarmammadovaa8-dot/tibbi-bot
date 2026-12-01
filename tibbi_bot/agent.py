"""Agent: alətlər (JSON schema), agent dövrü, qısamüddətli yaddaş.

Dövr: model alət istəyir → kod aləti işlədir → nəticə modelə qayıdır → model cavab yazır.
Hesablamalar (yer sayı, qiymət cəmi) modelə yox, koda tapşırılır.
"""
import json
import time

from openai import OpenAI, RateLimitError

from . import catalog, config, db
from .i18n import FALLBACK, LANG_NAMES
from .prompts import AGENT_SYSTEM_PROMPT

client = OpenAI(base_url=config.OPENROUTER_URL, api_key=config.OPENROUTER_API_KEY)
MODEL = config.MODEL          # qiymətləndirmədə başqa modellə əvəz olunur

TOOLS = [
    {"type": "function", "function": {
        "name": "get_training_info",
        "description": "Təlimin dəqiq məlumatını qaytarır. Təlimin ID-si, adı və ya təsviri ilə axtarılır.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Təlimin ID-si, adı və ya qısa təsviri"}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "search_knowledge",
        "description": "Təlimlərin proqramı, qaydaları, qeydiyyat və ləğv şərtləri üzrə mətn axtarışı.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Axtarış sualı"},
            "training_id": {"type": "string", "description": "Təlimin ID-si (məsələn TLM-2027-01-1), məlumdursa"}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "list_trainings",
        "description": "Təlimlərin qısa siyahısını qaytarır (ID, ad, başlama tarixi, qiymət).",
        "parameters": {"type": "object", "properties": {
            "month": {"type": "string", "description": "Ayın adı, məsələn Yanvar. Boş qalarsa bütün təlimlər."}}}}},
    {"type": "function", "function": {
        "name": "check_seats",
        "description": "Təlimdə neçə boş yer qaldığını bazadan hesablayır. Müştəri yer olub-olmadığını soruşanda istifadə et.",
        "parameters": {"type": "object", "properties": {
            "training_id": {"type": "string", "description": "Təlimin ID-si, məsələn TLM-2027-01-1. Bilinmirsə, əvvəlcə get_training_info çağır."}},
            "required": ["training_id"]}}},
    {"type": "function", "function": {
        "name": "calculate_price",
        "description": "Bir və ya bir neçə təlimin ümumi qiymətini nəfər sayı ilə kodla hesablayır. Qiymətləri heç vaxt özün toplama.",
        "parameters": {"type": "object", "properties": {
            "training_ids": {"type": "array", "items": {"type": "string"}, "description": "Təlim ID-ləri"},
            "people": {"type": "integer", "minimum": 1, "description": "Nəfər sayı (standart: 1)"}},
            "required": ["training_ids"]}}},
    {"type": "function", "function": {
        "name": "handoff_to_team",
        "description": "Söhbəti komandaya ötürür: şikayət, mübahisə, tibbi məsləhət və ya cavabı bilinməyən sual.",
        "parameters": {"type": "object", "properties": {
            "reason": {"type": "string", "description": "Ötürmə səbəbi, bir cümlə"}},
            "required": ["reason"]}}},
]


def tool_check_seats(args: dict) -> dict:
    tid = str(args["training_id"]).strip().upper()
    r = catalog.TRAININGS_BY_ID.get(tid)
    if not r:
        return {"error": f"{tid} ID-li təlim tapılmadı"}
    return {"training_id": tid, "ad": r["ad"], "max": r["max_istirakci"],
            "registered": len(db.active_registrations(tid)), "free": db.free_seats(r),
            "waiting_list": len(db.waiting_list(tid))}


def tool_calculate_price(args: dict) -> dict:
    people = max(int(args.get("people") or 1), 1)
    items, missing = [], []
    for raw in args.get("training_ids") or []:
        tid = str(raw).strip().upper()
        if tid in catalog.TRAININGS_BY_ID:
            items.append({"training_id": tid, "ad": catalog.TRAININGS_BY_ID[tid]["ad"],
                          "price_azn": catalog.TRAININGS_BY_ID[tid]["qiymet_azn"]})
        else:
            missing.append(tid)
    return {"items": items, "people": people, "missing": missing,
            "total_azn": round(sum(i["price_azn"] for i in items) * people, 2)}


TOOL_FUNCTIONS = {
    "get_training_info": lambda args: catalog.training_info(args["query"])[:config.MAX_FACT_TRAININGS],
    "search_knowledge": lambda args: [{"id": h["id"], "text": h["text"]}
                                      for h in catalog.search_knowledge(args["query"], args.get("training_id") or None)],
    "list_trainings": lambda args: catalog.list_trainings(args.get("month") or None),
    "check_seats": tool_check_seats,
    "calculate_price": tool_calculate_price,
}


def execute_tool(call, question: str) -> str:
    """Modelin istədiyi aləti işlədir; xəta olsa, modelə xətanın mətnini qaytarır."""
    try:
        args = json.loads(call.function.arguments or "{}")
        if call.function.name == "handoff_to_team":
            result = db.log_handoff(question, args["reason"])
        else:
            result = TOOL_FUNCTIONS[call.function.name](args)
    except (KeyError, ValueError, TypeError) as error:
        result = {"error": f"{type(error).__name__}: {error}"}
    return json.dumps(result, ensure_ascii=False)


def next_message(messages: list[dict]):
    """Modeldən növbəti mesajı alır. Boş cavabda təkrar cəhd edir."""
    for attempt in range(1, config.ANSWER_RETRIES + 1):
        choice = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOLS, tool_choice="auto",
            max_tokens=config.ANSWER_MAX_TOKENS, temperature=config.TEMPERATURE,
        ).choices[0]
        if choice.message.tool_calls or (choice.message.content or "").strip():
            return choice.message
        if attempt < config.ANSWER_RETRIES:
            time.sleep(config.RETRY_DELAY_SEC * attempt)
    raise ValueError(f"Model {config.ANSWER_RETRIES} cəhddə boş cavab qaytardı (finish_reason={choice.finish_reason})")


def run_agent(question: str, history: list[dict] | None = None) -> dict:
    """Agent dövrü. Qaytarır: {'answer', 'tools_used', 'handoff'}."""
    messages = [{"role": "system", "content": AGENT_SYSTEM_PROMPT}, *(history or []),
                {"role": "user", "content": question}]
    used = []
    for _ in range(config.MAX_TOOL_ROUNDS):
        message = next_message(messages)
        if not message.tool_calls:
            return {"answer": message.content.strip(), "tools_used": used, "handoff": "handoff_to_team" in used}
        messages.append({"role": "assistant", "content": message.content or "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in message.tool_calls]})
        for call in message.tool_calls:
            used.append(call.function.name)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": execute_tool(call, question)})
    raise RuntimeError(f"Alət dövrü {config.MAX_TOOL_ROUNDS} addımda bitmədi, çağırılan alətlər: {used}")


class Conversation:
    """Bir müştərinin söhbəti: son mesajları saxlayır (qısamüddətli yaddaş)."""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.history: list[dict] = []

    def ask(self, question: str) -> dict:
        result = run_agent(question, history=self.history)
        self.history += [{"role": "user", "content": question}, {"role": "assistant", "content": result["answer"]}]
        self.history = self.history[-config.MAX_HISTORY_MESSAGES:]
        db.log_conversation(self.session_id, question, result)
        return result


SESSIONS: dict[str, Conversation] = {}


def get_conversation(session_id: str) -> Conversation:
    if session_id not in SESSIONS:
        SESSIONS[session_id] = Conversation(session_id)
    return SESSIONS[session_id]


def safe_ask(session_id: str, question: str, lang: str = "az") -> dict:
    """Botdan çağırılır. Model işləməsə (limit, xəta, addım limiti), çökmür: sualı komandaya ötürür."""
    try:
        return get_conversation(session_id).ask(f"(Cavab dili: {LANG_NAMES[lang]})\n{question}")
    except RateLimitError:
        reason = "model limiti doldu"
    except Exception as error:
        reason = f"xəta: {type(error).__name__}"
    db.log_handoff(question, reason)
    return {"answer": FALLBACK[lang], "tools_used": [], "handoff": True}
