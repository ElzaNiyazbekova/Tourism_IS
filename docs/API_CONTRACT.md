# API contract (agreed Week 10)  - Owner: Amina A. (architecture) with Aitore + frontend
Full machine-readable version: `/api/schema/` (OpenAPI) and Swagger UI at `/api/docs/` once the backend runs.

**Errors (always):** `{ "code", "message_key", "message", "field_errors": { field: [ {message_key, message} ] } }`
Extra keys are added per error, e.g. `next_available_departure`, `locked_until`. The frontend translates `message_key`.
**401** = not logged in, **403** = wrong role. Lists are paginated: `{count, next, previous, results}`.

## Phase 1 (implemented)
| Method + path | Who | Body / query | Success | Errors |
|---|---|---|---|---|
| GET `/health`, `/api/health` | public | - | 200 `{status, db, time}` | 503 db down |
| POST `/api/auth/register` | public | `email, password, full_name, phone?, preferred_language?` | 201 `{challenge_id, masked_email, expires_at, resend_available_at}`. **No JWT is issued.** | 400 field_errors (unique, password_too_short / _too_common / _entirely_numeric); 502 `email_delivery_failed` |
| POST `/api/auth/login` | public | `email or username, password` | 200 `{challenge_id, masked_email, expires_at, resend_available_at}`. **No JWT is issued.** Administrator may use `username: admin`; OTP is delivered to `mfa_email`. | 400 `mfa_email_not_configured`; 401 `invalid_credentials`; 423 `account_locked`; 502 `email_delivery_failed` |
| POST `/api/auth/verify-otp` | public | `challenge_id, otp` (exactly 6 numeric digits) | 200 `{access, refresh, user}` | 400 `invalid_challenge`, `challenge_expired`, `invalid_format`; 401 `invalid_otp`; 429 `too_many_attempts` |
| POST `/api/auth/resend-otp` | public | `challenge_id` | 200 `{challenge_id, masked_email, expires_at, resend_available_at}` | 400 `invalid_challenge`; 429 `resend_cooldown` / `resend_limit`; 502 `email_delivery_failed` |
| POST `/api/auth/logout` | public | - | 200 `{detail}`; frontend also clears stored JWTs | - |
| GET / PATCH `/api/me` | logged in | PATCH: `full_name, phone, preferred_language` | 200 user | 401 |
| GET `/api/destinations` | public | - | page of `{id, name, country}` | - |
| GET `/api/tours` | public | `destination, price_min, price_max, date_from, date_to, guide_lang, ordering (price,-price,duration,-duration,next,rating), lang, page` | page of tour cards | 400 invalid filter |
| GET `/api/tours/{id}` | public | `lang` | tour + `departures[]` (guide, start/end, seats_available) + `reviews[]` | 404 |
| POST `/api/bookings` | tourist | `departure, travelers_count, special_request?` | 201 booking (status `Pending`, `booking_ref` `BK-####`, `total_cost` frozen) | 404 `departure_not_found`; 409 `duplicate_booking`; 409 `departure_full` / 422 `departure_in_past` (both include `next_available_departure`) |
| GET `/api/bookings/mine` | tourist | `lang, page` | page of bookings | 401 / 403 |

## Phase 2 (implemented)
| Method + path | Who | Body / query | Success | Errors |
|---|---|---|---|---|
| GET `/api/bookings/{id}` | tourist (own) | `lang` | booking + `payments[]` | 404 `booking_not_found` (also for other people's bookings) |
| POST `/api/bookings/{id}/pay` | tourist (own) | `result`: `pay` or `fail` | 200 `{result, message_key (payment.success/failed), payment, booking}`; `pay` -> booking `Confirmed`, `fail` -> stays `Pending`, payment row `Failed` | 409 `already_paid`, `booking_not_payable`, `booking_expired`, `departure_in_past`; 404 |
| GET `/api/analytics/packages` | analyst, manager, admin | `lang` | `{packages:[{package_id,title,destination,is_active,active_bookings,completed_bookings,cancelled_bookings,revenue}], totals}`. **No personal data.** | 401 / 403 |
| GET, POST `/api/admin/tours` | manager, admin | tour with `translations:[{language_code,title,description}]` (English required) | 200 page / 201 | 400 field_errors |
| GET, PATCH `/api/admin/tours/{id}` | manager, admin | same, partial; translations are upserted | 200 | 400, 404 |
| POST `/api/admin/tours/{id}/deactivate` and `/activate` | manager, admin | - | 200 tour (no DELETE endpoint: deactivate instead) | 404 |
| GET, POST `/api/admin/departures` | manager, admin | `package, guide, start_at, end_at, seats_total` | 200 page / 201 | 400; 409 `guide_overlap` (+ `next_available_departure`) |
| GET, PATCH `/api/admin/departures/{id}` | manager, admin | same, partial | 200 | 409 `departure_has_bookings` (tour/guide/time of a booked departure), 409 `guide_overlap`, 400 `seats_total` below booked |
| POST `/api/admin/departures/{id}/deactivate` / `activate` | manager, admin | - | 200 | 409 `departure_has_bookings` (deactivate), 409 `guide_overlap` (activate) |
| GET `/api/admin/destinations`, `/api/admin/guides` | manager, admin | - | plain lists for dropdowns (guides without email/phone) | 401 / 403 |
| GET `/api/admin/audit-log` | **admin only** | `table, action, user (id), record (id), date_from, date_to (YYYY-MM-DD), page` | page (12) of `{id, created_at, action, table_name, record_id, user:{id,full_name,role} or null, old_value, new_value}`, newest first. No email / phone. **Read-only** (no POST/PATCH/DELETE). | 400 invalid filter, 401, 403 |
| GET `/api/admin/audit-log/facets` | admin | - | `{tables:[...], actions:[...]}` for the filter dropdowns | 401 / 403 |

Every admin change, booking creation and payment result is written to `audit_log` (`user: null` = the system, e.g. seed).

## Planned (frozen names so the frontend can start)
| Phase | Endpoint |
|---|---|
| 2 | Email OTP MFA for ALL roles (see `/api/auth/verify-otp`), more `/api/admin/*` (users, destinations) |
| 3 | GET `/api/search?q=&lang=` (tours, destinations, guides), GET `/api/guides/{id}`, POST `/api/bookings/{id}/cancel`, `/api/notifications`, `/api/reviews`, `/api/admin/audit-log`, guide dashboard |
