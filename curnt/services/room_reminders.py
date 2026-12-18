"""Private room reminders on the Master, delivered on an explicit NFC scan."""
import json,secrets,time
from curnt.services import badgeware,nfc_tags,room_control
from curnt.atomic_io import atomic_write_json

def rows(doc,key,rid):
    return doc.get('room_reminders',{}).get(key,{}).get(rid,[])

def authorized(doc,auth,rid):
    key=nfc_tags.key_from_auth(doc,auth);item=badgeware.entries(doc).get(key,{})
    if badgeware.hardware_type(item)!='android' or item.get('room_enabled') is not True or rid not in badgeware.presto_room_choices(doc,key):raise PermissionError('Room not available')
    return key

def handle(h,path,method):
    try:
        if h.headers.get('X-CURNT-Android')!='1':raise PermissionError('Android required')
        rid=h.headers.get('X-CURNT-Room','');auth=h.headers.get('Authorization')
        if method=='GET':
            doc=badgeware.load(path);key=authorized(doc,auth,rid)
            return h.send_json({'reminders':rows(doc,key,rid)})
        size=int(h.headers.get('Content-Length','0'))
        if not 0<size<=1024:raise ValueError('Invalid body')
        p=json.loads(h.rfile.read(size))
        if not isinstance(p,dict):raise ValueError('Invalid body')
        with badgeware.locked(path) as doc:
            key=authorized(doc,auth,rid);group=doc.setdefault('room_reminders',{}).setdefault(key,{})
            items=group.setdefault(rid,[])
            if p.get('action')=='add':
                txt=p.get('text')
                if not isinstance(txt,str) or not 1<=len(txt.strip())<=180 or len(items)>=20:raise ValueError('Invalid reminder or maximum reached')
                items.append({'id':secrets.token_urlsafe(12),'text':txt.strip(),'created':int(time.time())})
            elif p.get('action')=='done':group[rid]=[x for x in items if x['id']!=p.get('id')]
            else:raise ValueError('Invalid action')
            atomic_write_json(path,doc,mode=0o600)
        return h.send_json({'ok':True,'reminders':group[rid]})
    except PermissionError:return h.send_json({'error':'unauthorized'},403)
    except (ValueError,TypeError,KeyError):return h.send_json({'error':'invalid_reminder'},400)
