#!/usr/bin/env python3
from curnt.battery_history import transition_activity

def row(t,p,w,r,a):
    return {"timestamp":t,"estimated_battery_percent":p,"wake_count":w,"refresh_count":r,"awake_seconds":a}

# Exact production-shaped failure: one low estimate returns immediately to 92.
rows=[
 row(0,93,0,0,0),
 row(100,92,2,1,20),
 row(200,92,3,1,30),
 row(300,87,4,2,40),
 row(400,92,5,3,50),
 row(500,92,6,3,60),
 row(600,91,8,4,80),
]
a=transition_activity(rows)
assert a[1] is not None and a[1]["wake_count"] == 2
assert a[3] is None, a[3]
assert a[4] is None, a[4]
assert a[6] is not None, a[6]
assert a[6]["wake_count"] == 6, a[6]       # baseline stayed at first 92 row
assert a[6]["refresh_count"] == 3, a[6]
assert a[6]["awake_seconds"] == 60, a[6]
assert a[6]["elapsed_seconds"] == 500, a[6]

# A real transition persists and must still start at the first B sample.
rows2=[row(0,93,0,0,0),row(100,92,2,1,20),row(200,92,3,1,30),row(300,91,4,2,40),row(400,91,5,2,50)]
a2=transition_activity(rows2)
assert a2[1] is not None
assert a2[3] is not None and a2[3]["wake_count"] == 2, a2[3]

# A -> B -> C is progression, not a one-sample return spike.
rows3=[row(0,93,0,0,0),row(100,92,2,1,20),row(200,91,4,2,40)]
a3=transition_activity(rows3)
assert a3[1] is not None and a3[2] is not None
print('0.6.15rc2 battery outlier contract: OK')
