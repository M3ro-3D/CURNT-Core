"""Shared Presto graphics; native arc convention verified on firmware 3.4.0."""
import math
from picovector import Polygon

CX=240
CY=240
R=126
STROKE=10

def point(value, full=False, radius=R, cy=CY):
    a=math.radians((-90 if full else 135)+(360 if full else 270)*value/100)
    return round(CX+(radius-STROKE/2)*math.cos(a)),round(cy+(radius-STROKE/2)*math.sin(a))

def disc(display, vector, x, y, radius, pen):
    display.set_pen(pen)
    q=Polygon(); q.circle(x,y,radius); vector.draw(q)

def arc(display, vector, value, pen, full=False, radius=R, cy=CY):
    value=max(0,min(100,int(value)))
    if not value: return
    display.set_pen(pen)
    q=Polygon()
    if full and value==100:
        q.circle(CX,cy,radius,STROKE)
    else:
        end=180 if full else 315
        q.arc(CX,cy,radius,end-(360 if full else 270)*value/100,end,STROKE)
    vector.draw(q)
    if not (full and value==100):
        for n in (0,value):
            x,y=point(n,full,radius,cy)
            disc(display,vector,x,y,STROKE//2,pen)

def text_origin(metrics, x, y, align='left'):
    dx,dy,w,h=metrics
    offset=0 if align=='left' else w/2 if align=='center' else w
    return round(x-dx-offset),round(y-dy-h/2)

def value_size(value):
    # Reduced from the 58 px rc20 value; long units and times remain legible.
    return 44 if len(value)<=5 else 36 if len(value)<=8 else 28

def apply_brightness(presto,value):
    if isinstance(value,(int,float)) and not isinstance(value,bool) and 0<=value<=1:
        presto.set_backlight(value)
        return True
    return False


# CURNT frame: TL/BR rounded, TR/BL square. Neutral upper-left segment,
# app-coloured remainder, with two real breaks at the colour junctions.
def frame_geometry(w,h):
    rad=min(12,h//4,w//4); stroke=2; gap=4
    def quarter(cx,cy,r,start):
        return [(round(cx+r*math.cos(math.radians(start+i*7.5))),
                 round(cy+r*math.sin(math.radians(start+i*7.5)))) for i in range(13)]
    def paths(inset):
        l=t=inset; rr=w-1-inset; b=h-1-inset
        tl=quarter(rad,rad,rad-inset,180)
        br=quarter(w-1-rad,h-1-rad,rad-inset,0)
        neutral=[(w//2-gap//2,t)]+tl[::-1]+[(l,h//2-gap//2)]
        accent=[(w//2+gap//2,t),(rr,t)]+br+[(l,b),(l,h//2+gap//2)]
        return neutral,accent,tl+[(rr,t)]+br+[(l,b)]
    a,b,fill=paths(0); aa,bb,_=paths(stroke)
    return fill,a+aa[::-1],b+bb[::-1]


def contains(rect,x,y):
    l,t,w,h=rect
    return l<=x<l+w and t<=y<t+h


def control_text_y(y,size):
    # rc24 photo: rendered labels were still ~8 logical pixels too high at
    # 24px. Use one shared optical correction; verify on physical firmware.
    return y+round(size*.55)


def rounded_outline(w,h,r=4):
    # Symmetrical small-radius corners, with only integer coordinates and no gaps.
    r=max(1,min(r,w//4,h//4));a=max(1,r//4);b=max(a,r//2);x=w-1;y=h-1
    return ((r,0),(x-r,0),(x-b,a),(x-a,b),(x,r),(x,y-r),(x-a,y-b),(x-b,y-a),(x-r,y),(r,y),(b,y-a),(a,y-b),(0,y-r),(0,r),(a,b),(b,a))
