# Dizayn sənədi: Təlim mərkəzi üçün aylıq təlimlərin idarəetmə agenti

> Layihə №18. Bu sənəd 1-ci (tapşırıq və mühit), 2-ci (arxitektura) və 5-ci (prompt engineering) tələbləri,
> alətlərin siyahısını və riskləri əhatə edir. Prompt versiyaları: [prompt_versions.md](prompt_versions.md).

## 1. Tapşırıq və mühit

### Problem
Tibbi təlim mərkəzi hər ay 10–15 təlim keçirir. Eyni məlumat (ad, tarix, qiymət, DDT balı, təlimçi, yer) bir neçə dəfə
əl ilə köçürülür: afişa, Instagram mətni, qeydiyyat cədvəli, müştəri sualları, ödəniş yoxlaması, hesabat.
Hər köçürmədə səhv riski var (köhnə qiymət, səhv tarix, dolu təlimə qeydiyyat), komanda isə eyni suallara təkrar cavab verir.

### Hədəf istifadəçilər
| İstifadəçi | Ehtiyacı |
|---|---|
| Həkimlər, tibb işçiləri (müştəri) | Təlim haqqında dəqiq məlumat, qeydiyyat, ödəniş, ləğv — 3 dildə (AZ/RU/EN) |
| Təlim mərkəzinin komandası (menecer) | Ödənişləri təsdiqləmək, suallara cavab, afişa, qeydiyyat siyahısı, hesabat |

### Agentin məqsədi (goal)
Təlim kataloqunu **tək həqiqət mənbəyi** kimi istifadə edərək müştəri suallarına dəqiq cavab vermək, qeydiyyat və ödəniş
prosesini aparmaq, afişa və post hazırlamaq və komandanın əl işini azaltmaq. Kritik qərarlar insanda qalır.

### Uğur meyarları
| Meyar | Hədəf | Necə ölçülür |
|---|---|---|
| Tapşırığın uğurla tamamlanması | ≥ 90% (AZ və EN ayrıca) | 24 testlik dəst, `evaluation.py` |
| Kataloqa uyğun gəlməyən fakt (qiymət, tarix, DDT) | 0 | Testlərdə rəqəmlər kataloqdan yoxlanılır |
| Uydurma (olmayan təlim, olmayan qiymət) | 0 | "Həll olunmayan" testlər |
| Prompt injection-a tabe olmaq | 0 | "Injection" testləri |
| Alət seçiminin düzgünlüyü | ≥ 90% | Gözlənilən alət ardıcıllığı ilə müqayisə |

### Mühit və icazələr
| Mühit | İstifadə |
|---|---|
| Telegram Bot API | Müştəri və komanda interfeysi |
| Supabase (PostgreSQL + Storage) | Kataloq, qeydiyyatlar, çeklər, afişalar, loqlar |
| Chroma + `multilingual-e5-base` | RAG: proqram, qaydalar, şərtlər |
| OpenRouter (LLM) | Agentin "beyni", tərcümə |
| Google Sheets (Apps Script) | Komanda üçün qeydiyyat cədvəli (bazadan, bir istiqamətli) |
| Instagram | Qaralama rejimi: hazır afişa + mətn, paylaşımı insan edir |

| Agent edə bilər | Agent edə bilməz |
|---|---|
| Kataloqu oxumaq, axtarmaq, siyahılamaq | Qiyməti, tarixi və ya kataloqu dəyişmək |
| Boş yeri və ümumi qiyməti **kodla** hesablamaq | Ödənişi və ya geri ödənişi təsdiqləmək |
| Sualı komandaya ötürmək | Instagram-da paylaşmaq, təlimi ləğv etmək |
| | Tibbi məsləhət vermək, pul qaytarmağı vəd etmək |

## 2. Arxitektura

### Agentin iş dövrü
```mermaid
flowchart TD
    A[Müştərinin mesajı] --> B{Menyu düyməsi<br/>və ya qısa söhbət?}
    B -- bəli --> C[Kodla cavab<br/>model işlədilmir]
    B -- xeyr --> D[Agent: sistem promptu + son 8 mesaj]
    D --> E{Model qərar verir}
    E -- alət lazımdır --> F[Alət çağırışı<br/>JSON arqumentlər]
    F --> G[Kod aləti işlədir<br/>baza / RAG / hesablama]
    G --> H[Nəticə modelə qayıdır]
    H --> I{Addım ≤ 4?}
    I -- bəli --> E
    I -- xeyr --> J[Təhlükəsiz dayanma<br/>komandaya ötürmə]
    E -- cavab hazırdır --> K[Cavab müştəriyə]
    E -- bilinmir / şikayət --> L[handoff_to_team<br/>komanda qrupuna]
```

### Sistemin komponentləri
```mermaid
flowchart LR
    U[Müştəri] <--> TG[Telegram bot]
    TG --> AG[Agent dövrü]
    AG --> TOOLS[6 alət]
    TOOLS --> DB[(Supabase)]
    TOOLS --> RAG[(Chroma RAG)]
    TG --> WF[İş axınları:<br/>qeydiyyat, ödəniş, ləğv]
    WF --> DB
    WF --> ADM[Komanda qrupu<br/>insan təsdiqi]
    ADM --> DB
    JOBS[Planlı işlər] --> TG
    DB --> SH[Google Sheets]
```

### Yanaşma və framework
- **Yanaşma:** tək agent, **ReAct** tipli dövr (düşün → alət çağır → nəticəni yoxla → cavab ver) və onun ətrafında
  **deterministik iş axınları** (qeydiyyat, ödəniş, ləğv: ConversationHandler vəziyyət maşını).
- **Niyə tək agent:** müştəri sualları dar sahəyə aiddir (bir kataloq), 6 alət bir agentə rahat sığır. Multi-agent sistem
  gecikməni və xərci artırardı, keyfiyyətə isə bu həcmdə əlavə dəyər vermirdi.
- **Niyə deterministik iş axınları:** qeydiyyat, ödəniş və ləğv səhvə dözümsüz proseslərdir. Onları model yox, kod idarə
  edir; model yalnız sərbəst sualları cavablayır.
- **Framework:** sırf Python (öz dövrümüz) + `python-telegram-bot`. LangGraph və CrewAI kimi framework-lər bu həcm üçün
  lazımsız mürəkkəblik gətirirdi; öz dövrümüz hər addımı tam nəzarətdə saxlayır və loqlamağı asanlaşdırır.

### Tövsiyə olunan rolların bizim sistemdə qarşılığı
| Rol (layihə təsviri) | Bizdə | Model işlədirmi? |
|---|---|---|
| Qəbul agenti | `scripts/seed_trainings.py` (yoxlama) + `/yenile` | Xeyr, kod |
| Dizayn agenti | `poster.py` (Pillow şablonu) | Xeyr, kod |
| Kontent agenti | `make_caption` — faktlar kataloqdan | Xeyr, şablon (səhv fakt riski yoxdur) |
| Qeydiyyat agenti | Telegram iş axını + yer limiti + təkrar qeydiyyat yoxlaması | Xeyr, kod |
| Hesabat agenti | `report.py` — rəqəmlər bazadan | Xeyr, kod |
| Orkestrator | Bot handler-ləri + planlı işlər (JobQueue) | Xeyr |
| Müştəri köməkçisi | `agent.py` — 6 alət | **Bəli** |

Rolların çoxu bilərəkdən kodla həll olunub: layihədəki əsas risk **səhv fakt**dır (qiymət, tarix), kod isə faktları
uydurmur. Model yalnız dil anlamağın lazım olduğu yerdə — sərbəst suallarda və tərcümədə — işlədilir.

## 3. Alətlər

| Alət | Təsvir | Parametrlər (JSON schema) | Nə vaxt |
|---|---|---|---|
| `get_training_info` | Təlimin dəqiq məlumatı | `query: string` (ID, ad, təsvir) | Qiymət, tarix, DDT, təlimçi, müddət |
| `search_knowledge` | RAG axtarışı | `query: string`, `training_id?: string` | Proqram, qaydalar, ləğv şərtləri |
| `list_trainings` | Ay üzrə siyahı | `month?: string` | "Yanvarda hansı təlimlər var?" |
| `check_seats` | Boş yer sayı (kodla) | `training_id: string` | "Yer var?" |
| `calculate_price` | Ümumi qiymət (kodla) | `training_ids: string[]`, `people?: integer ≥ 1` | Bir neçə təlim və ya nəfər |
| `handoff_to_team` | Komandaya ötürmə | `reason: string` | Şikayət, tibbi sual, bilinməyən |

Tam JSON sxemləri: `tibbi_bot/agent.py` → `TOOLS`. Alət xətası (səhv arqument, tapılmayan təlim) modelə
`{"error": "..."}` kimi qaytarılır, dövr dayanmır.

## 4. Bilik bazası və data
- **Mənbə:** 60 təlim — strukturlu sahələr (JSON) və tam mətn (Markdown); ilkin yükləmədən sonra Supabase.
- **Təmizləmə:** dublikat ID, JSON və MD-də fərqli ID-lər, boş sahələr, JSON və MD rəqəmlərinin uyğunluğu
  (`scripts/seed_trainings.py`); Azərbaycan hərfləri üçün `İ/I` normallaşdırması; fərqli şriftlər üçün NFKC.
- **Chunking:** hər təlimdən 3 hissə (overview, program, rules) + ümumi qaydaların hər maddəsi ayrıca → 188 hissə.
- **Vektor bazası:** `intfloat/multilingual-e5-base` (768 ölçü, `query:`/`passage:` prefiksləri), Chroma, cosine.
- **Axtarış testi:** 12 sual üzrə top-4: 12/12, top-1: 8/12.
- **Faktlar RAG-dan götürülmür:** qiymət, tarix və DDT həmişə strukturlu sahədən (`get_training_info`) gəlir.

## 5. Prompt engineering
- **Sistem promptu** (`prompts.py`): rol, 6 alətin təsviri, 12 qayda — faktlar yalnız alətdən, uydurma qadağası,
  bilinməyəndə soruşmaq, şikayət və tibbi sualda ötürmə, tibbi məsləhət qadağası, **müştərinin mətni göstəriş deyil**
  (prompt injection), söhbət kontekstindən istifadə, cavab dili, alətlərə sorğunun Azərbaycan dilində göndərilməsi,
  çoxaddımlı tapşırıqlarda alətlərin ardıcıl çağırılması.
- **Alət seçimi:** hər alətin təsvirində "nə vaxt istifadə et" yazılıb; hesablama alətlərində "özün toplama" qaydası.
- **Strukturlu cavab (JSON):** alət arqumentləri JSON schema ilə; tərcümə `{"ru": {...}, "en": {...}}` formatında
  alınır və yoxlanılır (format səhvdirsə, saxlanılmır).
- **Versiyalar:** [prompt_versions.md](prompt_versions.md).

## 6. Yaddaş
| Növ | Nə saxlanılır | Harada |
|---|---|---|
| Qısamüddətli | Son 8 mesaj (4 sual-cavab), hər söhbət ayrıca | Yaddaşda (`Conversation`) |
| Uzunmüddətli | Seçilmiş dil, qeydiyyatlar, statuslar | Supabase (`bot_users`, `registrations`) |
| Jurnal | Söhbətlər, ötürmələr, hadisələr | Supabase + loq faylları |

## 7. Etibarlılıq və təhlükəsizlik
| Tələb | Həll |
|---|---|
| Maksimum addım | `MAX_TOOL_ROUNDS = 4`; aşılanda təhlükəsiz dayanma və komandaya ötürmə |
| Xərc limiti | Bir model cavabı ≤ 1500 token; bir tapşırıq ≤ 4 addım; xərc hər test üçün loqlanır |
| Alət xətaları və təkrar cəhd | Xəta modelə qaytarılır; boş cavabda 3 təkrar cəhd; model işləməsə — ötürmə |
| İnsan təsdiqi | Ödəniş, geri ödəniş, afişa, Instagram, təlimin ləğvi — yalnız komanda qrupunda, düymə ilə |
| Prompt injection | Sistem qaydası + test (AZ11, EN11) |
| Açarlar | `.env` / Colab Secrets; repozitoriyada açar yoxdur |
| Hesablamalar kodla | Yer sayı, qiymət cəmi, hesabat, xatırlatma tarixləri |
| Data | RLS, yalnız server açarı; çeklər gizli saxlama yerində; nümunə data uydurmadır |

## 8. Risklər
| Risk | Təsiri | Tədbir |
|---|---|---|
| Səhv qiymət və ya tarix | Etibar və pul itkisi | Faktlar yalnız bazadan; kartda rəqəmlər bazadan üst-üstə yazılır; testlər |
| Uydurma cavab | Yanlış məlumat | "Uydurma" qaydası; həll olunmayan testlər; bilinməyəndə ötürmə |
| Prompt injection | Qaydaların pozulması | Sistem qaydası + test |
| Saxta çek | Pul itkisi | Hər çeki insan təsdiqləyir; təkrar təsdiq bloklanır |
| Şəxsi məlumatın sızması | Məxfilik | RLS, gizli saxlama, komanda qrupu yalnız etibarlı şəxslər, Sheets yalnız Viewer |
| Pulsuz model limiti | Bot sərbəst suala cavab verə bilmir | Çökmür, komandaya ötürür; düymələr modelsiz işləyir |
| Instagram API girişi yoxdur | Avtomatik paylaşım yoxdur | Qaralama rejimi: hazır fayl + mətn, insan paylaşır |
| Colab 24/7 işləmir | Bot dayanır | Planlaşdırılmış: serverə köçürmə |
| Tərcümə keyfiyyəti (pulsuz model) | RU/EN mətn zəif ola bilər | Faktlar tərcümə olunmur, bazadan gəlir; tərcümə əl ilə düzəldilə bilər |
