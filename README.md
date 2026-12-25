# 📚 BookStore

An online bookstore built with **Django 5.2**: a public catalogue with search and filters, a session cart, checkout with **Stripe** test payments, role-based access for staff, and a Ukrainian/English interface.

The project started as coursework for a Hillel IT School course and is being developed further as a portfolio project.

## Features

- **Catalogue:** search by title or author, filter by category and availability, pagination.
- **REST API:** Django REST Framework with JWT authentication, filtering, pagination, throttling and Swagger documentation.
- **Async JSON API:** read-only endpoints built with Django async views and the async ORM.
- **Cart:** stored in the session, so guests can use it too; stock is checked when books are added.
- **Checkout:** order creation inside a database transaction with row locking (`select_for_update`), and a confirmation email sent after commit.
- **Payments:** Stripe Checkout (test mode). Orders are marked as paid only by a **signature-verified webhook**; duplicate events are safe.
- **Roles:** Customers, Managers (add/edit books) and Administrators (also delete books).
- **i18n:** Ukrainian (default) and English, with a language switcher.
- **Infrastructure:** Docker Compose with PostgreSQL and Redis; SQLite and an in-memory cache for local development.
- **Observability:** request timing middleware (`X-Response-Time-ms` header and log file), Django Debug Toolbar in debug mode.

## Tech stack

| Area | Tools |
|---|---|
| Backend | Python 3.13+, Django 5.2 |
| REST API | Django REST Framework, Simple JWT, django-filter, drf-spectacular, django-cors-headers |
| Database | PostgreSQL 16 (Docker) / SQLite (local) |
| Cache | Redis 7 (Docker) / LocMemCache (local) |
| Payments | Stripe Checkout + webhooks (`stripe` SDK 17) |
| Tests | pytest, pytest-django, factory_boy, pytest-cov |
| DevOps | Docker, Docker Compose |

## Project structure

```text
bookstore/
├── accounts/          # Custom User model, registration, user groups
│   └── management/commands/setup_groups.py
├── api/               # REST API: serializers, viewsets, filters, permissions
├── catalog/           # Book and Category models, catalogue pages, async JSON API
├── orders/            # Cart, orders, checkout and Stripe payments
│   ├── cart.py        # Session cart
│   ├── services.py    # Order creation (business logic)
│   ├── payments.py    # Redirect to Stripe Checkout
│   ├── webhooks.py    # Payment confirmation from Stripe
│   └── money.py       # UAH -> kopiykas conversion for Stripe
├── config/            # Settings, URLs, middleware
├── locale/            # uk / en translations
├── tests/             # pytest tests and factories
│   └── api/           # REST API tests (APIClient)
├── AI_REVIEW.md       # AI-assisted code review
├── AI_PROMPTS.md      # Prompts used with AI
└── COVERAGE.md        # Test coverage report
```

## Getting started (local)

Requirements: Python 3.13+ and Git.

```bash
git clone git@github.com:hastos30/bookstore.git
cd bookstore

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Set DJANGO_SECRET_KEY in .env, e.g. generate one with:
# python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

Leave `DB_HOST` unset to use SQLite. Then:

```bash
python manage.py migrate
python manage.py setup_groups      # create Customers / Managers / Administrators
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. The admin panel is at `/admin/`.

## Running with Docker

```bash
cp .env.example .env               # fill in DJANGO_SECRET_KEY and POSTGRES_* values
docker compose up --build
```

The entrypoint script runs `check`, `migrate` and `collectstatic` before starting the server on <http://127.0.0.1:8000/>. To create groups and an admin user:

```bash
docker compose exec web python manage.py setup_groups
docker compose exec web python manage.py createsuperuser
```

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | yes | Django secret key |
| `DJANGO_DEBUG` | no | `True` enables debug mode and the Debug Toolbar (default `False`) |
| `DB_HOST`, `DB_PORT` | no | If `DB_HOST` is set, PostgreSQL is used instead of SQLite |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | with PostgreSQL | Database credentials |
| `REDIS_URL` | no | Redis URL (Docker only) |
| `STRIPE_SECRET_KEY` | for payments | Test key, must start with `sk_test_` |
| `STRIPE_PUBLISHABLE_KEY` | for payments | Test publishable key |
| `STRIPE_WEBHOOK_SECRET` | for payments | Webhook signing secret, starts with `whsec_` |
| `STRIPE_CURRENCY` | no | Currency code (default `uah`) |
| `CORS_ALLOWED_ORIGINS` | no | Comma-separated origins of frontends that may call the API (default `http://localhost:3000,http://127.0.0.1:3000`) |
| `EMAIL_BACKEND`, `DEFAULT_FROM_EMAIL`, `EMAIL_*` | no | Email settings; by default emails are printed to the console |

`.env` is listed in `.gitignore`. Never commit real keys.

## User roles

`python manage.py setup_groups` creates three groups:

| Group | Permissions |
|---|---|
| Customers | Browse, buy, see own orders (assigned automatically on sign-up) |
| Managers | + add and edit books |
| Administrators | + delete books |

## Payments (Stripe test mode)

1. Put your **test** keys into `.env` (`sk_test_...`, `pk_test_...`).
2. Forward webhooks to your local server with the [Stripe CLI](https://docs.stripe.com/stripe-cli):

   ```bash
   stripe listen --forward-to localhost:8000/orders/stripe/webhook/
   ```

   Copy the printed `whsec_...` secret into `STRIPE_WEBHOOK_SECRET`.
3. Pay with the test card `4242 4242 4242 4242`, any future date and any CVC.

How the payment flow works:

1. `order_create` creates a **pending** order; stock is *not* deducted yet.
2. `create_checkout_session` redirects the user to Stripe. An expired session is replaced; a completed one is never paid twice.
3. Stripe calls `stripe_webhook`. The signature, session ID, currency and amount are verified, then stock is deducted and the order becomes **paid**. If a book ran out of stock in the meantime, the order goes to **payment_review** for manual handling.

## REST API

Interactive documentation: <http://127.0.0.1:8000/api/docs/> (OpenAPI schema: `/api/schema/`).

| Method | URL | Who | Description |
|---|---|---|---|
| POST | `/api/token/` | everyone | Get `access` (15 min) and `refresh` (7 days) tokens |
| POST | `/api/token/refresh/` | everyone | Get a new `access` token |
| POST | `/api/token/verify/` | everyone | Check a token |
| GET | `/api/books/`, `/api/books/<id>/` | everyone | Books with nested categories |
| POST, PUT, PATCH | `/api/books/`, `/api/books/<id>/` | Managers, Administrators | Add or change a book |
| DELETE | `/api/books/<id>/` | Administrators | Delete a book (409 if it has been ordered) |
| GET | `/api/categories/`, `/api/categories/<id>/` | everyone | Categories with book counts |
| POST, PUT, PATCH, DELETE | `/api/categories/`, `/api/categories/<id>/` | staff (`is_staff`) | Manage categories (409 when deleting one with books) |
| GET | `/api/cart/` | logged-in user | Own cart with items and totals |
| POST | `/api/cart/items/` | logged-in user | Add a book: `{"book_id": 1, "quantity": 2}` |
| PATCH, DELETE | `/api/cart/items/<id>/` | logged-in user | Change the quantity or remove an item |
| DELETE | `/api/cart/clear/` | logged-in user | Empty the cart |
| GET | `/api/orders/`, `/api/orders/<id>/` | logged-in user | Own orders; staff can read all orders |
| POST | `/api/orders/` | logged-in user | Create an order from the cart; optional `{"email": "..."}` |
| POST | `/api/orders/<id>/cancel/` | order owner | Cancel a pending order if its payment has not been started |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/token/ \
    -H "Content-Type: application/json" \
    -d '{"username": "user", "password": "password"}'

curl http://127.0.0.1:8000/api/cart/ -H "Authorization: Bearer <access token>"
```

- **Pagination:** 20 items per page, `?page=2`.
- **Book filters:** `category` (slug), `author`, `min_price`, `max_price`, `in_stock=true|false`, `search` (title or author), `ordering=price|-price|title|author`.
- **Order filters:** `status`, `created_after`, `created_before` (dates, `YYYY-MM-DD`).
- **Throttling:** 60 requests per minute for guests, 120 for logged-in users, 5 login attempts per minute from one IP.
- **Cart:** the API cart is stored in the database and belongs to the user. The website cart is stored in the session, so these are two separate carts.

## Async JSON API

| Method | URL | Description |
|---|---|---|
| GET | `/api/async/books/` | Up to 50 books; supports `search`, `category`, `availability=in_stock` |
| GET | `/api/async/books/<id>/` | One book |
| GET | `/api/async/categories/stats/` | Categories with book counts |

## Tests

```bash
pytest                                    # all tests (224)
pytest --cov --cov-report=term-missing    # with coverage
pytest --cov --cov-report=html            # HTML report in htmlcov/
```

Current coverage: **100%** for the models (`Order`, `OrderItem`, `User`, `Book`, `Category`) and **~88%** for the whole project. See [COVERAGE.md](COVERAGE.md) for details.

## Translations

The interface is in Ukrainian by default; English is available through the language switcher. After changing translatable strings:

```bash
python manage.py makemessages -l en -l uk
python manage.py compilemessages          # requires GNU gettext
```

## AI Usage

This project was improved with the help of **Claude (Anthropic)** as part of a homework assignment on using AI in development. AI was used as an assistant: every suggestion was reviewed, many were changed or rejected, and all changes were verified with tests.

| Task | What AI did | Result |
|---|---|---|
| Code review | Reviewed `order_create`, `create_checkout_session` and the Stripe webhook | 23 recommendations: 15 applied fully or partly, 8 rejected with reasons. See [AI_REVIEW.md](AI_REVIEW.md) |
| Bug fixes found during review | Expired Stripe sessions, a misleading "create a new order" message after payment, wrong English translations | Fixed, with regression tests |
| Test generation | Tests for the `Order`, `OrderItem` and `User` models, plus factories | 27 model tests, 100% model coverage. Each test is marked `# Generated with AI, reviewed and modified` |
| Documentation | Docstrings for all 17 views, this README | Google-style docstrings in English |

**Prompts:** the full list (in Russian, the language I worked in) is in [AI_PROMPTS.md](AI_PROMPTS.md). I rewrote them in my own words after the work, as I would phrase the tasks if I did them again. The main ones, translated:

- *Code review:* "Review `order_create`, `create_checkout_session` and the Stripe webhook. Look for bugs and for security, logic and performance problems. For each problem say how critical it is, when it can happen and how to fix it. Also say what should NOT be changed and why. Take into account the library versions installed in the project (Django 5.2, stripe 17.1) and check your recommendations."
- *Model tests:* "Write tests for the `Order`, `OrderItem` and `User` models with pytest, pytest-django and factory_boy: defaults, `__str__` in Ukrainian and English, model methods, calling `mark_as_paid` twice, choices validation, constraints, PROTECT/CASCADE, and the price/title snapshot in `OrderItem`. One check per test, clear names, no database mocks."
- *Docstrings:* "Add English Google-style docstrings to all views, including class-based views and their overridden methods: what the view does, HTTP methods, parameters, permissions, redirects and errors. Don't state the obvious. The description must match how the code really works. Don't change the code itself."

**What I learned:** AI review is most useful as a second opinion. It finds real problems (an expired Stripe session made an order impossible to pay), but some suggestions sound good and are wrong for this project. For example, a custom Stripe idempotency key would have broken the expired-session fix. Every recommendation needs to be checked against the code and the tests.
