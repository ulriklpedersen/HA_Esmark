# Security & Privacy Policy

## Overview

The Esmark Home Assistant integration handles sensitive user credentials and property information. This document outlines the security measures implemented and privacy considerations.

## Credential Handling

### ✅ Secure Practices

1. **Config Entry Storage**
   - Credentials stored in Home Assistant's encrypted config entry system
   - **NOT** stored in YAML files or plain text
   - **NOT** exposed in logs or error messages
   - **NOT** passed in URL parameters

2. **Environment Protection**
   - No credentials in environment variables
   - No credentials in git history or comments
   - No example credentials in code

3. **API Headers**
   - Bearer token only in `Authorization` header
   - X-AUTH-TOKEN extracted from public login page at runtime
   - No credentials in URL query strings
   - No credentials in request body logging

### ❌ What NOT to Do

```python
# ❌ WRONG - Don't do this!
_LOGGER.debug(f"Logging in as {email} with password {password}")
_LOGGER.info(f"Bearer token: {token}")
url = f"https://api.example.com/login?password={password}"
```

```python
# ✅ CORRECT
_LOGGER.debug(f"Authenticating user {email}")
_LOGGER.debug("Fetching rental summary")
# Don't log tokens at all
```

## Data Protection

### Personal Information

The integration **deliberately does NOT expose**:
- Guest names
- Guest contact information
- Guest email addresses
- Payment information
- Booking reference details

### Data Retention

- **In Memory**: Only current session data retained
- **In Config Entry**: Only credentials and IDs (email, password, creditor_id, lodging_ids)
- **In Coordinator**: Only parsed rental data (reservations, blockings) for 30-minute cycle
- **No Persistent Storage**: No local database of historical bookings

### API Data Parsing

```python
# Example: Safe data extraction
reservation = Reservation(
    id=res_data.get("Id"),                    # ✅ Booking ID (safe)
    arrival_date=res_data.get("ArrivalDate"), # ✅ Date only (safe)
    # NOT extracting: GuestName, GuestEmail, etc.
)
```

## Authentication Security

### Token Lifecycle

1. **Login**
   - POST to `/login/owner/` with email and password
   - Receive bearer token from response
   - Token stored in config entry

2. **Session Verification**
   - Periodic `whoami` calls to verify session validity
   - Automatic reauthentication if 401 Unauthorized

3. **X-AUTH-TOKEN**
   - Static application key extracted from Esmark ejerlogin page
   - Fetched dynamically at login time (no user action needed)
   - Not stored in config entry
   - Cached in memory for performance
   - Public, non-sensitive value (embedded in frontend)
   - Automatically updated if Esmark rotates the key

### Session Handling

```python
# Session expires? Automatically handle it
except HTTP 401:
    trigger_reauthentication()
    # User gets prompted to re-enter credentials
```

## Network Security

### HTTPS Only

- All API calls use HTTPS
- API URLs hardcoded with https:// scheme
- No fallback to HTTP

### Timeout Protection

- 30-second timeout on all API requests
- Prevents hanging connections
- Protects against slowloris attacks

### Error Handling

```python
# ❌ WRONG - Exposes details
except Exception as err:
    _LOGGER.error(f"API error: {err}")  # Might contain token!
    raise

# ✅ CORRECT - Generic message
except Exception as err:
    _LOGGER.error("API error communicating with Esmark")
    raise UpdateFailed("Failed to fetch data") from err
```

## Code Review Checklist

Before adding features, verify:

- ✅ No hardcoded credentials
- ✅ No credentials in log statements
- ✅ No credentials in error messages
- ✅ Config entry used for storage
- ✅ HTTPS URLs only
- ✅ Error handling doesn't expose details
- ✅ No personal guest data exposed
- ✅ No passwords in comments
- ✅ Tokens only in proper headers
- ✅ Request timeouts implemented

## Testing Security

### Mock Credentials
```python
# tests/test_api.py
test_email = "test@example.com"       # ✅ Fake/generic
test_password = "password123"         # ✅ Fake/generic
test_token = "test_bearer_token"      # ✅ Obviously fake
```

### Never in Tests
```python
# ❌ NEVER commit these:
real_email = "user@example.com"
real_password = "actualPassword2024!"
real_token = "eyJhbGciOiJIUzI1NiIsInR..."
real_x_auth_token = "..."
```

## Deployment Security

### Before Publishing

- ✅ Remove all test/developer-specific credentials
- ✅ Audit log statements for credential leaks
- ✅ Verify no sensitive data in YAML examples
- ✅ Check git history for committed credentials
- ✅ Remove HAR files and captures
- ✅ Verify HTTPS endpoints

### Git Configuration

`.gitignore` includes:
- `*.har` - Network traffic captures
- `test_config.yaml` - Test configuration
- `__pycache__/` - Compiled files
- `.env` - Environment variables

### Environment Cleanup

```bash
# Before commit, verify no sensitive files are staged
git status
git diff --cached

# If credentials were staged:
git reset HEAD <file>
git checkout -- <file>
git log --all --pretty=format:"%H" -- <file> | xargs -I {} git filter-branch --tree-filter "rm -f <file>" {}
```

## Incident Response

### If Credentials Are Leaked

1. **Immediately**
   - Change Esmark password
   - Delete any git commits containing credentials

2. **Git History Cleanup**
   ```bash
   git filter-branch --force --index-filter \
     "git rm --cached --ignore-unmatch <file>" \
     --prune-empty -- --all
   git reflog expire --all --expire=now
   git gc --prune=now --aggressive
   git push --force --all
   ```

3. **Communication**
   - Notify users if real data was exposed
   - Release patched version

## Privacy Considerations

### User Data Collection

The integration:
- ✅ Collects only necessary data for functionality
- ✅ Stores data only in Home Assistant (not externally)
- ✅ Respects local-only operation
- ✅ Doesn't send analytics

The integration does NOT:
- ❌ Phone home with usage data
- ❌ Store data externally
- ❌ Share data with third parties
- ❌ Analyze usage patterns
- ❌ Send telemetry

## Compliance

### GDPR Considerations

The integration handles personal data minimally:
- Email address (necessary for login)
- Property IDs (necessary for functionality)
- Reservation dates (necessary for calendar)
- **Not**: Guest names, emails, or personal details

Users have the right to:
- ✅ Delete config entry (all data removed)
- ✅ Audit logs (via Home Assistant logs)
- ✅ Understand data usage (documented here)

### Data Deletion

Uninstalling the integration:
1. Removes config entry
2. Removes all cached data
3. Deletes all tokens and credentials
4. Removes all Home Assistant entities

## Reporting Security Issues

If you discover a security vulnerability:

1. **DO NOT** open a public issue
2. Email security concerns to the maintainer
3. Include:
   - Description of the issue
   - Steps to reproduce
   - Potential impact
   - Suggested fix

The maintainer will:
- Acknowledge receipt within 48 hours
- Investigate and develop fix
- Release patched version
- Credit researcher (if desired)

## Security Best Practices for Users

### Installation
- ✅ Install only from official HACS
- ✅ Verify manifest.json signature (future)
- ✅ Keep Home Assistant updated

### Configuration
- ✅ Use strong, unique password for Esmark
- ✅ Consider additional 2FA if Esmark supports it
- ✅ Don't share config files with credentials

### Maintenance
- ✅ Update integration regularly
- ✅ Monitor logs for unusual activity
- ✅ Reauthenticate if session seems compromised

## Future Security Enhancements

Planned improvements:
- [ ] API signature verification
- [ ] Manifest code signing
- [ ] Encrypted credential storage
- [ ] Rate limiting per property
- [ ] Audit logging of data access
- [ ] Token expiry tracking
- [ ] Automatic credential rotation

---

**Version**: 1.0
**Last Updated**: 2024-12-13
**Review Frequency**: Before each release
