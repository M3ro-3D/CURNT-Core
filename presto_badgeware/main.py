# Stable OTA boot entry point. Keep this file and curnt_ota.py installed via USB.
import curnt_ota
try:
    curnt_ota.boot()
    import curnt_presto_app
except Exception as exc:
    print('CURNT boot:',type(exc).__name__,str(exc))
    if curnt_ota.exists(curnt_ota.JOURNAL):
        curnt_ota.failed()
        import machine
        machine.reset()
    raise
