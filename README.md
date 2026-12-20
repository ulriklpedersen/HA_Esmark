# Esmark integration for Home Assistant

A native Home Assistant integration for Esmark (ejerportal) that enables automatic retrieval of rental information, reservations, and owner blockings from Esmark's API, presenting this data as calendar events and sensors in Home Assistant.

## Features

### Calendar
- **Reservations**: View confirmed rental bookings on the calendar
- **Owner Blockings**: See when the property is blocked by the owner
- **Date Filtering**: Events are filtered by date range for efficient data retrieval
- **Multiple Properties**: Support for multiple vacation rental properties on the same Esmark account

### Sensors
- **Next Arrival**: Displays the date of the next confirmed arrival
- **Next Departure**: Shows the date of the next departure
- **Currently Rented**: Binary sensor indicating if the property is occupied
- **Currently Blocked**: Binary sensor indicating if the property is owner-blocked

## Requirements

- Home Assistant 2024.1.0 or newer
- Esmark ejerportal account with at least one vacation rental property

## Installation

### Via HACS (Recommended)

1. Open Home Assistant and go to **Settings** → **Devices & Services** → **Custom Repositories**
2. Add this repository URL: `https://github.com/ulriklpedersen/HA_Esmark`
3. Select **Integration** as the category
4. Click **Create Repository**
5. Find "Esmark" in HACS and click **Install**
6. Restart Home Assistant

### Manual Installation

1. Download this repository
2. Copy `custom_components/esmark` to `<config>/custom_components/`
3. Restart Home Assistant
4. Go to **Settings** → **Devices & Services** → **+ Create Automation**
5. Search for "Esmark" and add the integration

## Configuration

After installation:

1. Go to **Settings** → **Devices & Services**
2. Click **+ Create Automation** and search for "Esmark"
3. Enter your Esmark ejerportal credentials:
   - **Email**: Your Esmark email/username
   - **Password**: Your Esmark password

The integration will automatically:
- Discover all properties on your account
- Create calendar and sensor entities for each property
- Begin fetching data at 30-minute intervals (configurable)

## Entities

For each vacation rental property, the integration creates:

### Calendar
- `calendar.esmark_<lodging_id>`

### Sensors
- `sensor.esmark_<lodging_id>_next_arrival` (DATE device class)
- `sensor.esmark_<lodging_id>_next_departure` (DATE device class)

### Binary Sensors
- `binary_sensor.esmark_<lodging_id>_rented` (OCCUPANCY device class)
- `binary_sensor.esmark_<lodging_id>_blocked` (LOCK device class)

## Automation Examples

### Notify when property is booked
```yaml
automation:
  - alias: "Esmark - New Booking"
    trigger:
      entity_id: binary_sensor.esmark_7421_rented
      to: "on"
    action:
      service: notify.notify
      data:
        message: "Your property is now occupied"
```

### Send alert for upcoming arrivals
```yaml
automation:
  - alias: "Esmark - Arrival Soon"
    trigger:
      platform: template
      value_template: >
        {% set next_arrival = as_timestamp(state_attr('sensor.esmark_7421_next_arrival', 'native_value')) %}
        {% if next_arrival %}
          {{ (next_arrival - now().timestamp()) / 86400 | round(0) == 1 }}
        {% else %}
          false
        {% endif %}
    action:
      service: notify.notify
      data:
        message: "Guest arrives tomorrow!"
```

## Known Limitations

- The integration updates data every 30 minutes (configurable via developer settings)
- Reservation status filtering is based on observed API patterns; some edge cases may require refinement
- Personal guest information is not exposed for privacy reasons
- Reauthentication requires the same Esmark account and property IDs as the last successful update. If credentials and the property portfolio change at the same time, reauthentication cannot verify the original portfolio. The integration must be removed and added again; this may affect existing entities, automations, and historical data. Back up your Home Assistant configuration first.
- For an older installation without saved property IDs, reauthentication uses existing Esmark devices to verify the portfolio. If those devices are missing or no longer reflect the original portfolio, the integration must be removed and added again.

## Troubleshooting

### Integration won't connect
- Verify your email and password are correct
- Check that your Esmark account has at least one vacation rental property

### No calendar events appear
- Check that your property has available calendar years (via Esmark ejerportal)
- Verify that your property has reservations or blockings scheduled
- Wait for the next data refresh (up to 30 minutes)

### Outdated data
- Refresh the data coordinator from Developer Tools → States
- The integration automatically updates every 30 minutes

### Session expires
- The integration will automatically reauthenticate when the session expires
- If the saved credentials are rejected, Home Assistant prompts you to enter updated credentials under Settings → Devices & Services. The account and property IDs must match the existing integration.
- A changed password may not be detected until the current Esmark session expires.

## Development

### Project Structure
```
custom_components/esmark/
├── __init__.py           # Main integration setup
├── manifest.json         # Integration metadata
├── hacs.json            # HACS configuration
├── config_flow.py       # Configuration flow
├── api.py               # Esmark API client
├── coordinator.py       # Data update coordinator
├── calendar.py          # Calendar platform
├── sensor.py            # Sensor platform
├── binary_sensor.py     # Binary sensor platform
├── const.py             # Constants and configuration
├── models.py            # Data models
├── strings.json         # English strings
└── translations/
    └── da.json          # Danish translation
```

### Running Tests
Install the `pytest-homeassistant-custom-component` package in a compatible Python environment, then run from the project root:
```bash
python -m pytest tests/
```

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Test your changes thoroughly
4. Submit a pull request

## Known Unknowns

The following aspects require further investigation:

1. **Reservation Status**: Exact meaning of all reservation status codes
2. **Date Boundaries**: Precise handling of arrival/departure dates on transition days
3. **Token Renewal**: Whether login tokens can be refreshed without user credentials

These will be refined as more data is collected and tested.

## Security & Privacy

- **No credentials are stored in Home Assistant logs**
- **No personal guest information is exposed**
- **API tokens are stored securely in Home Assistant's config entry storage**
- **HAR files and test data never contain real credentials or sensitive information**

## License

[License to be determined]

## Support

For issues, questions, or feature requests, please open an issue on GitHub:
https://github.com/ulriklpedersen/HA_Esmark/issues

## Changelog

### Version 0.1.0 (Initial Release)
- Core integration structure
- Config flow with Esmark authentication
- Calendar entity with reservations and owner blockings
- Sensors for next arrival/departure dates
- Binary sensors for occupancy and blocking status
- Multi-property support
- Automatic data refresh via DataUpdateCoordinator
- Danish and English translations