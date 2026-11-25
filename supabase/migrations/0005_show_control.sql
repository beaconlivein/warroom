-- Beacon War Room: show control (run of show per stage, stage managers, artist liaison).
-- Run once in the Supabase SQL editor after 0001–0004.
--
-- New roles:
--   stage_manager  sees and works only their own stage: Live / Off stage, backstage and recording checks, stage requirements
--   liaison        artist liaison team: call time, hair & make-up, photoshoot, shoot for every artist
-- Everyone already in the event (owner, controllers, POCs, viewers) sees the whole show; owner and controllers change anything.
-- Role names are compared as text below, so this file also works in one go in the SQL editor.

alter type public.member_role add value if not exists 'stage_manager';
alter type public.member_role add value if not exists 'liaison';

-- ---------- stages ----------
create table public.show_stages (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.events(id) on delete cascade,
  name text not null,
  sort int not null default 0,
  opens_at timestamptz,
  closes_at timestamptz,
  manager_label text not null default '',
  unique (event_id, name)
);

alter table public.event_members add column stage_id uuid references public.show_stages(id) on delete cascade;
alter table public.event_members add constraint event_members_stage_chk
  check ((role::text = 'stage_manager') = (stage_id is not null));

-- ---------- access helpers ----------
-- War room members (owner, controllers, POCs, viewers). Show crew are not war room members.
create or replace function public.is_member(eid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select public.is_owner() or exists (
    select 1 from public.event_members where event_id = eid and user_id = auth.uid()
      and role::text in ('controller', 'poc', 'viewer'))
$$;

create or replace function public.is_crew(eid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.event_members where event_id = eid and user_id = auth.uid()
                   and role::text in ('stage_manager', 'liaison'))
$$;

create or replace function public.is_liaison(eid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.event_members where event_id = eid and user_id = auth.uid() and role::text = 'liaison')
$$;

create or replace function public.my_stage(eid uuid) returns uuid
language sql stable security definer set search_path = public as $$
  select stage_id from public.event_members where event_id = eid and user_id = auth.uid() and role::text = 'stage_manager'
$$;

-- crew can open the event itself, read their own membership and "to everyone" broadcasts
drop policy events_read on public.events;
create policy events_read on public.events for select to authenticated using (public.is_member(id) or public.is_crew(id));
create policy members_read_self on public.event_members for select to authenticated using (user_id = auth.uid());
drop policy broadcasts_read on public.broadcasts;
create policy broadcasts_read on public.broadcasts for select to authenticated using (
  (public.is_member(event_id) and (dept_key is null or public.can_control(event_id) or dept_key = public.my_dept(event_id)))
  or (public.is_crew(event_id) and dept_key is null));

-- ---------- artists, slots, tasks, requirements ----------
create table public.show_artists (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.events(id) on delete cascade,
  name text not null,
  call_at timestamptz,
  hmu_start timestamptz, hmu_end timestamptz,
  photo_start timestamptz, photo_end timestamptz,
  shoot_start timestamptz, shoot_end timestamptz,
  recording boolean not null default false,   -- "Stand Up recording" artist (applies to their sets)
  notes text not null default '',
  sort int not null default 0,
  unique (event_id, name)
);

create table public.show_slots (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.events(id) on delete cascade,
  stage_id uuid not null references public.show_stages(id) on delete cascade,
  sort int not null default 0,
  kind text not null default 'set' check (kind in ('host', 'set', 'show', 'host_link', 'break', 'changeover')),
  title text not null,
  artist_id uuid references public.show_artists(id) on delete set null,
  planned_start timestamptz not null,
  planned_end timestamptz not null,
  backstage_at timestamptz,
  recording boolean not null default false,
  notes text not null default '',
  status text not null default 'upcoming' check (status in ('upcoming', 'live', 'done', 'skipped')),
  actual_start timestamptz,
  actual_end timestamptz,
  updated_by uuid references auth.users(id) on delete set null,
  updated_at timestamptz not null default now(),
  check (planned_end >= planned_start)
);
create index show_slots_stage on public.show_slots (stage_id, planned_start, sort);

create table public.show_tasks (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.events(id) on delete cascade,
  owner text not null check (owner in ('liaison', 'stage')),
  kind text not null check (kind in ('call', 'hmu', 'photo', 'shoot', 'backstage', 'rec_start', 'rec_saved')),
  artist_id uuid references public.show_artists(id) on delete cascade,
  slot_id uuid references public.show_slots(id) on delete cascade,
  stage_id uuid references public.show_stages(id) on delete cascade,
  due_at timestamptz,
  done boolean not null default false,
  done_at timestamptz,
  done_by uuid references auth.users(id) on delete set null,
  note text not null default '',
  check ((owner = 'liaison') = (artist_id is not null and slot_id is null)),
  check ((owner = 'stage') = (slot_id is not null and stage_id is not null))
);
create unique index show_tasks_artist_kind on public.show_tasks (artist_id, kind) where owner = 'liaison';
create unique index show_tasks_slot_kind on public.show_tasks (slot_id, kind) where owner = 'stage';

create table public.show_requirements (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.events(id) on delete cascade,
  stage_id uuid not null references public.show_stages(id) on delete cascade,
  text text not null check (length(trim(text)) > 0),
  done boolean not null default false,
  created_by uuid references auth.users(id) on delete set null default auth.uid(),
  created_at timestamptz not null default now(),
  done_by uuid references auth.users(id) on delete set null,
  done_at timestamptz
);

create table public.show_log (
  id bigserial primary key,
  event_id uuid not null references public.events(id) on delete cascade,
  stage_id uuid references public.show_stages(id) on delete cascade,
  slot_id uuid references public.show_slots(id) on delete set null,
  task_id uuid references public.show_tasks(id) on delete set null,
  action text not null,
  detail text not null default '',
  at timestamptz not null default now(),
  by uuid references auth.users(id) on delete set null default auth.uid()
);

-- ---------- tasks follow the line-up automatically ----------
-- artist: call time, HMU, photoshoot, shoot (liaison team). A task with no time is removed unless already done.
create or replace function public.sync_artist_tasks() returns trigger
language plpgsql security definer set search_path = public as $$
declare k text; due timestamptz;
begin
  foreach k in array array['call', 'hmu', 'photo', 'shoot'] loop
    due := case k when 'call' then new.call_at when 'hmu' then new.hmu_start when 'photo' then new.photo_start else new.shoot_start end;
    if due is null then
      delete from public.show_tasks where artist_id = new.id and kind = k and owner = 'liaison' and not done;
    else
      insert into public.show_tasks (event_id, owner, kind, artist_id, due_at) values (new.event_id, 'liaison', k, new.id, due)
      on conflict (artist_id, kind) where owner = 'liaison' do update set due_at = excluded.due_at;
    end if;
  end loop;
  return new;
end $$;
create trigger show_artists_tasks after insert or update on public.show_artists
  for each row execute function public.sync_artist_tasks();

-- slot: at backstage (acts), recording started / saved (recording slots). Stage manager's checks.
create or replace function public.sync_slot_tasks() returns trigger
language plpgsql security definer set search_path = public as $$
declare act boolean := new.kind in ('host', 'set', 'show', 'host_link');
begin
  if act and new.backstage_at is not null then
    insert into public.show_tasks (event_id, owner, kind, slot_id, stage_id, due_at)
    values (new.event_id, 'stage', 'backstage', new.id, new.stage_id, new.backstage_at)
    on conflict (slot_id, kind) where owner = 'stage' do update set due_at = excluded.due_at, stage_id = excluded.stage_id;
  else
    delete from public.show_tasks where slot_id = new.id and kind = 'backstage' and not done;
  end if;
  if act and new.recording then
    insert into public.show_tasks (event_id, owner, kind, slot_id, stage_id, due_at)
    values (new.event_id, 'stage', 'rec_start', new.id, new.stage_id, new.planned_start),
           (new.event_id, 'stage', 'rec_saved', new.id, new.stage_id, new.planned_end)
    on conflict (slot_id, kind) where owner = 'stage' do update set due_at = excluded.due_at, stage_id = excluded.stage_id;
  else
    delete from public.show_tasks where slot_id = new.id and kind in ('rec_start', 'rec_saved') and not done;
  end if;
  return new;
end $$;
create trigger show_slots_tasks after insert or update of kind, backstage_at, recording, planned_start, planned_end, stage_id
  on public.show_slots for each row execute function public.sync_slot_tasks();

-- an artist flagged for recording makes their slots recording slots
create or replace function public.artist_recording_to_slots() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.recording is distinct from old.recording then
    update public.show_slots set recording = new.recording where artist_id = new.id;
  end if;
  return new;
end $$;
create trigger show_artists_recording after update of recording on public.show_artists
  for each row execute function public.artist_recording_to_slots();

-- ---------- crew actions (checked here, not in the app) ----------
create or replace function public.show_slot_status(p_slot uuid, p_status text) returns void
language plpgsql security definer set search_path = public as $$
declare s public.show_slots;
begin
  select * into s from public.show_slots where id = p_slot for update;
  if s.id is null then raise exception 'slot not found'; end if;
  if not coalesce(public.can_control(s.event_id) or s.stage_id = public.my_stage(s.event_id), false) then
    raise exception 'only this stage''s manager or the war room can change this';
  end if;
  if p_status not in ('upcoming', 'live', 'done', 'skipped') then raise exception 'unknown status'; end if;
  if p_status = 'live' then
    -- whatever was live on this stage comes off now
    update public.show_slots set status = 'done', actual_end = now(), updated_by = auth.uid(), updated_at = now()
     where stage_id = s.stage_id and status = 'live' and id <> s.id;
    update public.show_slots set status = 'live', actual_start = coalesce(actual_start, now()), actual_end = null,
           updated_by = auth.uid(), updated_at = now() where id = s.id;
  elsif p_status = 'done' then
    update public.show_slots set status = 'done', actual_start = coalesce(actual_start, now()), actual_end = now(),
           updated_by = auth.uid(), updated_at = now() where id = s.id;
  elsif p_status = 'upcoming' then
    update public.show_slots set status = 'upcoming', actual_start = null, actual_end = null,
           updated_by = auth.uid(), updated_at = now() where id = s.id;
  else
    update public.show_slots set status = 'skipped', updated_by = auth.uid(), updated_at = now() where id = s.id;
  end if;
  insert into public.show_log (event_id, stage_id, slot_id, action, detail)
  values (s.event_id, s.stage_id, s.id, p_status, s.title);
end $$;

create or replace function public.show_task_set(p_task uuid, p_done boolean, p_note text default null) returns void
language plpgsql security definer set search_path = public as $$
declare t public.show_tasks;
begin
  select * into t from public.show_tasks where id = p_task for update;
  if t.id is null then raise exception 'task not found'; end if;
  if not coalesce(public.can_control(t.event_id)
          or (t.owner = 'liaison' and public.is_liaison(t.event_id))
          or (t.owner = 'stage' and t.stage_id = public.my_stage(t.event_id)), false) then
    raise exception 'you cannot tick this item';
  end if;
  update public.show_tasks
     set done = p_done, done_at = case when p_done then now() end, done_by = case when p_done then auth.uid() end,
         note = coalesce(p_note, note)
   where id = t.id;
  insert into public.show_log (event_id, stage_id, slot_id, task_id, action, detail)
  values (t.event_id, t.stage_id, t.slot_id, t.id, case when p_done then 'tick' else 'untick' end, t.kind || coalesce(': ' || p_note, ''));
end $$;

revoke execute on function public.show_slot_status, public.show_task_set from public, anon;
grant execute on function public.show_slot_status, public.show_task_set to authenticated;

-- ---------- access rules ----------
alter table public.show_stages enable row level security;
alter table public.show_artists enable row level security;
alter table public.show_slots enable row level security;
alter table public.show_tasks enable row level security;
alter table public.show_requirements enable row level security;
alter table public.show_log enable row level security;

-- read: war room sees all; liaison sees the whole line-up; a stage manager sees only their stage
create policy stages_read on public.show_stages for select to authenticated using (
  public.is_member(event_id) or public.is_liaison(event_id) or id = public.my_stage(event_id));
create policy slots_read on public.show_slots for select to authenticated using (
  public.is_member(event_id) or public.is_liaison(event_id) or stage_id = public.my_stage(event_id));
create policy artists_read on public.show_artists for select to authenticated using (
  public.is_member(event_id) or public.is_liaison(event_id)
  or exists (select 1 from public.show_slots s where s.artist_id = show_artists.id and s.stage_id = public.my_stage(show_artists.event_id)));
create policy tasks_read on public.show_tasks for select to authenticated using (
  public.is_member(event_id) or public.is_liaison(event_id) or stage_id = public.my_stage(event_id)
  or (owner = 'liaison' and exists (select 1 from public.show_slots s
        where s.artist_id = show_tasks.artist_id and s.stage_id = public.my_stage(show_tasks.event_id))));
create policy reqs_read on public.show_requirements for select to authenticated using (
  public.is_member(event_id) or stage_id = public.my_stage(event_id));
create policy log_read on public.show_log for select to authenticated using (public.is_member(event_id));

-- line-up changes: owner and controllers only
create policy stages_write on public.show_stages for all to authenticated
  using (public.can_control(event_id)) with check (public.can_control(event_id));
create policy artists_write on public.show_artists for all to authenticated
  using (public.can_control(event_id)) with check (public.can_control(event_id));
create policy slots_write on public.show_slots for all to authenticated
  using (public.can_control(event_id)) with check (public.can_control(event_id));
-- tasks are created by the line-up; ticking goes through show_task_set
-- requirements: the stage's manager or the war room
create policy reqs_insert on public.show_requirements for insert to authenticated with check (
  created_by = auth.uid() and (public.can_control(event_id) or stage_id = public.my_stage(event_id)));
create policy reqs_update on public.show_requirements for update to authenticated
  using (public.can_control(event_id) or stage_id = public.my_stage(event_id))
  with check (public.can_control(event_id) or stage_id = public.my_stage(event_id));
create policy reqs_delete on public.show_requirements for delete to authenticated using (public.can_control(event_id));
revoke update on public.show_requirements from authenticated;
grant update (done, done_by, done_at, text) on public.show_requirements to authenticated;

-- ---------- live updates ----------
alter publication supabase_realtime add table public.show_slots, public.show_tasks, public.show_requirements,
  public.show_artists, public.show_stages;
