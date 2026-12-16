"""The watched regions. Kept apart from fetch.py so the map can use them without any network code."""

# (name, lat, lon, why). Each is a circle of the API's largest radius.
REGIONS = [
    ("Baltic", 55.5, 19.5, "interference hotspot"),
    ("Black Sea", 44.0, 34.0, "interference hotspot"),
    ("Eastern Mediterranean", 34.0, 34.5, "interference hotspot"),
    ("Iceland / N. Atlantic", 64.0, -20.0, "aurora zone"),
    ("Alaska", 64.8, -147.7, "aurora zone"),
    ("Northern Scandinavia", 68.0, 20.0, "aurora zone"),
    ("Central Europe", 50.0, 8.6, "quiet control"),
    ("Central Florida", 28.5, -81.4, "quiet control"),
]
RADIUS_NM = 250  # same as fetch.MAX_RADIUS_NM (a test keeps them equal)
