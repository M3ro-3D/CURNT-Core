"""Presto: seven simultaneously lit zones, cover-driven soft spatial drift."""
LED_COUNT=7
STEP_MS=10000  # duration of a smooth transition to the next cover colour
DRIFT_MS=STEP_MS  # backwards-compatible name for one transition
FADE_MS=5000


def mix(a,b,t):
    return tuple(round(x+(y-x)*t) for x,y in zip(a,b))


def palette_colors(raw):
    colors=[]
    for c in raw or ():
        if isinstance(c,(tuple,list)) and len(c)>=3:
            rgb=tuple(max(0,min(255,int(v))) for v in c[:3])
            if rgb not in colors:colors.append(rgb)
    if not colors:return []
    peak=max(max(c) for c in colors)
    if not peak:return []
    # Black is not a light colour. Preserve dark chromatic anchors, but avoid
    # isolated nearly extinguished zones. Never boost above the palette peak.
    floor=peak*.30
    out=[]
    for rgb in colors:
        high=max(rgb)
        if not high:continue
        if high<floor:rgb=tuple(round(v*floor/high) for v in rgb)
        if rgb not in out:out.append(rgb)
    return out


def field(colors,elapsed):
    if not colors:return [(0,0,0)]*LED_COUNT
    if len(colors)==1:return [colors[0]]*LED_COUNT
    # Like a dynamic Hue scene: all zones crossfade continuously, with
    # overlapping phases. The colour field drifts across the entire device,
    # including the ends, rather than moving an isolated lit pixel.
    n=len(colors)
    phase=(max(0,elapsed)%(STEP_MS*n))/STEP_MS
    result=[]
    for i in range(LED_COUNT):
        x=(phase+i*n/LED_COUNT)%n
        k=int(x);t=x-k;t=t*t*(3-2*t)
        a,b=colors[k],colors[(k+1)%n]
        rgb=tuple(x+(y-x)*t for x,y in zip(a,b))
        # Avoid a dark trough when two saturated colours crossfade. Preserve
        # interpolated peak brightness; never exceed the palette's peak.
        target=max(a)+(max(b)-max(a))*t
        high=max(rgb)
        if high and high<target:
            rgb=tuple(v*target/high for v in rgb)
        result.append(tuple(round(v) for v in rgb))
    return result


class Ambient:
    def __init__(self):
        self.key=None;self.colors=[];self.since=0;self.previous=None
    def frame(self,now,diff):
        elapsed=max(0,diff(now,self.since))
        colors=field(self.colors,elapsed)
        if self.previous is not None and elapsed<FADE_MS:
            t=elapsed/FADE_MS;t=t*t*(3-2*t)
            return [mix(a,b,t) for a,b in zip(self.previous,colors)]
        return colors
    def set_palette(self,key,raw,now,diff):
        colors=palette_colors(raw)
        if key==self.key and colors==self.colors:return False
        self.previous=self.frame(now,diff) if self.colors else None
        self.key=key;self.colors=colors;self.since=now
        return True
    def clear(self):
        self.key=None;self.colors=[];self.previous=None


def pulse_weight(ms):
    # Immediate low-level feedback, gentle rise, brief hold, gentle release.
    if ms>=1280:return None
    if ms<180:
        t=max(0,ms)/180;return .25+.75*t*t*(3-2*t)
    if ms<600:return 1.0
    t=(ms-600)/680;return 1-t*t*(3-2*t)
