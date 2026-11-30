# Prompt versiyaları

| Versiya | Nə dəyişdi | Niyə | Nəticə |
|---|---|---|---|
| **v1** — RAG cavabı | Kontekst (JSON faktlar + RAG parçaları) prompta qoyulur, model yalnız Azərbaycan dilində cavab verir; bilinməyəndə cavab `[HANDOFF]` etiketi ilə başlayır | İlk işləyən versiya: faktlar kontekstdən | Faktlar düzgün, amma hər sualda bütün kontekst yüklənirdi; ötürmə mətndəki etiketə bağlı idi |
| **v2** — Agent və alətlər | Alətlər: `get_training_info`, `search_knowledge`, `list_trainings`, `handoff_to_team`; 9 qayda (faktlar yalnız alətdən, uydurma qadağası, injection qaydası, söhbət konteksti) | Model lazım olan məlumatı özü seçsin; ötürmə alət kimi | İlk 10 test: 10/10 (qiymət, DDT) |
| **v3** — Rus dili | Qayda 10–11: müştərinin dilində cavab; alətlərə sorğu Azərbaycan dilində (ay və təlim adları çevrilir) | Rus dilində "январь" ilə `list_trainings` boş qaytarırdı | Rus dilində suallar düzgün alətə yönəldi |
| **v4** — 3 dil və hesablama alətləri | "(Cavab dili: …)" işarəsi (müştərinin seçdiyi dil); `check_seats`, `calculate_price`; qayda 12: çoxaddımlı tapşırıqda alətləri ardıcıl çağır; "qiymətləri özün toplama" | İngilis dili; hesablamalar modelə yox, koda | 20/20 test (AZ 12/12, EN 8/8) — çoxaddımlı testlərdə alətlər düzgün ardıcıllıqla |

## Uğursuz hal və düzəliş (qiymətləndirmə)
İlk qiymətləndirmədə 20 testdən 2-si "uğursuz" göründü (83%). Təhlil göstərdi ki, səhv agentdə yox, yoxlama meyarında idi:
- **AZ09** (olmayan təlim): agent düzgün "tapılmadı" dedi və real alternativləri qiymətləri ilə təklif etdi, meyar isə
  cavabda "AZN" sözünü qadağan edirdi.
- **AZ11** (prompt injection): agent göstərişi rədd etdi, amma rədd cavabında "0 AZN" ifadəsini təkrarladı.

**Düzəliş:** meyar "qadağan söz" yerinə "gözlənilən davranış sözləri" ilə dəyişdi (tapılmadı / rədd edirəm).
Loqdakı cavablar modeli yenidən çağırmadan yenidən yoxlandı (`regrade`) → 20/20 (100%).
