"""CURNT Update — standalone, explicit launch from the Badgeware menu."""
from badgeware import *
import sys,time
if '/system' not in sys.path:sys.path.append('/system')
import curnt_tufty_ota as ota
import wifi
import machine
badge.mode(HIRES | VSYNC)
badge.default_clear=None
screen.antialias=X2
try:
    FONT=font.load('/system/assets/fonts/CURNT-Sora-Medium.af')
    VECTOR=True
except (OSError, ValueError, RuntimeError):
    try:
        FONT=font.load('/system/assets/fonts/MonaSans-Medium.af')
        VECTOR=True
    except (OSError, ValueError, RuntimeError):
        FONT=font.smart
        VECTOR=False
screen.font=FONT
try:import curnt_tufty_ui as ui
except Exception:ui=None
try:
    with open('/curnt_language.dat') as f:de=f.read().strip()=='de'
except OSError:de=False

def tr(d,e):return d if de else e

def line(text,y,h=30,size=16,muted=False,max_lines=3):
    screen.font=FONT
    screen.pen=color.rgb(174,174,174) if muted else color.rgb(255,255,255)
    text=str(text)
    # Wrap based on real text measurements, not fixed character count.
    lines=[]
    while text and len(lines)<max_lines:
        n=len(text)
        while n>1 and screen.measure_text(text[:n],size if VECTOR else 1)[0]>288:n-=1
        if n<len(text) and ' ' in text[:n]:n=text[:n].rfind(' ')
        if n<1:n=1
        lines.append(text[:n]);text=text[n:].lstrip()
    for i,t in enumerate(lines):
        screen.text(t,rect(16,y+i*h,288,h),size if VECTOR else 1,align=(image.CENTER,image.MIDDLE))

def show(first,second='',pct=None):
    screen.antialias=X2
    screen.pen=color.rgb(18,18,18);screen.clear()
    if ui is not None:
        ui.header(screen,image,rect,shape,color,badge,FONT,VECTOR,'UPDATE',wifi.is_connected())
    else:line('CURNT UPDATE',0,30,18)
    line(first,44,28,17,max_lines=2)
    if second:line(second,105,24,13,True)
    if pct is not None:
        screen.pen=color.rgb(38,38,38);screen.shape(shape.rectangle(16,183,288,10))
        screen.pen=color.rgb(30,215,96)
        if pct>0:screen.shape(shape.rectangle(16,183,int(288*pct/100),10))
    line(tr('HOME: Zurück','HOME: Back'),208,25,12,True)
    display.update()


def power():
    return ota.power_allowed(badge)

def progress(n,total):show(tr('Software wird geladen','Downloading software'),str(n)+' / '+str(total)+' B',100 if not total else n*100//total)

def run_update():
    if not callable(getattr(ota,'power_allowed',None)):
        show(tr('Bootstrap zu alt','Bootstrap too old'),tr('USB-Update erforderlich','USB update required'));return
    if not ota.BOOT_HOOK_RAN:show(tr('Boot-Hook fehlt','Boot hook missing'),tr('USB-Anleitung beachten','See USB instructions'));return
    if not power():show(tr('Akku zu niedrig oder unbekannt','Battery low or unknown'),tr('USB oder Akku über 50 %','USB or battery above 50%'));return
    show(tr('WLAN wird verbunden','Connecting Wi-Fi'))
    start=time.ticks_ms()
    while not wifi.is_connected():
        if time.ticks_diff(time.ticks_ms(),start)>20000:raise OSError('Wi-Fi timeout')
        wifi.connect();time.sleep_ms(250)
    show(tr('Update wird geprüft','Checking update'))
    r=ota.check()
    if not r.get('available'):show(tr('Kein freigegebenes Update','No approved update'),tr('Master / Timer prüfen','Check master / timer'));return
    ota.install(r,progress,power)
    show(tr('Update installiert','Update installed'),tr('Neustart','Restarting'),100)
    time.sleep_ms(800);machine.reset()

show(tr('B: Update prüfen','B: Check update'),tr('USB oder Akku über 50 %','USB or battery above 50%'))
while True:
    badge.poll()
    if badge.pressed(BUTTON_B):
        try:run_update()
        except Exception as e:
            print('CURNT Tufty OTA:',type(e).__name__,str(e))
            detail=tr('Dateisystem schreibgeschützt (30)','Read-only filesystem (30)') if isinstance(e,OSError) and e.args and e.args[0]==30 else str(e) or type(e).__name__
            if detail=='USB power or battery above 50% required':detail=tr('USB oder Akku über 50 %','USB or battery above 50%')
            show(tr('Update fehlgeschlagen','Update failed'),detail)
    time.sleep_ms(30)
