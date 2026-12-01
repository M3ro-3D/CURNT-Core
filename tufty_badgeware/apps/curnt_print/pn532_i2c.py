"""PN532 I2C (0x24) reader with bounded single-shot scans and soft sleep.

Requires make_nfc_i2c() in curnt_shared_config.py (3.3 V I2C).
See NXP UM0701 RFConfiguration 0x32 and PowerDown 0x16.
"""
import time

ADDRESS = 0x24
ACK = b'\x00\x00\xff\x00\xff\x00'

# Read only the bounded response size needed by each CURNT command.  PN532
# status bytes and ACK frames are separate I2C reads; requesting an arbitrary
# 265-byte response can provoke EIO on RP2350 I2C or over-clock the PN532.
# Full frames include: preamble (3), length/LCS (2), D5+response ID (2),
# payload, checksum (1) and postamble (1).
RESPONSE_FRAME_SIZES = {
    0x02: 13,  # GetFirmwareVersion: 4 payload bytes
    0x14: 9,   # SAMConfiguration: no payload
    0x16: 10,  # PowerDown: 1 status byte
    0x32: 9,   # RFConfiguration: no payload
    0x4a: 73,  # InListPassiveTarget: up to 64 payload bytes (UID + ATS)
}



def _frame(command):
    payload = b'\xd4' + bytes(command)
    length = len(payload)
    if length > 254:
        raise ValueError('PN532 command too long')
    return b'\x00\x00\xff' + bytes((length, (-length) & 255)) + payload + bytes(((-sum(payload)) & 255, 0))


class PN532:
    def __init__(self, i2c, address=ADDRESS, timeout_ms=650):
        self.i2c = i2c
        self.address = address
        self.timeout_ms = timeout_ms
        self.sleeping = False

    def _ready(self):
        return self.i2c.readfrom(self.address, 1) == b'\x01'

    def _read(self, size):
        result = self.i2c.readfrom(self.address, size + 1)
        if len(result) != size + 1 or result[0] != 1:
            raise OSError('PN532 response not ready')
        return result[1:]

    def _wait(self):
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < self.timeout_ms:
            try:
                # PN532 may NACK the address while processing a command.  The
                # RP2350 reports this as EIO; it is a busy condition here,
                # not proof that the cable or the module is defective.
                if self._ready():
                    return
            except OSError:
                pass
            time.sleep_ms(10)
        raise OSError('PN532 timed out waiting for ready')

    def command(self, command):
        # An I2C start on a sleeping PN532 is a documented wake source.
        command_id = command[0]
        frame_size = RESPONSE_FRAME_SIZES.get(command_id)
        if frame_size is None:
            raise ValueError('Unsupported PN532 command')
        self.i2c.writeto(self.address, _frame(command))
        self._wait()
        if self._read(len(ACK)) != ACK:
            raise OSError('PN532 ACK invalid')
        self._wait()
        response = self._read(frame_size)
        if len(response) < 9 or response[:3] != b'\x00\x00\xff':
            raise OSError('PN532 response header invalid')
        length, checksum = response[3], response[4]
        if (length + checksum) & 255 or length < 2 or length + 7 > frame_size:
            raise OSError('PN532 response length invalid')
        body = response[5:5 + length + 2]
        if body[0] != 0xd5 or body[1] != ((command[0] + 1) & 255):
            raise OSError('PN532 response command mismatch')
        if (sum(body[:length + 1]) & 255) or body[length + 1] != 0:
            raise OSError('PN532 response checksum invalid')
        return body[2:length]

    def initialize(self):
        self.command((0x14, 0x01, 0x14, 0x01))
        # MxRtyPassiveActivation=0: one activation attempt, never retry forever.
        self.command((0x32, 0x05, 0xff, 0x01, 0x00))
        self.sleeping = False

    def wake(self):
        if self.sleeping:
            # An I2C start wakes the controller, then SAM restores reader mode.
            self.initialize()

    def power_down(self):
        if not self.sleeping:
            response = self.command((0x16, 0xb0, 0x00))  # I2C/SPI/HSU wake enabled
            if response and response[0] != 0:
                raise OSError('PN532 PowerDown rejected')
            self.sleeping = True
            time.sleep_ms(5)

    def read_uid(self):
        result = self.command((0x4a, 0x01, 0x00))
        if not result or result[0] == 0:
            return None
        if len(result) < 7:
            raise OSError('PN532 short target response')
        uid_length = result[5]
        if uid_length not in (4, 7, 10) or len(result) < 6 + uid_length:
            raise OSError('PN532 invalid UID length')
        return ''.join('%02X' % value for value in result[6:6 + uid_length])


_reader = None


def sleep():
    """Leave a previously accessed reader in soft PowerDown, if possible."""
    global _reader
    if _reader is not None:
        try:
            _reader.power_down()
        except (OSError, RuntimeError):
            # Recreate after a bus failure; never block the display or buttons.
            _reader = None


def read_uid():
    """Read once, then power down even if no passive target is found."""
    global _reader
    if _reader is None:
        from curnt_shared_config import make_nfc_i2c
        # Do not keep a half-initialized reader after an I2C failure.
        candidate = PN532(make_nfc_i2c())
        candidate.initialize()
        _reader = candidate
    try:
        _reader.wake()
        return _reader.read_uid()
    finally:
        sleep()
