from pathlib import Path
root=Path(__file__).resolve().parents[1]
manager=(root/'curnt/integrations/bluetooth/companions.py').read_text()
installer=(root/'scripts/install.sh').read_text()
unit=(root/'systemd/curnt-bluetooth-prepare.service').read_text()
assert 'sudo", "-n' not in manager
assert 'curnt-bluetooth-unblock' not in manager
assert 'softwareseitig blockiert' in manager
assert 'rm -f /usr/local/libexec/curnt-bluetooth-unblock /etc/sudoers.d/curnt-bluetooth' in installer
assert 'NOPASSWD: /usr/local/libexec/curnt-bluetooth-unblock' not in installer
assert 'bluez rfkill sudo python3-dbus' not in installer
assert 'curnt-bluetooth-prepare.service' in installer
assert 'ExecStart=/usr/sbin/rfkill unblock bluetooth' in unit
assert 'Before=curnt-config.service curnt.service' in unit
assert 'NoNewPrivileges=true' in (root/'systemd/curnt-config.service').read_text()
assert not (root/'scripts/curnt-bluetooth-unblock').exists()
print('0.6.15rc15 Bluetooth boot privilege contract: OK')
