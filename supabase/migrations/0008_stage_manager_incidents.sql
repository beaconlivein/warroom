-- Beacon War Room: stage managers can raise incidents (with a photo), and tick only their stage's checks
-- (Backstage, On stage, Set done, Rec on, Rec saved). Artist Call / Arrived / HMU / Photo / Shoot stay with the
-- liaison and the war room. Replaces 0007 if that was run. Run once in the Supabase SQL editor; safe to run again.

create or replace function public.is_stage_manager(eid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select public.my_stage(eid) is not null
$$;

-- raise an incident: war room controllers / POCs as before, plus stage managers
drop policy if exists incidents_insert on public.incidents;
create policy incidents_insert on public.incidents for insert to authenticated with check (
  raised_by = auth.uid() and status = 'open' and closed_at is null
  and (public.can_act(event_id) or public.is_stage_manager(event_id)));

-- anyone can read back the incidents they raised themselves (war room members already read all)
drop policy if exists incidents_read_own on public.incidents;
create policy incidents_read_own on public.incidents for select to authenticated using (raised_by = auth.uid());

-- incident photo upload (storage exists only on Supabase, not in a bare Postgres)
do $$
begin
  if exists (select 1 from pg_namespace where nspname = 'storage') then
    execute 'drop policy if exists proofs_upload on storage.objects';
    execute $p$create policy proofs_upload on storage.objects for insert to authenticated
      with check (bucket_id = 'proofs' and (public.can_act(((storage.foldername(name))[1])::uuid)
                  or public.is_stage_manager(((storage.foldername(name))[1])::uuid)))$p$;
  end if;
end $$;

-- ticks: the liaison ticks artist checks, a stage manager only their own stage's checks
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

revoke execute on function public.show_task_set, public.is_stage_manager from public, anon;
grant execute on function public.show_task_set, public.is_stage_manager to authenticated;
