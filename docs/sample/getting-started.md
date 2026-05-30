# Getting Started

## Prerequisites

- Python 3.10+
- Node.js 18+ (for frontend tooling)
- PostgreSQL 14+

## Installation

```bash
git clone https://github.com/your-org/your-service
cd your-service
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your database credentials and API keys.

## Running locally

```bash
# Start the database
docker-compose up -d postgres

# Run migrations
python manage.py migrate

# Start the dev server
python manage.py runserver
```

The service will be available at http://localhost:8000.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `SECRET_KEY` | Yes | Django secret key (generate with `python -c "import secrets; print(secrets.token_hex(32))"`) |
| `ALLOWED_HOSTS` | Yes | Comma-separated list of allowed hostnames |
| `DEBUG` | No | Set to `true` for development (default: false) |

## First steps

1. Create a superuser: `python manage.py createsuperuser`
2. Access the admin at http://localhost:8000/admin
3. Import sample data: `python manage.py loaddata fixtures/sample.json`
