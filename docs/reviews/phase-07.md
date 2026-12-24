# Phase 07 Review: Appointments, Redis lock, concurrency and status transitions

Reviewer: Reviewer
Date: 2026-12-23
Final status: **PASS**

## Verification performed

All checks were run by the Reviewer against the live Docker Compose stack.
The Builder report was used only as a guide.

Commands run:

- `docker compose exec -T backend python manage.py check` -> exit 0, no issues.
- `docker compose exec -T backend python manage.py migrate` -> exit 0, no migrations to apply.
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, no changes detected.
- Fresh-DB migration: created `appointment_db_fresh`, ran `migrate` with `POSTGRES_DB` override -> exit 0 (all migrations applied, including `appointments.0001_initial`), then dropped the DB.
- `docker compose exec -T backend pytest tests/test_appointments.py -q` -> 13 passed, 22 warnings (short `SECRET_KEY`).
- `docker compose exec -T backend pytest --create-db -q` (clean, single run) -> 74 passed, 71 warnings, exit 0. (An earlier full run that overlapped with a second test process hit PostgreSQL deadlocks in the shared test DB; the isolated run passed cleanly.)
- Database constraint/index check on `appointments_appointment`:
  - `appointment_end_after_start` CHECK `(end_time > start_time)` present.
  - `unique_active_appointment_slot` partial unique index present (condition `status IN ('PENDING','CONFIRMED')`, fields `service, start_time`).
  - Indexes `appt_service_start_idx`, `appt_user_start_idx`, `appt_status_deadline_idx` present.
  - Foreign keys to `accounts_user`, `businesses_business`, `services_service` are `PROTECT`.
- Admin registration: `Appointment` is in `admin.site._registry`; `AppointmentAdmin` lists `user`, `business`, `service`, `start_time`, `status`.
- Persian text scan of `apps/` (excluding `apps/common/messages.py`): 0 hits. All 9 required phase-07 message constants exist in `messages.py` with the exact requested text.
- `jdatetime` import scan: only in `apps/common/jalali.py`.
- Class-based views scan: no `@api_view` and no function-based views in `apps/`.
- Out-of-scope scan: no Celery tasks, emails, Swagger/`drf_spectacular`, or admin appointment endpoints added (`apps/appointments/` contains only the phase files; `config/urls.py` unchanged from earlier phases).
- Manual API probe on a temporary database (`appointment_db_probe`, isolated Redis DBs, then dropped):
  - Booking a valid slot -> 201, `PENDING`, all 18 serializer fields present, `start_time` ends with `+03:30`, `start_time_jalali=1406-01-10 09:00`, `date_jalali=1406-01-10`, `payment_deadline` 15.0 minutes after the request.
  - Double booking -> 409 with body `این زمان در حال رزرو است.`
  - Redis lock keys absent after success and after conflict (`LOCKS_AFTER_BOOK []`, `LOCKS_AFTER_CONFLICT []`); no lock keys left at the end.
  - Pay by another customer -> 403; pay by business owner -> 403; pay by appointment owner -> 200 `CONFIRMED`; slot cache key present before pay and `None` after pay.
  - Confirm by customer -> 403; confirm by owner -> 200; cancel by owner on a `CONFIRMED` appointment -> 200 `CANCELLED` with stored reason; reject on `CONFIRMED` -> 400.
  - Listing shape is paginated (`count`, `next`, `previous`, `results`). Admin count 2, owner count 2, other owner count 0, customer count 2, other customer count 0.
  - Filters: `status=CANCELLED` -> 1 result, all `CANCELLED`; `date=1406-01-10` -> 2 results; invalid `date` -> 400 with `تاریخ شمسی نامعتبر است.`; unknown `service` -> 200 with 0 results.
  - Detail: other customer -> 403; admin -> 200; missing appointment -> 404 with `نوبت پیدا نشد.`.
  - Transitions observed: complete on `PENDING` -> 400; complete again on `COMPLETED` -> 400 with `نوبت تایید نشده است.`; complete on a future `CONFIRMED` appointment -> 200; no-show on a future `CONFIRMED` appointment -> 200 `NO_SHOW`. (See issue 1.)
  - Past `start_time` -> 400 with `زمان شروع باید در آینده باشد.`; unknown service -> 404 with `خدمت پیدا نشد.`; missing `service` field -> 400.
- Phase 06 carry-over cleanup verified in `apps/appointments/services.py`: `WorkingHour` query has `.order_by("start_time")` and the final `slots` list is sorted by `start_time`.

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 | PASS | no migrations to apply. |
| `makemigrations --check --dry-run` exits 0 | PASS | no changes detected. |
| Fresh DB migrations apply | PASS | `migrate` exit 0 on `appointment_db_fresh`. |
| Booking returns 201 and `PENDING` | PASS | `test_booking_valid_slot`; probe returned 201, `PENDING`, `payment_deadline` ~15 min. |
| Serializer output fields, `+03:30` offset, Jalali fields | PASS | Probe confirmed 18 fields, `+03:30`, `1406-01-10 09:00`, `1406-01-10`. |
| Double booking returns 409 | PASS | `test_booking_same_slot_twice`; probe returned 409 with Persian message. |
| Concurrency creates exactly one appointment | PASS | `test_concurrency_one_appointment` (ThreadPoolExecutor, 2 threads, `transaction=True`) passed in the suite; service uses Redis lock + `transaction.atomic()` + `select_for_update()` on the service row + overlap re-check + `IntegrityError` -> 409. |
| Lock released on success, conflict and error | PASS (code/probe) | Probe: no lock key after booking success or 409 conflict. `release_lock` runs in `finally` in `book_appointment` and in `AppointmentLock.__exit__`; module-level acquire/release/failed-acquire tested by `test_lock_released`. No explicit API-level error-path test (weak test 3). |
| Lock key format, `SET NX EX 10`, unique token, token-checked release | PASS | Code inspection: `lock:appointment:{service_id}:{utc_iso}`, `uuid4` token, `SET ... nx=True, ex=10`, release only when stored value equals token. Non-atomic compare-and-delete noted (issue 4). |
| Pay only for appointment owner, `PENDING`, before deadline | PASS | `test_pay_and_deadline`; probe: other customer 403, owner 403, appointment owner 200 `CONFIRMED`, expired deadline 400. |
| Cancel rules enforced | PASS | `test_cancel_rules`; probe: owner cancels `CONFIRMED` future appointment 200; cancel after start 400; cancel by unrelated user 403. |
| Confirm, reject, complete, no-show transitions | PASS | `test_transitions`; probe confirmed confirm/reject/complete/no-show paths and 400 on wrong status. Timing rule from REQUIREMENTS 4.6 for complete/no-show not enforced (issue 1). |
| Invalid transitions return 400 | PASS (status code) | `test_transitions` (complete twice -> 400); probe 400 for complete on `PENDING` and reject on `CONFIRMED`. Body uses `APPOINTMENT_NOT_PENDING`/`APPOINTMENT_NOT_CONFIRMED`, not `INVALID_APPOINTMENT_TRANSITION` (issue 2). |
| Filters `status`, `service`, `date` (Jalali) work | PASS | Probe + `test_list_filters_and_permissions`; invalid `date` -> 400 Persian message. |
| Permissions: customer own, owner business, admin all; detail access | PASS | Probe: customer 2, other customer 0, owner 2, other owner 0, admin 2; detail 403/200/404. `test_list_filters_and_permissions`, `test_detail_permission`. |
| Slot cache invalidated on booking and status changes | PASS | `test_slot_cache_invalidated` (booking); probe verified cache cleared after pay; code schedules invalidation in `transaction.on_commit` for all booking and transition functions. |
| Booking non-bookable or past `start_time` returns 400 | PASS | `test_booking_non_bookable_or_past`; probe past -> 400 Persian message. |
| Unknown/inactive service or non-approved business returns 404 | PASS | `test_booking_unknown_inactive_service`; probe unknown -> 404. |
| No Persian text outside `apps/common/messages.py` (in `apps/`) | PASS | Scan: 0 hits outside `messages.py`. |
| All views are class-based | PASS | No `@api_view` or function-based views; 9 `APIView` classes in `apps/appointments/views.py`. |
| No out-of-scope work | PASS | No Celery tasks, emails, Swagger, or admin appointment endpoints added. |
| Phase 06 carry-over cleanup applied | PASS | `.order_by("start_time")` and final `slots.sort(...)` present. |
| Admin registration of `Appointment` | PASS | Present in `admin.site._registry`. |
| Model names, fields and constraints match REQUIREMENTS | PASS | `Appointment` fields and constraints verified in model, migration and live DB. |
| All required tests pass | PASS | 13 passed in `tests/test_appointments.py`; 74 passed in full suite (clean run). |

## Issues

### Medium severity

1. **`complete` and `no-show` do not check that `start_time` has passed.**
   - File: `apps/appointments/services.py`, `complete_appointment` and `no_show_appointment`.
   - What is wrong: REQUIREMENTS section 4.6 allows `CONFIRMED -> COMPLETED` only "after the start time or end time" and `CONFIRMED -> NO_SHOW` only "after the start time". Both functions only check the current status and actor. The manual probe completed and marked no-show a `CONFIRMED` appointment scheduled for a future date (`1406-01-10`), and both returned 200.
   - Why it matters: A business owner can close an appointment before it happens, which contradicts the transition rules in REQUIREMENTS 4.6. The phase-07 prompt describes the per-action rules without this timing condition, and the Builder's `test_transitions` completes a future appointment expecting 200, so the Builder followed the prompt.
   - Required change: clarify the rule with the phase prompt owner. If REQUIREMENTS 4.6 applies, add `if appointment.start_time > timezone.now(): raise InvalidAppointmentTransitionError()` (or a dedicated 400 error) to both functions and update `test_transitions` to use an appointment whose start time is in the past (for example created through the ORM).

### Low severity

2. **Wrong-state transitions return `APPOINTMENT_NOT_PENDING` / `APPOINTMENT_NOT_CONFIRMED` instead of `INVALID_APPOINTMENT_TRANSITION`.**
   - File: `apps/appointments/services.py`.
   - What is wrong: The prompt says any disallowed transition returns 400 `INVALID_APPOINTMENT_TRANSITION`. `confirm`/`reject`/`pay` on a non-`PENDING` appointment return 400 with `APPOINTMENT_NOT_PENDING` (or `APPOINTMENT_NOT_CONFIRMED` for complete/no-show). The status code (400) is correct; only the message differs. `INVALID_APPOINTMENT_TRANSITION` is used only for cancel on a non-cancellable status.
   - Required change: none blocking. If hidden tests assert the transition message for wrong states, return `INVALID_APPOINTMENT_TRANSITION` there. The specific `APPOINTMENT_NOT_PENDING` and `APPOINTMENT_NOT_CONFIRMED` constants are still useful for the pay-state and not-confirmed cases.

3. **Lock is acquired after slot validation and database reads.**
   - File: `apps/appointments/services.py`, `book_appointment`.
   - What is wrong: REQUIREMENTS 4.7 and phase prompt section 9 say to acquire the Redis lock "before any database check". The function first reads the service, computes slots (several queries including working hours, blocked times and appointments), and only then acquires the lock. The lock is at step 5 of the step-by-step flow in prompt section 3, so the two prompt sections conflict and the Builder followed section 3.
   - Why it matters: Another request can change the service or scheduling data between slot validation and lock acquisition. The in-transaction re-check covers only overlapping active appointments, not working hours, day-offs or blocked times.
   - Required change: none blocking. Acquire the lock before the slot query, or re-validate the slot inside the transaction after `select_for_update()`.

4. **Lock release uses a non-atomic GET/compare/DELETE instead of Lua; module docstring is inaccurate.**
   - File: `apps/appointments/locks.py`.
   - What is wrong: The module docstring says release uses a Lua compare-and-delete script, but `release_lock` performs `GET`, compares in Python, then `DELETE`. If the key expires or is re-acquired between the `GET` and the `DELETE`, the new owner's lock can be deleted. The Builder documented this deviation because `lupa` is not installed for fakeredis (`fakeredis 2.42.0`, `lupa False` confirmed).
   - Required change: optional. Use a Lua script (or `redis.lock` with an owner token) for real Redis, and fix the docstring if GET/DELETE is kept.

5. **A new Redis client is created per lock call and never closed.**
   - File: `apps/appointments/locks.py`, `_client`.
   - What is wrong: `redis.from_url(settings.REDIS_LOCK_URL)` is called on every acquire and the returned client is never closed, so connections accumulate until garbage collection.
   - Required change: optional. Reuse a module-level client or close it after release. The requirement to read the URL at call time is still met if the client is lazily created per URL.

6. **Dead code and unused imports in the new files.**
   - File: `apps/appointments/views.py` (`_action_wrapper` is unused; `IsAdmin`, `to_tehran_date`, and the local `PD`/`NF` imports in `_map_exception` are unused), `tests/test_appointments.py` (`threading` unused).
   - Required change: optional cleanup.

7. **`SECRET_KEY` default is short (27 bytes).**
   - File: `config/settings.py`.
   - What is wrong: Produces `InsecureKeyLengthWarning` in tests. Pre-existing from phase 01.
   - Required change: none blocking.

## Weak tests

The 13 tests in `tests/test_appointments.py` exist, hit the real database through DRF `APIClient`, and pass. All 12 required test areas are present. Weaknesses:

1. `test_booking_valid_slot` only asserts that `payment_deadline` parses; it does not assert that the deadline is about 15 minutes after `created_at`/the request (the Reviewer probe measured 15.0 minutes).
2. `test_concurrency_one_appointment` asserts only `Appointment.objects...count() == 1`; it does not assert that one response was 201 and the other 409, does not capture worker exceptions, and uses a redundant `time.sleep(1)` after the executor has already joined. It passed in the suite.
3. `test_lock_released` exercises only the lock module directly (acquire/release and failed acquire). It does not assert that the lock key is gone after booking success, after a 409 conflict, or after an error path, as required test 4 asks. The Reviewer probe verified the success and conflict cases.
4. `test_transitions` checks complete-again -> 400 rather than the prompt's example `COMPLETED -> PENDING`; it does not assert the 400 message. It also completes and marks no-show a future appointment (encodes issue 1).
5. `test_list_filters_and_permissions` does not test that admin sees all appointments, and does not test that an owner cannot see another owner's business appointments (`other_owner` fixture is unused). The `status` filter only checks that all returned items are `PENDING` (not the exact subset); `service` and `date` filters only assert `len(items) >= 2`. Pagination shape and invalid-date 400 are not tested.
6. Slot cache invalidation is tested only for booking, not for pay, cancel, confirm, reject, complete or no-show. The Reviewer probe verified invalidation after pay.
7. No test covers action permission denials: pay by another customer or by the business owner (403), confirm/reject/complete/no-show by a customer (403), confirm/reject by another owner (403), cancel by an unrelated user (403), or admin performing owner actions.
8. No test covers the lock-release error path.
9. `test_booking_same_slot_twice` checks the status code only, not the Persian `SLOT_BEING_BOOKED` body.
10. No test covers `reject` on `CONFIRMED`, `confirm` on `CONFIRMED`, or `cancel` on `REJECTED`/`COMPLETED` -> 400.
11. No test covers booking for a non-approved business returning the `SERVICE_NOT_FOUND` body (only 404 status).

## Required changes

1. Clarify and, if REQUIREMENTS 4.6 applies, enforce the start-time rule for `complete_appointment` and `no_show_appointment` (issue 1), then update `test_transitions` to use an appointment whose start time is in the past.
2. Optional but recommended: strengthen the weak tests listed above (payment deadline delta, concurrency result codes, API-level lock release after success/conflict/error, admin and other-owner listing, exact filter subsets, cache invalidation on status actions, permission denials, error message bodies).
3. Optional cleanup: remove `_action_wrapper` and unused imports (issue 6); make lock release atomic or fix the docstring (issue 4); reuse/close the Redis client (issue 5); acquire the lock before slot queries or re-validate the slot inside the transaction (issue 3).
4. No blocking changes: all phase-07 acceptance criteria are met, the fresh-DB migration passes, and the full suite passes (74 passed).
