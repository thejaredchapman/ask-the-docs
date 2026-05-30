# Security Guide

## Credential management

**Never hardcode credentials in source code.** All secrets must be stored in environment variables or a secrets manager.

```python
# ✅ Correct
import os
db_password = os.environ["DB_PASSWORD"]

# ❌ Wrong — never do this
db_password = "my-secret-password"
```

Use `.env` files locally (never commit them). In production, use your platform's secrets management:
- AWS: Secrets Manager or Parameter Store
- GCP: Secret Manager
- Azure: Key Vault
- Kubernetes: Secrets (with encryption at rest enabled)

## Data classification

| Level | Examples | Handling |
|-------|----------|---------|
| Public | Marketing copy, open-source code | No restrictions |
| Internal | Architecture docs, runbooks | Internal networks only |
| Confidential | PII, credentials, financial data | Encrypted, access-logged |
| Restricted | Health records, legal data | Encrypted, audited, need-to-know |

Never store Confidential or Restricted data in logs, caches, or unencrypted storage.

## SQL parameterization

Always use parameterized queries. Never build SQL from user input:

```python
# ✅ Correct — parameterized
cursor.execute("SELECT * FROM users WHERE email = %s", (email,))

# ❌ Wrong — vulnerable to SQL injection
cursor.execute(f"SELECT * FROM users WHERE email = '{email}'")
cursor.execute("SELECT * FROM users WHERE email = '" + email + "'")
```

## PII handling

When handling personally identifiable information:

1. Collect only what you need (data minimization)
2. Encrypt at rest and in transit
3. Log access, not content
4. Implement deletion on request (right to erasure)
5. Never log PII fields (email, name, SSN, DOB, etc.)

## API security

- Validate and sanitize all input at the boundary
- Use parameterized queries, never string concatenation in SQL
- Implement rate limiting on all public endpoints
- Return generic error messages to clients (don't leak internal details)
- Use HTTPS everywhere; reject HTTP in production
