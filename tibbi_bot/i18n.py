"""Botun bütün mətnləri üç dildə: Azərbaycan (az), rus (ru), ingilis (en)."""
import re

LANGS = ("az", "ru", "en")
LANG_NAMES = {"az": "Azərbaycan dili", "ru": "rus dili", "en": "ingilis dili"}

GREETING = ("Salam! Mən Simulation Center-in təlimləri üzrə köməkçiyəm.\nZəhmət olmasa, dili seçin.\n\n"
            "Здравствуйте! Я помощник по курсам Simulation Center.\nПожалуйста, выберите язык.\n\n"
            "Hello! I am the assistant for Simulation Center trainings.\nPlease choose your language.")

# ---------- Menyu ----------
TEXTS = {
    "az": {"welcome": "Azərbaycan dili seçildi. Düymələrdən birini seçin və ya sualınızı yazın.",
           "trainings": "📚 Təlimlər", "register": "📝 Qeydiyyat", "my_regs": "👤 Mənim qeydiyyatlarım",
           "cancel": "❌ Qeydiyyatı ləğv et", "operator": "💬 Operatorla əlaqə", "language": "🌐 Dil",
           "choose_month": "Hansı ayın təlimlərini göstərim?", "empty": "Bu ay üçün təlim tapılmadı.",
           "operator_done": "Sorğunuz komandaya ötürüldü. Əməkdaşımız tezliklə cavab verəcək."},
    "ru": {"welcome": "Выбран русский язык. Выберите кнопку или напишите вопрос.",
           "trainings": "📚 Курсы", "register": "📝 Регистрация", "my_regs": "👤 Мои регистрации",
           "cancel": "❌ Отменить регистрацию", "operator": "💬 Связаться с оператором", "language": "🌐 Язык",
           "choose_month": "Курсы какого месяца показать?", "empty": "На этот месяц курсов нет.",
           "operator_done": "Ваш запрос передан команде. Сотрудник скоро ответит."},
    "en": {"welcome": "English selected. Choose a button or type your question.",
           "trainings": "📚 Trainings", "register": "📝 Register", "my_regs": "👤 My registrations",
           "cancel": "❌ Cancel registration", "operator": "💬 Contact operator", "language": "🌐 Language",
           "choose_month": "Which month's trainings should I show?", "empty": "No trainings this month.",
           "operator_done": "Your request has been forwarded to our team. A staff member will reply soon."},
}
BUTTONS = {k: {TEXTS[l][k] for l in LANGS} for k in ("trainings", "register", "my_regs", "cancel", "operator", "language")}
MENU_HINT = {"az": "Başqa nə ilə kömək edə bilərəm?", "ru": "Чем ещё могу помочь?", "en": "How else can I help you?"}
PICK_TEXT = {"az": "ətraflı məlumat üçün təlimi seçin:", "ru": "выберите курс для подробностей:",
             "en": "choose a training for details:"}
CARD_BUTTONS = {"az": ("Qeydiyyatdan keç", "Ümumi qaydalar", "← Aylar"),
                "ru": ("Зарегистрироваться", "Общие правила", "← Месяцы"),
                "en": ("Register", "General rules", "← Months")}
FALLBACK = {"az": "Hazırda sualınıza avtomatik cavab verə bilmirəm. Əməkdaşımız tezliklə cavab verəcək.",
            "ru": "Сейчас не могу ответить автоматически. Наш сотрудник скоро вам ответит.",
            "en": "I can't answer automatically right now. A staff member will reply soon."}
TECH_ERROR = "Texniki xəta baş verdi. Bir az sonra yenidən cəhd edin."

# ---------- Agentin addımları (istifadəçiyə görünür) ----------
STEPS_TITLE = {"az": "🔧 Addımlar", "ru": "🔧 Шаги", "en": "🔧 Steps"}
TOOL_LABELS = {
    "get_training_info": ("📋 təlim məlumatı", "📋 данные курса", "📋 training info"),
    "search_knowledge": ("🔎 bilik bazası", "🔎 база знаний", "🔎 knowledge base"),
    "list_trainings": ("🗓 təlim siyahısı", "🗓 список курсов", "🗓 training list"),
    "check_seats": ("🪑 boş yer", "🪑 свободные места", "🪑 free seats"),
    "calculate_price": ("🧮 hesablama", "🧮 расчёт", "🧮 calculation"),
    "handoff_to_team": ("👥 komandaya ötürmə", "👥 передано команде", "👥 handed to team"),
}


def format_steps(tools_used: list[str], lang: str) -> str:
    """Agentin çağırdığı alətləri istifadəçi üçün qısa sətirə çevirir."""
    if not tools_used:
        return ""
    i = ("az", "ru", "en").index(lang)
    return f"{STEPS_TITLE[lang]}: " + " → ".join(TOOL_LABELS.get(t, (t, t, t))[i] for t in tools_used)

# ---------- Qeydiyyat ----------
REG_TEXTS = {
    "az": {"choose_month": "Hansı ayın təliminə qeydiyyatdan keçmək istəyirsiniz?", "choose_training": "Təlimi seçin:",
           "ask_name": "Adınızı və soyadınızı yazın:", "bad_name": "Zəhmət olmasa ad və soyadı tam yazın.",
           "ask_phone": "Telefon nömrənizi göndərin (düyməni basın və ya yazın):", "share_phone": "Nömrəmi paylaş",
           "bad_phone": "Nömrə düzgün deyil. Nümunə: 050 123 45 67", "ask_work": "İş yeriniz:", "ask_spec": "İxtisasınız:",
           "consent": "Məlumatlarınızı yoxlayın:\n\n{summary}\n\nMəlumatlarınız yalnız qeydiyyat və təlimlə bağlı əlaqə üçün istifadə olunacaq. Razısınız?",
           "yes": "Bəli, təsdiqləyirəm", "no": "Xeyr",
           "done": "Qeydiyyatınız qəbul olundu.\nTəlim: {ad}\nBaşlama: {baslama}\nQiymət: {qiymet} AZN",
           "cancelled": "Qeydiyyat dayandırıldı.", "duplicate": "Siz bu təlimə artıq qeydiyyatdan keçmisiniz.",
           "full": "Təəssüf ki, bu təlimdə boş yer qalmayıb.", "empty": "Bu ay üçün təlim yoxdur.",
           "press_button": "Zəhmət olmasa yuxarıdakı «Bəli» və ya «Xeyr» düyməsini basın.",
           "restart": "Qeydiyyatı yenidən başladın."},
    "ru": {"choose_month": "На курс какого месяца хотите зарегистрироваться?", "choose_training": "Выберите курс:",
           "ask_name": "Напишите имя и фамилию:", "bad_name": "Пожалуйста, напишите имя и фамилию полностью.",
           "ask_phone": "Отправьте номер телефона (кнопкой или текстом):", "share_phone": "Поделиться номером",
           "bad_phone": "Неверный номер. Пример: 050 123 45 67", "ask_work": "Место работы:", "ask_spec": "Специальность:",
           "consent": "Проверьте данные:\n\n{summary}\n\nДанные используются только для регистрации и связи по курсу. Согласны?",
           "yes": "Да, подтверждаю", "no": "Нет",
           "done": "Регистрация принята.\nКурс: {ad}\nНачало: {baslama}\nСтоимость: {qiymet} AZN",
           "cancelled": "Регистрация отменена.", "duplicate": "Вы уже зарегистрированы на этот курс.",
           "full": "К сожалению, мест на этот курс нет.", "empty": "На этот месяц курсов нет.",
           "press_button": "Пожалуйста, нажмите кнопку «Да» или «Нет» выше.",
           "restart": "Начните регистрацию заново."},
    "en": {"choose_month": "For which month's training do you want to register?", "choose_training": "Choose a training:",
           "ask_name": "Please write your first and last name:", "bad_name": "Please write your full first and last name.",
           "ask_phone": "Send your phone number (press the button or type it):", "share_phone": "Share my number",
           "bad_phone": "Invalid number. Example: 050 123 45 67", "ask_work": "Your workplace:", "ask_spec": "Your specialty:",
           "consent": "Please check your details:\n\n{summary}\n\nYour data is used only for registration and contact about the training. Do you agree?",
           "yes": "Yes, I confirm", "no": "No",
           "done": "Your registration is accepted.\nTraining: {ad}\nStart: {baslama}\nPrice: {qiymet} AZN",
           "cancelled": "Registration stopped.", "duplicate": "You are already registered for this training.",
           "full": "Sorry, there are no seats left for this training.", "empty": "No trainings this month.",
           "press_button": "Please press «Yes» or «No» above.",
           "restart": "Please start the registration again."},
}

# ---------- Ləğv ----------
CANCEL_TEXTS = {
    "az": {"no_registration": "Bu təlimə qeydiyyatınız yoxdur.",
           "details": "Qeydiyyatınız:\n\nTəlim: {ad}\nTarix: {baslama}\nAd, soyad: {name}\nTelefon: {phone}\nStatus: {status}\n\nLəğv şərtləri:\n{terms}\n\nQeydiyyatı ləğv etməyə əminsiniz?",
           "yes": "Bəli, ləğv et", "no": "Xeyr, saxla", "done": "Qeydiyyatınız ləğv olundu.",
           "requested": "Ləğv tələbiniz qəbul olundu. Ödənişin qaytarılması üçün əməkdaşımız sizinlə əlaqə saxlayacaq.",
           "kept": "Qeydiyyatınız qüvvədə qalır.", "not_found": "Qeydiyyat tapılmadı və ya artıq ləğv olunub."},
    "ru": {"no_registration": "У вас нет регистрации на этот курс.",
           "details": "Ваша регистрация:\n\nКурс: {ad}\nДата: {baslama}\nИмя: {name}\nТелефон: {phone}\nСтатус: {status}\n\nУсловия отмены:\n{terms}\n\nВы уверены, что хотите отменить регистрацию?",
           "yes": "Да, отменить", "no": "Нет, оставить", "done": "Ваша регистрация отменена.",
           "requested": "Запрос на отмену принят. Сотрудник свяжется с вами по возврату оплаты.",
           "kept": "Ваша регистрация сохранена.", "not_found": "Регистрация не найдена или уже отменена."},
    "en": {"no_registration": "You are not registered for this training.",
           "details": "Your registration:\n\nTraining: {ad}\nDate: {baslama}\nName: {name}\nPhone: {phone}\nStatus: {status}\n\nCancellation terms:\n{terms}\n\nAre you sure you want to cancel?",
           "yes": "Yes, cancel", "no": "No, keep it", "done": "Your registration has been cancelled.",
           "requested": "Your cancellation request was received. A staff member will contact you about the refund.",
           "kept": "Your registration is kept.", "not_found": "Registration not found or already cancelled."},
}
CANCEL_LIST_TEXTS = {"az": ("Hansı qeydiyyatı ləğv etmək istəyirsiniz?", "Aktiv qeydiyyatınız yoxdur."),
                     "ru": ("Какую регистрацию хотите отменить?", "У вас нет активных регистраций."),
                     "en": ("Which registration do you want to cancel?", "You have no active registrations.")}

# ---------- Ödəniş (⚠️ TEST təlimatı: real məlumatla əvəz et) ----------
PAY_TEXTS = {
    "az": {"instructions": ("Ödəniş qaydası (TEST):\n1. Emanat və ya MilliÖN terminalında «Təhsil» → «Tibbi Təlim Mərkəzi (TEST)» seçin.\n"
                            "2. Hesab nömrəsi: TEST-000000\n3. Məbləğ: {price} AZN ({ad})\n4. Ödənişdən sonra çekin aydın şəklini bu çata göndərin."),
           "no_pending": "Ödəniş gözləyən qeydiyyatınız yoxdur. Əvvəlcə qeydiyyatdan keçin.",
           "in_review": "Çekiniz artıq yoxlanılır. Nəticə tezliklə bildiriləcək.", "which": "Bu çek hansı təlim üçündür?",
           "received": "Çekiniz qəbul olundu və yoxlanılır. Nəticə tezliklə bildiriləcək.",
           "approved": "Ödənişiniz təsdiqləndi. Təlimdə görüşənədək!\n\nTəlim haqqında məlumat:",
           "rejected": "Təəssüf ki, çekiniz qəbul olunmadı (məbləğ uyğun deyil və ya şəkil aydın deyil). Zəhmət olmasa düzgün çekin aydın şəklini yenidən göndərin.",
           "not_found": "Qeydiyyat tapılmadı. Çeki yenidən göndərin."},
    "ru": {"instructions": ("Порядок оплаты (ТЕСТ):\n1. В терминале Emanat или MilliÖN выберите «Образование» → «Tibbi Təlim Mərkəzi (TEST)».\n"
                            "2. Номер счёта: TEST-000000\n3. Сумма: {price} AZN ({ad})\n4. После оплаты отправьте чёткое фото чека в этот чат."),
           "no_pending": "У вас нет регистрации, ожидающей оплаты. Сначала зарегистрируйтесь.",
           "in_review": "Ваш чек уже проверяется. Результат скоро сообщим.", "which": "Для какого курса этот чек?",
           "received": "Чек получен и проверяется. Результат скоро сообщим.",
           "approved": "Оплата подтверждена. До встречи на курсе!\n\nИнформация о курсе:",
           "rejected": "К сожалению, чек не принят (сумма не совпадает или фото нечёткое). Пожалуйста, отправьте чёткое фото правильного чека.",
           "not_found": "Регистрация не найдена. Отправьте чек ещё раз."},
    "en": {"instructions": ("Payment instructions (TEST):\n1. At an Emanat or MilliÖN terminal choose «Education» → «Tibbi Təlim Mərkəzi (TEST)».\n"
                            "2. Account number: TEST-000000\n3. Amount: {price} AZN ({ad})\n4. After paying, send a clear photo of the receipt to this chat."),
           "no_pending": "You have no registration awaiting payment. Please register first.",
           "in_review": "Your receipt is already being checked. We will inform you soon.",
           "which": "Which training is this receipt for?",
           "received": "Your receipt was received and is being checked. We will inform you soon.",
           "approved": "Your payment is confirmed. See you at the training!\n\nTraining details:",
           "rejected": "Sorry, your receipt was not accepted (amount mismatch or unclear photo). Please send a clear photo of the correct receipt.",
           "not_found": "Registration not found. Please send the receipt again."},
}
REFUND_TEXTS = {
    "az": {"in_review": "Ləğv tələbiniz artıq yoxlanılır.",
           "approved": "Ləğv tələbiniz təsdiqləndi. Geri ödəniş üçün əməkdaşımız sizinlə əlaqə saxlayacaq.",
           "rejected": "Ləğv tələbiniz qəbul olunmadı, qeydiyyatınız qüvvədə qalır. Ətraflı məlumatı əməkdaşımız yazacaq.",
           "refunded": "Ödənişiniz geri qaytarıldı."},
    "ru": {"in_review": "Ваш запрос на отмену уже проверяется.",
           "approved": "Запрос на отмену одобрен. Сотрудник свяжется с вами по возврату оплаты.",
           "rejected": "Запрос на отмену не принят, регистрация сохранена. Подробности напишет сотрудник.",
           "refunded": "Оплата возвращена."},
    "en": {"in_review": "Your cancellation request is already being reviewed.",
           "approved": "Your cancellation is approved. A staff member will contact you about the refund.",
           "rejected": "Your cancellation request was not accepted; your registration remains. A staff member will explain.",
           "refunded": "Your payment has been refunded."},
}

# ---------- Xatırlatmalar ----------
REMIND_TEXTS = {
    "az": {"training": "Xatırlatma: sabah təliminiz var.\n\nTəlim: {ad}\nTarix: {baslama}\nSaat: {saat}\nYer: {mekan}\n\nZəhmət olmasa vaxtında gəlin və şəxsiyyət vəsiqənizi götürün.",
           "payment": "Xatırlatma: «{ad}» təlimi üçün qeydiyyatınız ödəniş gözləyir."},
    "ru": {"training": "Напоминание: завтра ваш курс.\n\nКурс: {ad}\nДата: {baslama}\nВремя: {saat}\nМесто: {mekan}\n\nПожалуйста, приходите вовремя и возьмите удостоверение личности.",
           "payment": "Напоминание: ваша регистрация на курс «{ad}» ожидает оплаты."},
    "en": {"training": "Reminder: your training is tomorrow.\n\nTraining: {ad}\nDate: {baslama}\nTime: {saat}\nVenue: {mekan}\n\nPlease arrive on time and bring your ID.",
           "payment": "Reminder: your registration for «{ad}» is awaiting payment."},
}

# ---------- Təlim dəyişikliyi və ləğvi ----------
FIELD_NAMES = {"name": ("Ad", "Название", "Title"), "date": ("Tarix", "Дата", "Date"),
               "price": ("Qiymət", "Стоимость", "Price"), "place": ("Yer", "Место", "Venue"),
               "duration": ("Müddət / saat", "Продолжительность", "Duration"),
               "trainer": ("Təlimçi", "Преподаватель", "Trainer")}
CHANGE_TEXTS = {
    "az": "⚠️ Qeydiyyatdan keçdiyiniz «{ad}» təlimində dəyişiklik var:\n\n{changes}\n\nSualınız olsa, «💬 Operatorla əlaqə» düyməsini basın.",
    "ru": "⚠️ В курсе «{ad}», на который вы зарегистрированы, есть изменения:\n\n{changes}\n\nЕсли есть вопросы, нажмите «💬 Связаться с оператором».",
    "en": "⚠️ There are changes to the training «{ad}» you registered for:\n\n{changes}\n\nIf you have questions, press «💬 Contact operator».",
}
TCANCEL_TEXTS = {
    "az": {"unpaid": "Təəssüf ki, «{ad}» təlimi ləğv olundu. Qeydiyyatınız bağlandı. Digər təlimlərə «📚 Təlimlər» bölməsində baxa bilərsiniz.",
           "paid": "Təəssüf ki, «{ad}» təlimi ləğv olundu. Ödənişiniz tam geri qaytarılacaq, əməkdaşımız sizinlə əlaqə saxlayacaq."},
    "ru": {"unpaid": "К сожалению, курс «{ad}» отменён. Ваша регистрация закрыта. Другие курсы — в разделе «📚 Курсы».",
           "paid": "К сожалению, курс «{ad}» отменён. Оплата будет возвращена полностью, сотрудник свяжется с вами."},
    "en": {"unpaid": "Unfortunately, the training «{ad}» has been cancelled. Your registration is closed. See other trainings in «📚 Trainings».",
           "paid": "Unfortunately, the training «{ad}» has been cancelled. Your payment will be fully refunded; a staff member will contact you."},
}

# ---------- Gözləmə siyahısı ----------
WAIT_TEXTS = {
    "az": {"full_hint": "Gözləmə siyahısına yazıla bilərsiniz: yer boşalan kimi sizə xəbər verəcəyik.",
           "button": "📋 Gözləmə siyahısına yazıl",
           "joined": "Gözləmə siyahısına əlavə olundunuz. Sıranız: {pos}. Yer boşalan kimi xəbər verəcəyik.",
           "already": "Siz artıq bu təlimin gözləmə siyahısındasınız. Sıranız: {pos}.",
           "offer": "Yaxşı xəbər! «{ad}» təlimində yer boşaldı. Yer sizin üçün {hours} saat saxlanılır.",
           "offer_button": "📝 Qeydiyyatdan keç",
           "expired": "«{ad}» təlimi üçün yer təklifinin vaxtı bitdi.",
           "cancelled": "«{ad}» təlimi ləğv olunduğu üçün gözləmə siyahısı bağlandı."},
    "ru": {"full_hint": "Вы можете встать в лист ожидания: сообщим, как только освободится место.",
           "button": "📋 Встать в лист ожидания",
           "joined": "Вы добавлены в лист ожидания. Ваша очередь: {pos}. Сообщим, как только освободится место.",
           "already": "Вы уже в листе ожидания этого курса. Ваша очередь: {pos}.",
           "offer": "Хорошая новость! На курсе «{ad}» освободилось место. Оно сохраняется за вами {hours} ч.",
           "offer_button": "📝 Зарегистрироваться",
           "expired": "Срок предложения места на курс «{ad}» истёк.",
           "cancelled": "Курс «{ad}» отменён, лист ожидания закрыт."},
    "en": {"full_hint": "You can join the waiting list: we will notify you as soon as a seat frees up.",
           "button": "📋 Join waiting list",
           "joined": "You have been added to the waiting list. Your position: {pos}. We will notify you when a seat frees up.",
           "already": "You are already on the waiting list for this training. Your position: {pos}.",
           "offer": "Good news! A seat is free in «{ad}». It is held for you for {hours} hours.",
           "offer_button": "📝 Register",
           "expired": "The seat offer for «{ad}» has expired.",
           "cancelled": "The training «{ad}» was cancelled, so the waiting list is closed."},
}

# ---------- Mənim qeydiyyatlarım ----------
MY_TEXTS = {
    "az": {"title": "Qeydiyyatlarınız (birini seçin):", "none": "Aktiv qeydiyyatınız yoxdur.",
           "details": "Təlim: {ad}\nTarix: {baslama}\nAd, soyad: {full_name}\nTelefon: {phone}\nİş yeri: {workplace}\nİxtisas: {specialty}\nStatus: {status}",
           "fields": {"full_name": "Ad, soyad", "phone": "Telefon", "workplace": "İş yeri", "specialty": "İxtisas"},
           "cancel": "❌ Qeydiyyatı ləğv et", "back": "← Siyahı", "ask_new": "Yeni dəyəri yazın ({field}):",
           "saved": "Məlumat yeniləndi ✓", "locked": "Ləğv tələbi yoxlanılan qeydiyyatı dəyişmək olmur.",
           "not_found": "Qeydiyyat tapılmadı."},
    "ru": {"title": "Ваши регистрации (выберите):", "none": "У вас нет активных регистраций.",
           "details": "Курс: {ad}\nДата: {baslama}\nИмя: {full_name}\nТелефон: {phone}\nМесто работы: {workplace}\nСпециальность: {specialty}\nСтатус: {status}",
           "fields": {"full_name": "Имя", "phone": "Телефон", "workplace": "Место работы", "specialty": "Специальность"},
           "cancel": "❌ Отменить регистрацию", "back": "← Список", "ask_new": "Напишите новое значение ({field}):",
           "saved": "Данные обновлены ✓", "locked": "Регистрацию с запросом на отмену изменить нельзя.",
           "not_found": "Регистрация не найдена."},
    "en": {"title": "Your registrations (choose one):", "none": "You have no active registrations.",
           "details": "Training: {ad}\nDate: {baslama}\nName: {full_name}\nPhone: {phone}\nWorkplace: {workplace}\nSpecialty: {specialty}\nStatus: {status}",
           "fields": {"full_name": "Name", "phone": "Phone", "workplace": "Workplace", "specialty": "Specialty"},
           "cancel": "❌ Cancel registration", "back": "← List", "ask_new": "Type the new value ({field}):",
           "saved": "Details updated ✓", "locked": "A registration under cancellation review cannot be changed.",
           "not_found": "Registration not found."},
}
STATUS_TR = {"qeydiyyatdan keçdi": ("Ödəniş gözlənilir", "Ожидает оплаты", "Awaiting payment"),
             "çek göndərdi": ("Çek yoxlanılır", "Чек проверяется", "Receipt under review"),
             "çek rədd edildi": ("Çek qəbul olunmadı", "Чек не принят", "Receipt rejected"),
             "ödəniş təsdiqləndi": ("Ödəniş təsdiqlənib", "Оплата подтверждена", "Payment confirmed"),
             "məlumat göndərildi": ("Ödəniş təsdiqlənib", "Оплата подтверждена", "Payment confirmed"),
             "ləğv tələbi": ("Ləğv tələbi yoxlanılır", "Запрос на отмену рассматривается", "Cancellation under review")}

# ---------- Kart başlıqları və aylar ----------
MONTH_TR = {"Yanvar": ("Январь", "January"), "Fevral": ("Февраль", "February"), "Mart": ("Март", "March"),
            "Aprel": ("Апрель", "April"), "May": ("Май", "May"), "İyun": ("Июнь", "June"), "İyul": ("Июль", "July"),
            "Avqust": ("Август", "August"), "Sentyabr": ("Сентябрь", "September"), "Oktyabr": ("Октябрь", "October"),
            "Noyabr": ("Ноябрь", "November"), "Dekabr": ("Декабрь", "December")}
LABEL_TR = {"Təlimin adı": ("Название", "Title"), "Təlimçi (kim tərəfindən keçirilir)": ("Преподаватель", "Trainer"),
            "Təşkilatçı": ("Организатор", "Organizer"), "Keçirildiyi yer": ("Место проведения", "Venue"),
            "Tarix": ("Дата", "Date"), "Müddət": ("Продолжительность", "Duration"),
            "Aid olduğu tibb sahələri/həkim ixtisasları": ("Медицинские специальности", "Medical specialties"),
            "DDT balı": ("Баллы ДДТ", "CME (DDT) points"), "Qiymət": ("Стоимость", "Price"),
            "İştirakçıların maksimum sayı": ("Макс. число участников", "Max participants"),
            "Sertifikat": ("Сертификат", "Certificate"), "Təsvir": ("Описание", "Description"),
            "Proqram": ("Программа", "Program"), "Təlimə xas qayda": ("Особое правило", "Specific rule"),
            "Qeydiyyat və ləğv şərtləri": ("Условия регистрации и отмены", "Registration and cancellation terms")}
CONTENT_NOTE = {"ru": "Содержание курса на азербайджанском языке.", "en": "Course details are in Azerbaijani."}


def tr(table: dict, key: str, lang: str) -> str:
    """Azərbaycan dilindəki açarı (ay, başlıq) seçilmiş dilə çevirir."""
    return key if lang == "az" else table.get(key, (key, key))[LANGS.index(lang) - 1]


def status_text(status: str, lang: str) -> str:
    return STATUS_TR.get(status, (status,) * 3)[LANGS.index(lang)]


# ---------- Qısa söhbət (modelsiz cavab) ----------
SMALL_TALK = [
    (re.compile(r"\b(sa[gğq]\s*ol(un)?|t[əe][şs][əe]kk[üu]r(lər|ler)?|minn[əe]tdar|спасибо|благодарю|spasib[oa]|thanks?|thank you)\b"),
     {"az": "Dəyməz! Başqa sualınız olsa, yazın.", "ru": "Пожалуйста! Если будут вопросы, пишите.",
      "en": "You're welcome! Write if you have more questions."}),
    (re.compile(r"^(salam|salamlar|sabahınız xeyir|günortanız xeyir|axşamınız xeyir|привет|здравствуйте|добрый день|hello|hi)$"),
     {"az": "Salam! Sizə necə kömək edə bilərəm?", "ru": "Здравствуйте! Чем могу помочь?", "en": "Hello! How can I help you?"}),
    (re.compile(r"^(ok|okay|oldu|yaxşı|aydındır|aydindir|başa düşdüm|понятно|хорошо|ладно)$"),
     {"az": "Oldu. Başqa sualınız olsa, yazın.", "ru": "Хорошо. Если будут вопросы, пишите.", "en": "Okay. Write if you have more questions."}),
    (re.compile(r"\b(hələlik|helelik|görüşənədək|до свидания|пока|bye|goodbye)\b"),
     {"az": "Hələlik! Uğurlar.", "ru": "До свидания! Всего доброго.", "en": "Goodbye! All the best."}),
]
