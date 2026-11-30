from __future__ import annotations
_LANGUAGE = 'de'

def set_language(language: str) -> None:
    global _LANGUAGE
    _LANGUAGE = 'en' if str(language).lower() == 'en' else 'de'

def language() -> str:
    return _LANGUAGE

TEXT = {
 'en': {
  'DRUCKT.':'PRINTING.', 'VORBEREITUNG.':'PREPARING.', 'Druck fertig.':'Print finished.',
  'JETZT LÄUFT':'NOW PLAYING', 'MODULE KONFIGURIEREN':'CONFIGURE MODULES',
  'Lüften.':'Ventilate.', 'trocken.':'dry.', 'RESTZEIT':'TIME LEFT', 'PAUSIERT.':'PAUSED.', 'Abfahrten':'Departures', 'Musik':'Music', 'Wetter':'Weather', 'Drucker':'Printer', 'Fußball':'Football', 'Zurück':'Back', 'Automatische Rückkehr':'Returns automatically', 'Gegner':'Opponent', 'Innen':'Inside', 'Wind':'Wind',
 }
}
def t(text: str) -> str:
    return TEXT.get(_LANGUAGE, {}).get(text, text)
