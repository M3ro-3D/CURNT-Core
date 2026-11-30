from curnt.battery_history import transition_activity

# Legacy 93/92 transition has no counters and must remain unknown.  A later
# trustworthy 92% sample must become the baseline so 91% is not blank forever.
rows = [
    {"timestamp": 0, "estimated_battery_percent": 93},
    {"timestamp": 100, "estimated_battery_percent": 92},
    {"timestamp": 200, "estimated_battery_percent": 92, "wake_count": 58, "refresh_count": 30, "awake_seconds": 2469},
    {"timestamp": 500, "estimated_battery_percent": 91, "wake_count": 61, "refresh_count": 32, "awake_seconds": 2529},
    {"timestamp": 700, "estimated_battery_percent": 90, "wake_count": 63, "refresh_count": 33, "awake_seconds": 2569},
]
a = transition_activity(rows)
assert a[1] is None
assert a[2] is None
assert a[3]["wake_count"] == 3
assert a[3]["refresh_count"] == 2
assert a[3]["awake_seconds"] == 60
assert a[3]["elapsed_seconds"] == 300
assert a[3]["partial_interval"] is True
# Once the transition row itself has counters, following levels are complete.
assert a[4]["wake_count"] == 2
assert a[4]["refresh_count"] == 1
assert a[4]["awake_seconds"] == 40
assert "partial_interval" not in a[4]
print("rc49 battery transition baseline contract: OK")
