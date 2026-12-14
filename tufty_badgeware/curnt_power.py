"""Optional device-local deep sleep. Only a fresh all-idle Master response permits sleep."""
import time
import os

RESUME = '/curnt_sleep_resume.dat'
APPS = ('music','room','print','timer')
CHECK_MS = 15000
CONNECT_MS = 12000
MAX_SAMPLE_GAP_MS = 45000

class Power:
    def __init__(self, clock=None):
        self.clock = clock or time
        self.minutes = 0
        self.idle_since = None
        self.last_sample = None
        self.next_check = None
        self.connect_since = None
        self.own_wifi = False
        self.uid = None
        self.misses = 0
        self.timer_marker = None
        self.app = None

    def activity(self):
        self.idle_since = self.last_sample = None

    def configure(self, data):
        if not isinstance(data, dict) or 'deep_sleep_minutes' not in data:
            return
        value = data['deep_sleep_minutes']
        value = value if type(value) is int and 0 <= value <= 1440 else 0
        if value != self.minutes:
            self.minutes = value
            self.activity()
            self.next_check = None

    def nfc(self, uid):
        if uid:
            self.misses = 0
            if uid != self.uid:
                self.uid = uid
                self.activity()
        else:
            self.misses += 1
            if self.misses >= 2:
                self.uid = None

    def sample(self, data, now):
        self.configure(data)
        if isinstance(data,dict) and 'timer_activity' in data:
            marker = data['timer_activity']
            if marker != self.timer_marker:
                self.activity()
                self.timer_marker = marker
        if not self.minutes or not isinstance(data, dict) or data.get('idle') is not True:
            self.activity()
            return False
        if self.last_sample is None or self.clock.ticks_diff(now,self.last_sample) > MAX_SAMPLE_GAP_MS:
            self.idle_since = now
        self.last_sample = now
        return self.clock.ticks_diff(now,self.idle_since) >= self.minutes*60000

    def usb_free(self, badge):
        try:
            return badge.usb_connected() is False
        except Exception:
            return False

    def stop_probe(self, wifi, blank):
        if self.own_wifi and blank:
            try: wifi.disconnect()
            except Exception: pass
        self.own_wifi = False
        self.connect_since = None

    def tick(self, badge, wifi, buttons, blank, fetch, cleanup, app, hub, restore=None):
        if self.app != app:
            self.app = app
            self.activity()
            self.next_check = None
        if not self.minutes:
            if self.own_wifi: self.stop_probe(wifi,blank)
            return
        now = self.clock.ticks_ms()
        if any(badge.pressed(k) or badge.held(k) for k in buttons) or not self.usb_free(badge):
            self.activity()
            self.next_check = self.clock.ticks_add(now, CHECK_MS)
            self.stop_probe(wifi,blank)
            return
        if self.next_check is not None and self.clock.ticks_diff(now,self.next_check)<0:
            return
        try:
            ready = wifi.is_connected()
            if not ready and blank:
                if self.connect_since is None:
                    self.connect_since = now
                    self.own_wifi = True
                if self.clock.ticks_diff(now,self.connect_since) >= CONNECT_MS:
                    raise OSError('wifi timeout')
                wifi.connect()
                return
            if not ready:
                raise OSError('wifi unavailable')
            data = fetch()
            now = self.clock.ticks_ms()
            allowed = self.sample(data,now)
        except Exception:
            self.activity()
            allowed = False
        self.stop_probe(wifi,blank)
        self.next_check = self.clock.ticks_add(self.clock.ticks_ms(), CHECK_MS)
        # Recheck USB and physical buttons immediately before committing sleep.
        if not allowed: return
        badge.poll()
        if not self.usb_free(badge) or any(badge.pressed(k) or badge.held(k) for k in buttons):
            self.activity()
            return
        try:
            with open(RESUME,'w') as f:
                f.write(('hub:' if hub else 'app:')+app)
            cleanup()
            wifi.disconnect()
            badge.poll()
            if self.usb_free(badge) and not any(badge.pressed(k) or badge.held(k) for k in buttons):
                badge.sleep()
        except Exception as exc:
            print('CURNT deep sleep:', type(exc).__name__)
        # A true power-down should not return. Fail safely on unsupported hardware.
        clear_resume()
        self.activity()
        if not blank and restore is not None:
            try: restore()
            except Exception: pass


def clear_resume():
    try: os.remove(RESUME)
    except OSError: pass


def read_resume(badge):
    try:
        with open(RESUME,'r') as f: value = f.read().strip()
        if not badge.woken_by_button(): return None
        mode, app = value.split(':')
        if mode in ('hub','app') and app in APPS: return mode,app
    except Exception: pass
    return None


def resume_hub(badge):
    value = read_resume(badge)
    clear_resume()
    if value and value[0]=='hub':
        while badge.pressed() or badge.held() or badge.released(): badge.poll()
        return APPS.index(value[1])
    return 0


def fetch_state(net_send,wifi,cache_path,app):
    from curnt_shared_config import SERVER_URL, API_TOKEN
    response = None
    try:
        headers={'Authorization':'Bearer '+API_TOKEN,'X-CURNT-App':app}
        try:
            with open('/system/curnt_tufty_release.txt') as f:headers['X-CURNT-Version']=f.read().strip()
        except OSError:pass
        response = net_send(SERVER_URL,'/api/tufty/power/state',None,headers,wifi,cache_path)
        return response.json() if response.status_code == 200 else None
    finally:
        if response is not None: response.close()

power = Power()
