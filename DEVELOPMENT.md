# Esmark Home Assistant Integration - Development Notes

## Project Status: Phase 1 Complete ✓

### Implementation Summary

This document describes the **Esmark Home Assistant integration** - a native Home Assistant integration for the Esmark vacation rental ejerportal. The integration enables users to automatically fetch and display rental reservations, owner blockings, and property status in Home Assistant.

## Phase 1: Core Integration Infrastructure ✓

The following has been implemented:

### 1. **Project Structure**
- Standard Home Assistant custom integration layout
- Proper manifest.json and hacs.json configurations
- Multi-language support (Danish/English)
- Development configuration (pyproject.toml, .gitignore)

### 2. **Authentication & Config Flow** ✓
- **File**: `config_flow.py`
- User-initiated setup flow
- Reauthentication support for expired sessions
- Credentials validation against Esmark API
- Config entry storage with secure credential handling

### 3. **API Client** ✓
- **File**: `api.py`
- Endpoints implemented:
  - `POST /login/owner/` - Authentication
  - `POST /whoami/` - Session verification
  - `GET /user/has-calendar/` - Available calendar years
  - `GET /lodging/creditor-ownership-start/` - Ownership dates
  - `GET /creditor/rental-summary/` - Primary data source
- Error handling for:
  - HTTP 401 (invalid credentials)
  - Network errors
  - Timeout handling
  - Invalid JSON responses
- Date parsing utility for ISO format dates
- Secure header management (Bearer token + X-AUTH-TOKEN)

### 4. **Data Models** ✓
- **File**: `models.py`
- `Property` - Vacation rental property representation
- `Reservation` - Rental booking with status tracking
- `Blocking` - Owner blockings with type identification
- `CalendarEvent` - Calendar event representation
- `RentalSummary` - Aggregated yearly data
- `Session` - Authentication session data

### 5. **Data Update Coordinator** ✓
- **File**: `coordinator.py`
- Centralized data management
- Automatic polling at 30-minute intervals (configurable)
- Multi-property support
- Data aggregation methods:
  - `get_current_reservations()` - Future-dated confirmed bookings
  - `get_current_blockings()` - Active owner blockings
  - `get_next_arrival()` - Next scheduled arrival
  - `get_next_departure()` - Next scheduled departure
  - `is_currently_rented()` - Current occupancy status
  - `is_currently_blocked()` - Current blocking status
- Session validation and auto-reauthentication
- Fallback data retention on API failures

### 6. **Calendar Platform** ✓
- **File**: `calendar.py`
- Entity per property (calendar.esmark_<lodging_id>)
- Event types:
  - Booking (from confirmed reservations)
  - Owner blocking (from blockings)
- CalendarEntity implementation with:
  - `async_get_events()` for date range queries
  - `event` property for next upcoming event
  - Date filtering across year boundaries

### 7. **Sensor Platform** ✓
- **File**: `sensor.py`
- Next Arrival Sensor (DATE device class)
- Next Departure Sensor (DATE device class)
- Proper state handling for null/no-data scenarios
- Device grouping per property

### 8. **Binary Sensor Platform** ✓
- **File**: `binary_sensor.py`
- Currently Rented (OCCUPANCY device class)
- Currently Blocked (LOCK device class)
- Real-time status updates
- Device grouping per property

### 9. **Core Integration File** ✓
- **File**: `__init__.py`
- Config entry setup
- Platform forwarding
- Coordinator initialization
- Reload listener setup

### 10. **Localization** ✓
- **Files**: `strings.json`, `translations/da.json`
- English translations
- Danish translations
- Config flow messages
- Error messages
- Status messages

### 11. **Documentation** ✓
- **Files**: `README.md`
- Installation instructions (HACS and manual)
- Configuration guide
- Entity reference
- Automation examples
- Troubleshooting guide
- Security & privacy notes
- Known limitations and unknowns
- Changelog

### 12. **Testing Infrastructure** ✓
- **File**: `tests/test_api.py`
- Login success/failure tests
- API response parsing tests
- Date parsing tests
- Error handling tests
- Reservation status filtering tests
- Mock fixtures for async testing

## Phase 2-6: Planned Implementation

### Phase 2 - Datahentning (Data Fetching) [Ready to Start]
- Enhance DataUpdateCoordinator with better error recovery
- Implement retry logic with exponential backoff
- Add connection state tracking
- Publish last update timestamp

**Status**: Core structure ready, can be implemented next.

### Phase 3 - Kalender (Calendar) [Ready to Start]
- Enhance calendar event details
- Add event type identification via CSS classes
- Support for multi-day events
- Handle edge cases around year boundaries

**Status**: Basic implementation done, enhancements needed.

### Phase 4 - Sensorer (Sensors) [Ready to Start]
- Add additional sensor types as needed
- Occupancy predictions
- Upcoming maintenance windows

**Status**: Core sensors implemented, can add extensions.

### Phase 5 - Stabilisering (Stabilization) [Ready to Start]
- Extensive error scenario testing
- Session recovery testing
- Multi-property stress testing
- Performance optimization

**Status**: Framework in place for testing.

### Phase 6 - HACS Publicering (HACS Publishing) [Ready to Start]
- Final documentation review
- Repository cleanup
- Release process setup
- HACS registry submission

**Status**: Ready for submission after phases 2-5.

## Uafklarede Forhold (Known Unknowns)

### A. X-AUTH-TOKEN Handling ✅ RESOLVED

**Status**: RESOLVED

**Issue**: The API requires an X-AUTH-TOKEN header, but its source and lifecycle were unclear.

**Solution**: 
- X-AUTH-TOKEN is a static application key embedded in the Esmark ejerlogin page
- Located in `window.__NUXT__.config.auth.key` in the page's HTML
- Same token is used by all API clients (not user-specific)
- Extracted dynamically at login time from `https://ejerlogin.esmark.dk/login/`

**Implementation**:
- `api.py` includes `_get_x_auth_token()` method (async)
- Fetches login page and extracts token using regex pattern matching
- Token is cached in `_x_auth_token` instance variable for performance
- Automatically updated if Esmark rotates the key
- No longer requires user input in config flow

**Benefits**:
- Login now works without manual X-AUTH-TOKEN extraction
- Automatic token updates if Esmark changes the key
- Simpler user experience (email + password only)
- More robust than user-provided tokens

### B. ReservationStatus Values 🔍

**Status**: Partially understood

**Observed Values**:
- Status 3: Associated with Quote type (not confirmed)
- Status 4: Associated with Invoice type (confirmed)
- Status 5(?): Unknown
- Other values: Unknown

**Current Implementation**:
```python
@property
def is_confirmed(self) -> bool:
    return self.status == 4
```

**Next Steps**:
- Collect more API responses with different status values
- Correlate status with HasLiveBookings, HasBookings flags
- Identify cancelled reservation indicators
- Test what happens after payment/cancellation

**Blocking**: Logic may exclude valid bookings; needs refinement with real-world data

### C. Date Boundaries 📅

**Status**: Assumed but not fully validated

**Assumption**:
- ArrivalDate and DepartureDate are ISO dates (YYYY-MM-DD)
- No timezone information
- Heldagsbegivenheder (all-day events)
- Departure date is exclusive (checkout on departure date)

**Current Implementation**:
```python
# Property is rented if: arrival <= today < departure
if reservation.arrival_date <= today < reservation.departure_date:
    return True
```

**Next Steps**:
- Test actual checkout/checkin times
- Verify if same-day turnovers are possible
- Confirm date boundaries for "currently occupied" logic
- Test year-spanning reservations

**Blocking**: Minor impact on occupancy sensor accuracy

### D. Available Calendar Years 🗓️

**Status**: Partially resolved

**Current Implementation**:
- Fetches available years from `has-calendar` endpoint
- Falls back to current and next year if endpoint fails
- Fetches data for all available years

**Considerations**:
- Performance impact of fetching many years
- Storage of historical data
- Accuracy of "has-calendar" endpoint

**Next Steps**:
- Implement configurable year range (e.g., -1 year, +2 years)
- Add caching to reduce API calls
- Monitor performance with large year ranges

**Blocking**: None; fallback strategy in place

### E. Token Renewal 🔄

**Status**: Partially handled

**Current Implementation**:
- Login creates new bearer token on each session init
- Whoami endpoint used to verify session validity
- Failed whoami triggers reauthentication

**Questions**:
- How long do bearer tokens last?
- Can tokens be refreshed without credentials?
- Does token expire even with periodic API calls?

**Next Steps**:
- Implement token expiry tracking
- Add automatic token refresh before expiry
- Monitor for 401 responses in production

**Blocking**: Will handle via auto-reauthentication

## Critical Features for MVP

✅ Authentication with Esmark
✅ Discovery of multiple properties
✅ Fetch rental summary data
✅ Calendar with reservations and blockings
✅ Sensors for arrival/departure dates
✅ Binary sensors for occupancy and blocking
✅ Error handling and logging
✅ Config entry management
✅ Documentation

## Testing Coverage

The integration includes tests for:

- ✅ Login success/failure
- ✅ Invalid credentials handling
- ✅ Network error handling
- ✅ API response parsing
- ✅ Reservation status filtering
- ✅ Date parsing
- ⚠️ Multi-year scenarios (needs manual test)
- ⚠️ Year-spanning reservations (needs manual test)
- ⚠️ Session expiry (needs manual test)
- ⚠️ Multiple properties (needs manual test)

**Test Command**:
```bash
cd custom_components/esmark
python -m pytest tests/ -v
```

## Security Checklist

✅ No hardcoded credentials
✅ No tokens in logs
✅ Secure config entry storage
✅ No personal guest information exposed
✅ X-AUTH-TOKEN not exposed in config
✅ Bearer token only in Authorization header
✅ HAR files not in repository (.gitignore)
✅ Error messages don't expose credentials

## Code Quality Standards

- Follows Home Assistant integration patterns
- Async/await throughout (no blocking I/O)
- Proper error handling and logging
- Type hints for public APIs
- Dataclass-based models
- Separation of concerns (API, coordinator, platforms)

## Next Steps for Integration

1. **Deploy to test Home Assistant instance**
   - Validate config flow UX
   - Test calendar rendering
   - Verify sensor states

2. **Real-world testing**
   - Test with actual Esmark account
   - Validate API response handling
   - Monitor for 401/429/5xx responses

3. **Gather feedback**
   - ReservationStatus values with real bookings
   - X-AUTH-TOKEN behavior
   - Date boundary accuracy
   - Multi-property performance

4. **Refinement**
   - Implement findings from testing
   - Add advanced features (sensors, automations)
   - Optimize polling intervals
   - Add diagnostics platform

5. **Publication**
   - Final documentation
   - GitHub release setup
   - HACS registry submission
   - Announce on Home Assistant forums

## File Reference

| File | Purpose | Lines | Status |
|------|---------|-------|--------|
| `__init__.py` | Main integration setup | 60 | ✅ Complete |
| `manifest.json` | Integration metadata | 10 | ✅ Complete |
| `hacs.json` | HACS configuration | 7 | ✅ Complete |
| `config_flow.py` | Configuration UI | 180 | ✅ Complete |
| `api.py` | Esmark API client | 320 | ✅ Complete |
| `coordinator.py` | Data update coordinator | 240 | ✅ Complete |
| `calendar.py` | Calendar platform | 130 | ✅ Complete |
| `sensor.py` | Sensor platform | 100 | ✅ Complete |
| `binary_sensor.py` | Binary sensor platform | 100 | ✅ Complete |
| `const.py` | Constants | 30 | ✅ Complete |
| `models.py` | Data models | 100 | ✅ Complete |
| `strings.json` | English translations | 40 | ✅ Complete |
| `translations/da.json` | Danish translations | 45 | ✅ Complete |
| `tests/test_api.py` | API tests | 180 | ✅ Complete |
| `README.md` | User documentation | 300 | ✅ Complete |
| `LICENSE` | MIT License | 20 | ✅ Complete |

**Total Lines of Code**: ~1,800 (integration) + ~180 (tests)

## Architecture Notes

### Request Flow

```
User Input (Config Flow)
    ↓
Config Entry Storage
    ↓
EsmarkAPI Client
    ↓
Esmark Servers
    ↓
JSON Response
    ↓
Data Models (Parsing)
    ↓
DataUpdateCoordinator (Aggregation)
    ↓
Platform Entities (Calendar, Sensor, Binary Sensor)
    ↓
Home Assistant State Machine
```

### Data Update Cycle

```
Coordinator Update (every 30 min)
    ↓
1. Verify Session (whoami)
    ↓
2. Fetch Available Years (has-calendar)
    ↓
3. Fetch Rental Summary (for each year)
    ↓
4. Parse & Aggregate Data
    ↓
5. Update All Entities
    ↓
Next Update (30 min later)
```

### Error Recovery

```
API Error Occurs
    ↓
  401 Unauthorized?
    ├─ Yes → Trigger Reauthentication
    │
  429 Too Many Requests?
    ├─ Yes → Exponential backoff
    │
  Other Error?
    └─ Yes → Log & Retry (preserve last known state)
```

## Contributing Guidelines

When extending this integration:

1. **Follow Home Assistant patterns** - Use established APIs and conventions
2. **Maintain async throughout** - No blocking I/O
3. **Handle errors gracefully** - Preserve data on failures
4. **Add tests** - Every API interaction should be tested
5. **Document unknowns** - Add to this file, don't guess
6. **Don't hardcode secrets** - Use config entry storage
7. **Privacy first** - Don't expose personal information
8. **Keep APIs decoupled** - api.py shouldn't know about platforms

---

**Last Updated**: 2024-12-13
**Version**: 0.1.0
**Status**: Phase 1 Complete, Phases 2-6 Ready for Implementation
