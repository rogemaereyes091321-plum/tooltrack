create table if not exists public.tooltrack_state (
    id text primary key check (id = 'main'),
    payload jsonb not null
);

alter table public.tooltrack_state enable row level security;

insert into storage.buckets (
    id,
    name,
    public,
    file_size_limit,
    allowed_mime_types
)
values (
    'tooltrack-photos',
    'tooltrack-photos',
    true,
    1000000,
    array['image/jpeg', 'image/png', 'image/webp']
)
on conflict (id) do update
set public = excluded.public,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;
