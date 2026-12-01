-- Keep attendance defaults separate from protected account store assignments.
-- Run this transaction on installations that already have attendance preferences.
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $migration$
DECLARE
  original text := pg_get_functiondef('public.sync_employee_attendance_preferences()'::regprocedure);
  legacy text := 'IF NEW.default_store_id IS NOT NULL THEN[[:space:]]+UPDATE public[.]user_stores SET is_primary=[(]store_id=NEW[.]default_store_id[)] WHERE user_id=NEW[.]user_id;[[:space:]]+END IF;';
  replacement text := '-- Attendance defaults do not change account store assignments.';
  patched text;
BEGIN
  patched := regexp_replace(original, legacy, replacement);
  IF patched = original THEN
    IF strpos(original, replacement) > 0 THEN RETURN; END IF;
    RAISE EXCEPTION 'Unexpected attendance preferences trigger definition';
  END IF;
  IF patched ~ legacy OR strpos(patched, 'PERFORM public.fn_auto_scheduler()') = 0 THEN
    RAISE EXCEPTION 'Attendance trigger patch does not match the expected scope';
  END IF;
  EXECUTE patched;
END
$migration$;
COMMIT;
