-- Beacon War Room: full artist flow on show day. Run once in the Supabase SQL editor after 0005.
-- Adds "Arrived at venue" (due at call time) next to "Call artist" (the liaison phones the artist with
-- directions, due 60 minutes before call time). On stage / Set done are the slot's Go live / Off stage.
-- Existing line-up and ticks are kept.

alter table public.show_tasks drop constraint if exists show_tasks_kind_check;
alter table public.show_tasks add constraint show_tasks_kind_check
  check (kind in ('call', 'arrival', 'hmu', 'photo', 'shoot', 'backstage', 'rec_start', 'rec_saved'));

create or replace function public.sync_artist_tasks() returns trigger
language plpgsql security definer set search_path = public as $$
declare k text; due timestamptz;
begin
  foreach k in array array['call', 'arrival', 'hmu', 'photo', 'shoot'] loop
    due := case k
      when 'call' then new.call_at - interval '60 minutes'
      when 'arrival' then new.call_at
      when 'hmu' then new.hmu_start
      when 'photo' then new.photo_start
      else new.shoot_start end;
    if due is null then
      delete from public.show_tasks where artist_id = new.id and kind = k and owner = 'liaison' and not done;
    else
      insert into public.show_tasks (event_id, owner, kind, artist_id, due_at) values (new.event_id, 'liaison', k, new.id, due)
      on conflict (artist_id, kind) where owner = 'liaison' do update set due_at = excluded.due_at;
    end if;
  end loop;
  return new;
end $$;

-- rebuild the artist checks for every existing artist (keeps ticks already made)
update public.show_artists set call_at = call_at;
