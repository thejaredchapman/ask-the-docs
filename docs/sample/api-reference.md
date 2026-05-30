# API Reference

## Authentication

All API requests require a Bearer token in the `Authorization` header:

```
Authorization: Bearer <your-api-token>
```

Tokens are issued per user from the `/api/v1/auth/token` endpoint.

### POST /api/v1/auth/token

Request:
```json
{ "username": "jsmith", "password": "..." }
```

Response:
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

Use environment variables to store tokens — never hardcode them in source code.

## Endpoints

### GET /api/v1/users

Returns a paginated list of users. Requires `admin` scope.

Query params:
- `page` (int, default 1)
- `per_page` (int, default 20, max 100)
- `search` (string, optional)

### GET /api/v1/users/:id

Returns a single user by ID. Requires `read:users` scope.

### POST /api/v1/users

Creates a new user. Requires `write:users` scope.

Request body:
```json
{
  "email": "user@example.com",
  "name": "Jane Smith",
  "role": "viewer"
}
```

## Rate limiting

- 100 requests per minute per API token
- 1000 requests per hour per IP
- Rate limit headers: `X-RateLimit-Remaining`, `X-RateLimit-Reset`

## Error responses

All errors follow this format:

```json
{
  "error": "not_found",
  "message": "User with id 42 not found",
  "status": 404
}
```

Common error codes:
- `unauthorized` (401) — missing or invalid token
- `forbidden` (403) — valid token but insufficient scope
- `not_found` (404) — resource does not exist
- `rate_limited` (429) — too many requests
