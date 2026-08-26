"""Constants for the Lease Mileage Tracker integration."""

DOMAIN = "lease_mileage"

CONF_ODOMETER_ENTITY = "odometer_entity"
CONF_START_DATE = "start_date"
CONF_END_DATE = "end_date"
CONF_START_ODOMETER_KM = "start_odometer_km"
CONF_TOTAL_ALLOWED_KM = "total_allowed_km"
CONF_COST_PER_KM_OVER = "cost_per_km_over"

DEFAULT_START_ODOMETER_KM = 0.0
DEFAULT_TOTAL_ALLOWED_KM = 75000.0
DEFAULT_COST_PER_KM_OVER = 0.0

UPDATE_INTERVAL_MINUTES = 30

RECENT_PACE_WINDOW_DAYS = 30
HISTORY_STORAGE_VERSION = 1
