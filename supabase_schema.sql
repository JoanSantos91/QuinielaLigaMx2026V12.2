-- QUINIELA JOAN SANTOS · APERTURA 2026
-- Ejecuta este archivo una sola vez en Supabase > SQL Editor > New query > Run.

create table if not exists public.users (
    id bigserial primary key,
    code text not null unique,
    name text not null,
    team text not null default '',
    pin_hash text not null,
    is_admin integer not null default 0 check (is_admin in (0,1))
);

create table if not exists public.rounds (
    id bigserial primary key,
    number integer not null unique,
    name text not null,
    deadline timestamp without time zone not null,
    is_open integer not null default 0 check (is_open in (0,1)),
    reveal_override integer not null default 0 check (reveal_override in (0,1))
);

create table if not exists public.matches (
    id bigserial primary key,
    round_id bigint not null references public.rounds(id) on delete cascade,
    home_team text not null,
    away_team text not null,
    kickoff timestamp without time zone not null,
    home_score integer,
    away_score integer,
    constraint matches_unique_game unique(round_id, home_team, away_team),
    constraint matches_scores_nonnegative check (
      (home_score is null or home_score >= 0) and (away_score is null or away_score >= 0)
    )
);

create table if not exists public.predictions (
    id bigserial primary key,
    user_id bigint not null references public.users(id) on delete cascade,
    match_id bigint not null references public.matches(id) on delete cascade,
    home_score integer not null check(home_score >= 0),
    away_score integer not null check(away_score >= 0),
    submitted_at timestamp without time zone not null,
    constraint predictions_one_per_match unique(user_id, match_id)
);

create table if not exists public.survivor_picks (
    id bigserial primary key,
    user_id bigint not null references public.users(id) on delete cascade,
    round_id bigint not null references public.rounds(id) on delete cascade,
    team text not null,
    submitted_at timestamp without time zone not null,
    constraint survivor_one_per_round unique(user_id, round_id),
    constraint survivor_no_repeat_team unique(user_id, team)
);

create table if not exists public.settings (
    key text primary key,
    value text not null
);

create table if not exists public.champion_eligible (
    team text primary key
);

create table if not exists public.champion_picks (
    id bigserial primary key,
    user_id bigint not null unique references public.users(id) on delete cascade,
    team text not null unique,
    pick_order integer not null,
    submitted_at timestamp without time zone not null
);

create index if not exists idx_matches_round on public.matches(round_id);
create index if not exists idx_predictions_user on public.predictions(user_id);
create index if not exists idx_predictions_match on public.predictions(match_id);
create index if not exists idx_survivor_user on public.survivor_picks(user_id);
create index if not exists idx_survivor_round on public.survivor_picks(round_id);

-- La app usa la conexión privada de PostgreSQL desde Streamlit Secrets.
-- No se habilita acceso público directo desde el navegador.
alter table public.users enable row level security;
alter table public.rounds enable row level security;
alter table public.matches enable row level security;
alter table public.predictions enable row level security;
alter table public.survivor_picks enable row level security;
alter table public.settings enable row level security;
alter table public.champion_eligible enable row level security;
alter table public.champion_picks enable row level security;
