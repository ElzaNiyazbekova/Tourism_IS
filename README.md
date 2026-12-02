# Tourism IS - Tourism Booking & Guide Platform

| | |
|---|---|
| **Lecture time** | Thursday, 8:00-11:00 |
| **Group number and name** | Thu-(8-11)_Team2_TourismIS |
| **Team number** | Team 2 |
| **Project name** | Tourism IS - Tourism Booking & Guide Platform |
| **Course** | INFT3107 Basics of Information Systems, KBTU |

## Team

| Student ID | GitHub username | My contribution |
|---|---|---|
| 24B031923 | [ElzaNiyazbekova](https://github.com/ElzaNiyazbekova) | Data and database: relational schema, SQL constraints, booking data dictionary, ER diagram, review eligibility (paid and completed tours only), audit-log pagination |
| 24B031937 | [senbame](https://github.com/senbame) | Testing and integration: staff booking-exception queue (status repair, rejection, merging), tests, shared work on dashboard and CSV |
| 24B031796 | Azhnskl  | Application development: tour catalogue and booking flow, catalogue filters, favorites, guide cabinet, admin dashboard statistics and CSV export, Render/Neon deployment |
| 24B032115 | [aminasshk](https://github.com/aminasshk) | Systems analysis: requirements and acceptance checks, Russian and Kazakh translations, test report and demo script |
| 24B031628 | [Sapok-prog](https://github.com/Sapok-prog) | Architecture and security: role permissions, account lock, exception handling, audit date filters, seat handover (FlexBook) |

## What the system does

Tourism IS is a web platform for guided excursions in Kazakhstan.

- **Tourists** search tours, pick a departure date, book seats, pay (mock payment), save favorites and leave reviews after a paid and completed tour.
- **Guides** see their assigned departures in the guide cabinet.
- **Managers and admins** manage tours and departures, handle booking exceptions, view statistics and export CSV reports.
- **Analysts** view reports.

The interface is available in **English, Russian and Kazakh**.

Stack: Angular 20 + ngx-translate (frontend), Django 5 + Django REST Framework (backend), PostgreSQL 16 (SQLite for a quick local demo), Docker Compose, Render + Neon for deployment.

## Demo components status

| Component | Status | Where in the code |
|---|---|---|
| **5+ functions**: tour catalogue, booking with seat check, mock payment, favorites, guide cabinet, paid-tour reviews, booking exceptions | Works | [`frontend/src/app/app.routes.ts`](frontend/src/app/app.routes.ts), [`backend/bookings/`](backend/bookings/), [`backend/catalog/`](backend/catalog/) |
| **Multi-language** (EN / RU / KK, runtime switch) | Works | [`frontend/public/i18n/`](frontend/public/i18n/) |
| **Search** (keyword in title/description in all languages, filters by destination, dates, price) | Works | [`backend/catalog/views.py`](backend/catalog/views.py) |
| **Admin panel** (role-protected bookings list, statistics, CSV export, exception queue, audit log) | Works (known issue: 1 failing review-queue test, see below) | [`backend/bookings/admin_views.py`](backend/bookings/admin_views.py), [`backend/bookings/audit_views.py`](backend/bookings/audit_views.py) |

## How to run

### Requirements

- Python 3.12, Node.js 22 + npm
- For the Docker option: Docker with Docker Compose v2

### Option A - Docker (PostgreSQL)

```bash
git clone https://github.com/ElzaNiyazbekova/Tourism_IS.git
cd Tourism_IS
./scripts/init_env.sh          # creates .env from .env.example and generates secrets
docker compose up --build
```

Open http://localhost:4200

### Option B - without Docker (SQLite)

Terminal 1 (backend):

```bash
cp .env.example .env
# in .env set: DJANGO_SECRET_KEY, DEMO_PASSWORD, DB_ENGINE=sqlite
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000
```

Terminal 2 (frontend):

```bash
cd frontend
npm ci
npm start
```

Open http://localhost:4200. The dev server proxies `/api` to port 8000.

### Demo accounts

All demo accounts use the password you set in `DEMO_PASSWORD` in your `.env`.

| Role | Email |
|---|---|
| Tourist | tourist1@example.com ... tourist5@example.com |
| Guide | guide1@example.com ... guide6@example.com |
| Manager | manager@example.com |
| Analyst | analyst@example.com |
| Admin | admin@example.com (open `/admin/dashboard`) |

### Run tests

```bash
cd backend
python manage.py test
```

## Repository structure

| Path | What is inside |
|---|---|
| `backend/` | Django source code: `config`, `core`, `accounts`, `catalog`, `bookings`, `flexbook` |
| `frontend/` | Angular source code; translations in `frontend/public/i18n/` |
| `db/` | SQL: schema, constraints, constraint check script, analytics queries |
| `docs/` | Aim, objectives, competitor analysis, SWOT, use-case diagram, ER diagram, data dictionary, API contract |
| Seed data | `python manage.py seed_demo` (fictional: 10 tours, 30 departures, 50 bookings) |
| `scripts/` | `init_env.sh`, `export_schema.sh` |
| `.env.example` | Template of all environment variables (no real secrets) |
| `AI_USAGE.md` | Which AI tools we used and how we checked the results |

## Known issues

- One Django test fails: the review queue should exclude expired bookings without a successful payment. Fix planned before the final.
- Payments are simulated (mock), no real payment provider.