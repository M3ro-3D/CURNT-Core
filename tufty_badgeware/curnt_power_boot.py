"""Opt-in hook for the existing Badgeware main.py. Never overwrites the launcher."""
def resume():
    from badgeware import launch
    from builtins import badge
    import curnt_power
    value = curnt_power.read_resume(badge)
    if not value:
        curnt_power.clear_resume()
        return
    mode, app = value
    if mode == 'app': curnt_power.clear_resume()
    # Consume the wake button before opening the application.
    while badge.pressed() or badge.held() or badge.released(): badge.poll()
    launch('/system/apps/curnt_'+('hub' if mode=='hub' else app))
