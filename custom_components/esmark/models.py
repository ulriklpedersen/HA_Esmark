"""Data models for the Esmark integration."""

from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Any


@dataclass
class Property:
    """Represents a vacation rental property (feriebolig)."""

    lodging_id: int
    name: str = field(default_factory=lambda: "")

    def __post_init__(self):
        """Set default name if not provided."""
        if not self.name:
            self.name = f"Esmark {self.lodging_id}"


@dataclass
class Reservation:
    """Represents a rental reservation."""

    id: str
    property_id: int
    arrival_date: Optional[date]
    departure_date: Optional[date]
    status: int
    reservation_type: Optional[str] = None
    has_live_bookings: bool = False
    has_bookings: bool = False

    @property
    def is_confirmed(self) -> bool:
        """Check if reservation is confirmed.
        
        Status codes:
        - 4: Confirmed rental (Invoice)
        - 2: Option (not confirmed)
        - Others: Unknown status
        """
        return self.status == 4


@dataclass
class Blocking:
    """Represents a property blocking (owner or private)."""

    id: str
    property_id: int
    start_date: Optional[date]
    end_date: Optional[date]
    group_name: Optional[str] = None
    note: Optional[str] = None

    @property
    def is_owner_blocking(self) -> bool:
        """Check if this is an owner blocking.
        
        BlockingGroup values:
        - "Ejerspærring": Owner blocking
        - Others: Private or other blocking types
        """
        return self.group_name == "Ejerspærring"


@dataclass
class CalendarEvent:
    """Represents a calendar event."""

    id: str
    summary: str
    start: date
    end: date
    event_type: str
    description: Optional[str] = None


@dataclass
class RentalSummary:
    """Represents the rental summary for a property in a year."""

    year: int
    creditor_id: int
    property_id: int
    reservations: list = field(default_factory=list)
    blockings: list = field(default_factory=list)
    allotments: list = field(default_factory=list)


@dataclass
class Session:
    """Represents an authenticated session."""

    user_id: int
    email: str
    token: str
    creditor_id: int
    lodging_ids: list = field(default_factory=list)
    permissions: list = field(default_factory=list)
