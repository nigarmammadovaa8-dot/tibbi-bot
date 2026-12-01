-- ============================================================
-- Tibbi təlim botu: Supabase (PostgreSQL) sxemi — v2
-- Botdakı real sahə adlarına uyğundur (TLM-... ID, ad, qiymet_azn ...)
-- Supabase → SQL Editor → New query → yapışdır → Run (bir dəfə)
-- ============================================================

-- 1. Təlimlər --------------------------------------------------
create table if not exists trainings (
  id             text primary key,                    -- TLM-2027-01-1
  ad             text not null,
  baslama        date not null,
  bitme          date,
  ay             text,
  qiymet_azn     numeric(8,2) not null check (qiymet_azn >= 0),
  ddt_bali       int check (ddt_bali >= 0),
  max_istirakci  int check (max_istirakci > 0),
  data           jsonb not null,                      -- JSON-dakı bütün sahələr
  md_body        text,                                -- təlim kartı üçün tam mətn
  is_active      boolean not null default true,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

-- 2. Qeydiyyatlar ----------------------------------------------
create table if not exists registrations (
  id                    uuid primary key default gen_random_uuid(),
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now(),
  consent_at            timestamptz,
  telegram_user_id      bigint not null,
  chat_id               bigint not null,
  training_id           text not null references trainings(id),
  training_name         text not null,
  full_name             text not null,
  phone                 text not null,
  workplace             text,
  specialty             text,
  language              text not null default 'az' check (language in ('az', 'ru', 'en')),
  status                text not null default 'qeydiyyatdan keçdi' check (status in (
                          'qeydiyyatdan keçdi', 'çek göndərdi', 'çek rədd edildi',
                          'ödəniş təsdiqləndi', 'məlumat göndərildi',
                          'ləğv edildi', 'ləğv tələbi', 'ləğv təsdiqləndi', 'geri ödənildi',
                          'iştirak etdi', 'rəy verdi')),
  previous_status       text,
  receipt_path          text,
  receipt_at            timestamptz,
  reviewed_by           text,
  reviewed_at           timestamptz,
  info_sent_at          timestamptz,
  cancelled_at          timestamptz,
  refunded_by           text,
  refunded_at           timestamptz,
  reminded_training_at  timestamptz,
  reminded_payment_at   timestamptz
);

-- Bir nəfər eyni təlimə yalnız bir aktiv qeydiyyat ala bilər (baza səviyyəsində qoruma)
create unique index if not exists one_active_registration
  on registrations (telegram_user_id, training_id)
  where status in ('qeydiyyatdan keçdi', 'çek göndərdi', 'çek rədd edildi',
                   'ödəniş təsdiqləndi', 'məlumat göndərildi', 'ləğv tələbi');
create index if not exists registrations_training_idx on registrations (training_id, status);
create index if not exists registrations_user_idx on registrations (telegram_user_id);

-- 3. Komandaya ötürmələr ---------------------------------------
create table if not exists handoffs (
  id         bigserial primary key,
  created_at timestamptz not null default now(),
  chat_id    bigint,
  question   text not null,
  reason     text not null,
  status     text not null default 'açıq' check (status in ('açıq', 'cavablandı', 'bağlandı'))
);

-- 4. Söhbət jurnalı (hesabat və diplom ölçmələri üçün) ---------
create table if not exists conversations (
  id         bigserial primary key,
  created_at timestamptz not null default now(),
  session    text not null,
  question   text not null,
  answer     text,
  tools_used jsonb,
  handoff    boolean not null default false
);

-- 5. updated_at avtomatik yenilənsin ---------------------------
create or replace function set_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

drop trigger if exists trainings_updated_at on trainings;
create trigger trainings_updated_at before update on trainings
  for each row execute function set_updated_at();
drop trigger if exists registrations_updated_at on registrations;
create trigger registrations_updated_at before update on registrations
  for each row execute function set_updated_at();

-- 6. Təhlükəsizlik: RLS açıqdır, heç bir açıq qayda yoxdur.
-- Nəticə: publishable key ilə heç kim heç nə oxuya bilməz; yalnız secret key (bot) işləyir.
alter table trainings     enable row level security;
alter table registrations enable row level security;
alter table handoffs      enable row level security;
alter table conversations enable row level security;

-- 6a. Giriş hüququ yalnız botun secret key-inə (service_role) verilir.
-- anon və authenticated rollarına heç bir hüquq verilmir.
grant usage on schema public to service_role;
grant select, insert, update, delete on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;
alter default privileges in schema public grant select, insert, update, delete on tables to service_role;
alter default privileges in schema public grant usage, select on sequences to service_role;

-- 7. Çeklər üçün gizli (public olmayan) saxlama yeri -----------
insert into storage.buckets (id, name, public)
values ('receipts', 'receipts', false)
on conflict (id) do nothing;

-- ============================================================
-- Sonradan əlavə olunanlar (bir faylda toplanıb)
-- ============================================================

-- Təlimin RU/EN tərcüməsi
alter table trainings add column if not exists translations jsonb;

-- Təlim ləğv olunanda istifadə olunan status
alter table registrations drop constraint if exists registrations_status_check;
alter table registrations add constraint registrations_status_check check (status in (
  'qeydiyyatdan keçdi', 'çek göndərdi', 'çek rədd edildi', 'ödəniş təsdiqləndi', 'məlumat göndərildi',
  'ləğv edildi', 'ləğv tələbi', 'ləğv təsdiqləndi', 'geri ödənildi', 'iştirak etdi', 'rəy verdi',
  'təlim ləğv edildi'));

-- Müştərinin seçdiyi dil (uzunmüddətli yaddaş)
create table if not exists bot_users (
  telegram_user_id bigint primary key,
  language   text not null check (language in ('az', 'ru', 'en')),
  first_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table bot_users enable row level security;

-- Afişalar və onların təsdiqi
create table if not exists posters (
  id           bigserial primary key,
  training_id  text not null references trainings(id),
  status       text not null default 'gözləyir'
               check (status in ('gözləyir', 'təsdiqləndi', 'rədd edildi', 'paylaşıldı')),
  caption      text,
  storage_path text,
  created_at   timestamptz not null default now(),
  reviewed_by  text,
  reviewed_at  timestamptz,
  posted_by    text,
  posted_at    timestamptz
);
alter table posters enable row level security;
insert into storage.buckets (id, name, public) values ('posters', 'posters', false)
on conflict (id) do nothing;

-- Aylıq hesabat üçün hadisələr (yalnız istifadəçi ID-si və təlim ID-si)
create table if not exists events (
  id               bigserial primary key,
  created_at       timestamptz not null default now(),
  telegram_user_id bigint not null,
  event            text not null check (event in ('view', 'question', 'register', 'cancel')),
  training_id      text
);
create index if not exists events_created_idx on events (created_at);
alter table events enable row level security;

-- Yeni cədvəllərə də yalnız service_role giriş
grant select, insert, update, delete on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;

-- Gözləmə siyahısı: təlim dolu olanda; yer boşalanda növbədəki ilk şəxsə təklif göndərilir
create table if not exists waitlist (
  id               bigserial primary key,
  created_at       timestamptz not null default now(),
  telegram_user_id bigint not null,
  chat_id          bigint not null,
  training_id      text not null references trainings(id),
  language         text not null default 'az',
  status           text not null default 'gözləyir' check (status in (
                     'gözləyir', 'təklif göndərildi', 'qeydiyyatdan keçdi', 'vaxtı keçdi', 'təlim ləğv edildi')),
  offered_at       timestamptz
);
create unique index if not exists one_active_wait on waitlist (telegram_user_id, training_id)
  where status in ('gözləyir', 'təklif göndərildi');
alter table waitlist enable row level security;
grant select, insert, update, delete on waitlist to service_role;
grant usage, select on sequence waitlist_id_seq to service_role;
