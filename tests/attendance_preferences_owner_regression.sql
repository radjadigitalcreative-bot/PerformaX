-- Uses active sessions and existing fixtures. Never commits test changes.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '25s';
DO $test$
DECLARE
  owner_session record;
  fixture record;
  original_assignments jsonb;
  updated_rows integer;
BEGIN
  SELECT s.id AS session_id, s.user_id INTO STRICT owner_session
  FROM auth.sessions s JOIN public.profiles p ON p.id=s.user_id
  JOIN public.roles r ON r.id=p.role_id
  WHERE p.is_active AND lower(r.role_name)='owner'
    AND (s.not_after IS NULL OR s.not_after > now())
  ORDER BY s.updated_at DESC NULLS LAST LIMIT 1;

  SELECT pref.user_id, us.store_id, sh.id AS shift_id INTO STRICT fixture
  FROM public.employee_attendance_preferences pref
  JOIN public.profiles p ON p.id=pref.user_id AND p.is_active
  JOIN public.user_stores us ON us.user_id=pref.user_id AND us.store_id<>pref.default_store_id
  JOIN public.stores st ON st.id=us.store_id AND st.is_active
  JOIN public.shifts sh ON sh.store_id=us.store_id AND sh.is_active
  ORDER BY pref.user_id, us.store_id, sh.id LIMIT 1;

  SELECT jsonb_agg(to_jsonb(us) ORDER BY us.id) INTO original_assignments
  FROM public.user_stores us WHERE us.user_id=fixture.user_id;
  PERFORM set_config('request.jwt.claims', jsonb_build_object(
    'role','authenticated','sub',owner_session.user_id,'session_id',owner_session.session_id)::text,true);
  SET LOCAL ROLE authenticated;
  PERFORM public.require_active_account();
  UPDATE public.employee_attendance_preferences
  SET default_store_id=fixture.store_id, default_shift_id=fixture.shift_id
  WHERE user_id=fixture.user_id;
  GET DIAGNOSTICS updated_rows = ROW_COUNT;
  IF updated_rows<>1 THEN RAISE EXCEPTION 'Owner could not save one preference'; END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.employee_attendance_preferences p
    WHERE p.user_id=fixture.user_id AND p.default_store_id=fixture.store_id
      AND p.default_shift_id=fixture.shift_id
  ) THEN RAISE EXCEPTION 'Office/shift not saved'; END IF;

  BEGIN
    UPDATE public.user_stores SET is_primary=is_primary WHERE user_id=fixture.user_id;
    RAISE EXCEPTION 'Direct account assignment update was not blocked';
  EXCEPTION WHEN insufficient_privilege THEN
    IF sqlerrm<>'ACCOUNT_SERVER_ONLY' THEN RAISE; END IF;
  END;
  RESET ROLE;
  IF original_assignments IS DISTINCT FROM (
    SELECT jsonb_agg(to_jsonb(us) ORDER BY us.id)
    FROM public.user_stores us WHERE us.user_id=fixture.user_id
  ) THEN RAISE EXCEPTION 'Saving preferences changed account assignments'; END IF;
END
$test$;

ROLLBACK;
