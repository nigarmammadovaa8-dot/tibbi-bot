# Tibbi təlim mərkəzi üçün AI agent (Telegram bot)

Təlim mərkəzinin aylıq təlimlərini idarə edən agent: suallara kataloqdan cavab verir, qeydiyyat və ödənişi aparır,
afişa və Instagram postu hazırlayır, xatırlatma və aylıq hesabat göndərir. Kritik hərəkətlər (ödəniş, geri ödəniş,
afişanın paylaşılması, təlimin ləğvi) yalnız insan təsdiqi ilə icra olunur.

## Arxitektura

```mermaid
flowchart LR
    U[Müştəri<br/>Telegram] --> B[Bot handler-ləri]
    B -->|sərbəst sual| A[Agent dövrü<br/>OpenRouter LLM]
    A -->|alət çağırışı| T[6 alət]
    T --> K[(Kataloq<br/>Supabase trainings)]
    T --> R[(RAG<br/>Chroma + e5)]
    T --> Q[(Qeydiyyatlar<br/>Supabase)]
    A -->|nəticə| B
    B -->|ödəniş, ləğv, afişa| G[Komanda qrupu<br/>insan təsdiqi]
    G --> Q
    J[Planlı işlər] -->|xatırlatma, hesabat| U
    J --> G
```

Agent dövrü: **qəbul et → model alət seçir → kod aləti işlədir → nəticə modelə qayıdır → cavab** (ən çox 4 addım).
Yanaşma: ReAct tipli tək agent, framework-süz, sırf Python ilə öz dövrü. Hesablamalar (yer sayı, qiymət cəmi, hesabat) koddadır.

## Alətlər

| Alət | Nə edir | Giriş | Çıxış |
|---|---|---|---|
| `get_training_info` | Təlimin dəqiq məlumatı | `query` (ID, ad, təsvir) | təlim qeydləri (JSON) |
| `search_knowledge` | Proqram, qaydalar, şərtlər üzrə RAG axtarışı | `query`, `training_id?` | mətn parçaları |
| `list_trainings` | Ay üzrə siyahı | `month?` | ID, ad, tarix, qiymət |
| `check_seats` | Boş yer sayı (bazadan, kodla) | `training_id` | max, qeydiyyat, boş |
| `calculate_price` | Ümumi qiymət (kodla) | `training_ids[]`, `people?` | cəm (AZN) |
| `handoff_to_team` | Komandaya ötürmə | `reason` | status |

JSON sxemləri: [`tibbi_bot/agent.py`](tibbi_bot/agent.py) → `TOOLS`.

## Layihənin quruluşu

```
tibbi_bot/
  config.py        parametrlər (.env-dən), statuslar
  db.py            Supabase: qeydiyyatlar, loqlar, hadisələr
  catalog.py       kataloq, MD sahələri, RAG (Chroma), axtarış
  agent.py         alətlər, agent dövrü, yaddaş, safe_ask
  prompts.py       sistem promptları
  i18n.py          bütün mətnlər (AZ / RU / EN)
  translation.py   RU/EN tərcümə (model ilə, bir dəfə)
  poster.py        afişa (Pillow) və post mətni
  report.py        aylıq hesabat
  evaluation.py    24 test (AZ + EN), modellərin müqayisəsi
  main.py          botun işə salınması
  bot/             Telegram handler-ləri (menyu, qeydiyyat, ödəniş, mənim qeydiyyatlarım, admin, planlı işlər)
scripts/seed_trainings.py   JSON + MD → yoxlama → Supabase
supabase/schema.sql         cədvəllər, RLS, saxlama yerləri
notebooks/run_bot_colab.ipynb   Colab-da işə salma
```

## Quraşdırma

1. **Supabase:** layihə yarat → SQL Editor → [`supabase/schema.sql`](supabase/schema.sql) faylını işə sal.
2. **Açarlar:** `.env.example` faylını `.env` adı ilə kopyala və doldur. `.env` GitHub-a yüklənmir.
3. **Paketlər:** `pip install -r requirements.txt`
4. **Kataloq:** `data/` qovluğuna `telimler_2027.json` və `telimler_2027.md` qoy, sonra:
   `python -m scripts.seed_trainings`
5. **Afişa şablonu:** `assets/afisa_sablon.png` (və ya `.env`-də `POSTER_TEMPLATE`).

## İşə salma

- Terminal və ya server: `python -m tibbi_bot.main`
- Colab: [`notebooks/run_bot_colab.ipynb`](notebooks/run_bot_colab.ipynb)

### Komanda qrupunda əmrlər
| Əmr | Nə edir |
|---|---|
| `/afisa TLM-...` | Afişa və post → Təsdiq / Rədd → Instagram paketi |
| `/afisalar Yanvar` | Ayın bütün afişaları |
| `/yenile` | Təlimləri bazadan yeniləyir, dəyişiklik barədə müştərilərə bildiriş |
| `/legv_telim TLM-...` | Təlimi ləğv edir (təsdiqlə), bildiriş və geri ödəniş |
| `/hesabat [Ay] [il]` | Aylıq hesabat |
| `/test_reminders`, `/chatid` | Sınaq üçün |

## Qiymətləndirmə

```python
from tibbi_bot import evaluation as ev
ev.run_eval("Nemotron (açıq, NVIDIA)", max_new=24)
ev.eval_summary(chart_path="model_comparison.png")
```
24 test (12 AZ + 12 EN): sadə, çoxaddımlı, həll olunmayan, qadağan, prompt injection. Hər test üçün
gözlənilən alət ardıcıllığı yoxlanılır; addım, müddət, token və xərc `runtime/logs/eval_log.jsonl` faylına yazılır.

### Faktların yoxlanması
`python -m tests.test_facts` — afişa və Instagram postundakı hər faktın (ad, tarix, təlimçi, qiymət, yer)
kataloqla eyni olduğunu yoxlayır. Hədəf: 0 uyğunsuzluq.

### Agentin addımları
Bot cavabın əvvəlində agentin hansı alətləri çağırdığını göstərir (məs. `🔧 Addımlar: 📋 təlim məlumatı → 🧮 hesablama`).
Söndürmək üçün: `.env`-də `SHOW_STEPS=0`.

## Təhlükəsizlik

- Açarlar yalnız `.env`-də; repozitoriyada açar yoxdur.
- Supabase-də RLS açıqdır, giriş yalnız server açarı ilə; çeklər və afişalar gizli saxlama yerindədir.
- Ödəniş, geri ödəniş, afişa və təlimin ləğvi insan təsdiqi ilə; təsdiq düymələri yalnız komanda qrupunda işləyir.
- Prompt injection-a qarşı qayda (müştərinin mətni göstəriş deyil) və test; agent dövrü 4 addımla məhduddur.
- Model işləməsə (limit, xəta), bot çökmür: sual komandaya ötürülür.
- Nümunə data uydurmadır; əlaqə məlumatları `example.com` kimi qorunan test ünvanlarıdır.
