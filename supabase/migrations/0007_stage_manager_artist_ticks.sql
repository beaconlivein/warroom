-- Beacon War Room: a stage manager can also tick HMU, photoshoot and shoot for artists with a slot on their
-- stage (the liaison still can too). Call and Arrived stay with the liaison. Run once in the Supabase SQL editor.

create or replace function public.show_task_set(p_task uuid, p_done boolean, p_note text default null) returns void
language plpgsql security definer set search_path = public as $$
declare t public.show_tasks;
begin
  select * into t from public.show_tasks where id = p_task for update;
  if t.id is null then raise exception 'task not found'; end if;
  if not coalesce(public.can_control(t.event_id)
          or (t.owner = 'liaison' and public.is_liaison(t.event_id))
          or (t.owner = 'liaison' and t.kind in ('hmu', 'photo', 'shoot') and exists (
                select 1 from public.show_slots s where s.artist_id = t.artist_id and s.stage_id = public.my_stage(t.event_id)))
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

revoke execute on function public.show_task_set from public, anon;
grant execute on function public.show_task_set to authenticated;
