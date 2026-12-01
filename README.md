# Library Management System

This project runs as five FastAPI microservices behind an API Gateway. Each
service owns its own PostgreSQL database and can be started independently.

```text
gateway/
  main.py                   # API Gateway and service selector page
microservices/
  common.py                 # shared settings, JWT, errors and service auth
  run.py                    # starts one service using its configured port
  auth_membership/           # account and member models, schemas, API, migration
  catalogue/                # author, category, book and copy models, API, migration
  circulation/              # loan model, API, business rules and migration
  fine_management/           # fine and payment model, API and migration
  reporting/                 # report history, API and migration
scripts/
  seed.py                    # creates demo accounts, book and copies
tests/                       # microservice and API tests
docs/                        # architecture, database design and diagrams
```

## Services and databases

| Service | Owns | PostgreSQL database | Local API |
| --- | --- | --- | --- |
| Auth & Membership | users, roles, member profiles | `auth_membership` | `http://localhost:8001` |
| Catalogue | authors, categories, books, physical copies | `catalogue` | `http://localhost:8002` |
| Circulation | issues, returns, renewals and loan history | `circulation` | `http://localhost:8003` |
| Fine Management | fine amounts and payments | `fine_management` | `http://localhost:8004` |
| Reporting | report request audit records and live reports | `reporting` | `http://localhost:8005` |
| API Gateway | forwards client requests; owns no business data | none | `http://localhost:8000` |

Services use UUIDs for references across database boundaries. There are no
cross-database foreign keys. Circulation checks membership, copies and fines
through small internal HTTP endpoints; reporting reads loan data from
circulation. Internal endpoints require `INTERNAL_SERVICE_KEY` and should not
be exposed to clients. Inter-service requests are synchronous and use short
timeouts. This is a small training project, so it does not include a message
broker or distributed transaction coordinator.

## Configure PostgreSQL

Install and start PostgreSQL locally. Create these five databases using
pgAdmin or another PostgreSQL administration tool:

```sql
CREATE DATABASE auth_membership;
CREATE DATABASE catalogue;
CREATE DATABASE circulation;
CREATE DATABASE fine_management;
CREATE DATABASE reporting;
```

Copy `.env.example` to `.env`, then set the five service database URLs to use
your PostgreSQL username and password. Replace both example keys with random
values of at least 32 characters. Keep `.env` private and out of version
control. The `TEST_*_DATABASE_URL` entries must point to separate, disposable
PostgreSQL databases; create these additional databases if you plan to run the
integration tests:

```sql
CREATE DATABASE library_test_auth_membership;
CREATE DATABASE library_test_catalogue;
CREATE DATABASE library_test_circulation;
CREATE DATABASE library_test_fine_management;
CREATE DATABASE library_test_reporting;
```

The integration test suite clears the tables in these test databases.

## Run the services

Use Python 3.11 or newer. From the project root, copy `.env.example` to `.env`
if `.env` does not already exist. Then create a virtual environment and install
the dependencies:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Apply each service migration as described below. Start each process in a
separate terminal:

```powershell
python -m microservices.run auth_membership
python -m microservices.run catalogue
python -m microservices.run circulation
python -m microservices.run fine_management
python -m microservices.run reporting
python -m microservices.run gateway
```

Open the Gateway Swagger UI at `http://127.0.0.1:8000/docs` (or
`http://localhost:8000/docs`) and choose a service from the dropdown above the
API operations. Choose **Gateway Health** to run `GET /health` and see whether
each of the five services is available. The Gateway health endpoint is
`http://127.0.0.1:8000/health`. Individual service documentation is also
available at:

   - Auth & Membership: `http://localhost:8001/docs`
   - Catalogue: `http://localhost:8002/docs`
   - Circulation: `http://localhost:8003/docs`
   - Fine Management: `http://localhost:8004/docs`
   - Reporting: `http://localhost:8005/docs`

Client requests should normally go to port `8000`. A service can run by itself
when its database is available; workflows that call other services also need
those services running.

## Database migrations

Each service has an independent Alembic configuration and initial migration.
With the project's environment activated, apply the migrations from the root:

```powershell
python -m alembic -c microservices/auth_membership/alembic.ini upgrade head
python -m alembic -c microservices/catalogue/alembic.ini upgrade head
python -m alembic -c microservices/circulation/alembic.ini upgrade head
python -m alembic -c microservices/fine_management/alembic.ini upgrade head
python -m alembic -c microservices/reporting/alembic.ini upgrade head
```

Each service uses its own PostgreSQL database and Alembic migration. Apply all
five migrations before starting the services. The apps also call SQLAlchemy
`create_all()` at startup for local convenience; Alembic is the versioned
schema-change path.

## Demo accounts and seed data

Run the seed script after PostgreSQL is available and the environment variables
are set:

```powershell
python -m scripts.seed
```

It creates the demo librarian (`librarian@library.com` /
`Library@123`), member (`member@library.com` / `Member@123`), one example book
and three copies. Registration through `/auth/register` always creates a
`MEMBER`; librarian access is only assigned by the seed/admin process.

## API workflow

1. Register a member with `POST /auth/register`, or sign in with
   `POST /auth/login`. Use the returned bearer token in the `Authorization`
   header.
2. As a librarian, create a book and copies using `POST /books` and
   `POST /books/{book_id}/copies`.
3. As a librarian, issue a copy with `POST /loans/issue`, supplying the member
   and copy UUIDs.
4. A member can see their loans with `GET /loans/me` and renew one eligible
   loan once with `POST /loans/{loan_id}/renew`.
5. A librarian returns it with `POST /loans/{loan_id}/return`. An overdue
   return creates a fine in the Fine Management database.
6. Members can see their dues at `GET /fines/me`. A librarian can record a
   payment with `POST /fines/{fine_id}/pay`.
7. Librarians can view reports at `/reports/most-borrowed` and
   `/reports/member-activity`.

Detailed service ownership and diagrams are in
[docs/library_management_system_report.md](docs/library_management_system_report.md),
[docs/microservice_architecture.md](docs/microservice_architecture.md),
[docs/er_diagram.md](docs/er_diagram.md), [docs/use_case_diagram.md](docs/use_case_diagram.md)
and [docs/class_diagram.md](docs/class_diagram.md).

## Tests and known gaps

Run the test suite with:

```powershell
python -m pytest
```

The test suite includes integration checks for the five services and unit tests
for business rules. It requires the five dedicated PostgreSQL test databases
configured by `TEST_*_DATABASE_URL`; those test databases are cleared by the
integration tests. Use only disposable test databases here, never the
databases containing your normal library data. You do not need to start the
microservice or gateway processes to run the tests; PostgreSQL must be
available.

From a PowerShell terminal in the project root, activate the virtual
environment and run the coverage command:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -q --cov=microservices --cov=gateway --cov-report=term-missing
```

The latest verified run against PostgreSQL passed **19 tests** with **73%
coverage** across `microservices` and `gateway`. To show the run to someone,
keep the terminal open so the command and its final `passed` and `TOTAL`
coverage lines are visible.

Inter-service calls are synchronous, and reporting is calculated from
circulation data at request time. There is no distributed transaction
coordinator, reservation queue, notification job or frontend. Reservations,
email notifications and CSV export are stretch goals and are intentionally
not included.
