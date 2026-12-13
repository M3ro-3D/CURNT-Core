from __future__ import annotations
import threading, time, logging, math
from pathlib import Path
from curnt.lighting.base import LightingController
LOG=logging.getLogger(__name__)

class AddressableLighting(LightingController):
    supports_color=True; supports_effects=True
    def __init__(self, config, kind='ws2812'):
        self.kind=kind; self.config=config; self.pin=int(config.get('gpio',12)); self.led_count=max(1,int(config.get('led_count',60)))
        self.pixel_order=str(config.get('pixel_order','GRB' if kind=='ws2812' else 'GRBW')).upper()
        self._brightness=float(config.get('logical_brightness',40)); self._stop=threading.Event(); self._thread=None
        self._hardware_client=None
        self.segments=dict(config.get('segments',{})) if isinstance(config.get('segments',{}),dict) else {}
        self._current_pixels=[(0,0,0,0)]*self.led_count
        self._last_output_pixels=[(0,0,0,0)]*self.led_count
        self._presentation_transition_lock=threading.Lock()
        self._presentation_transition_thread=None
        self._presentation_transition_stop=threading.Event()
        self._presentation_transition_started=0.0
        self._presentation_transition_until=0.0
        self._presentation_transition_from=[(0,0,0,0)]*self.led_count
        self._presentation_transition_target=[(0,0,0,0)]*self.led_count
        try:
            self._initialize_strip()
        except Exception as exc:
            self._hardware_client=None
            LOG.warning('%s LED-Treiber nicht verfügbar: %s',kind.upper(),exc)

    def _initialize_strip(self):
        # Addressable LEDs are executed by the small local privileged hardware
        # service.  The CURNT content/runtime process stays unprivileged.
        from curnt.lighting.client import LightingHardwareClient
        client=LightingHardwareClient()
        # curnt-lighting.service is Type=simple: systemd can consider it started
        # before Python has created the Unix socket on a Pi Zero. Wait only here,
        # once during runtime initialization, instead of turning this into a
        # permanent polling channel.
        if not client.ping():
            socket_path=getattr(client,'socket_path',None)
            runtime_dir=Path(socket_path).parent if socket_path is not None else None
            if runtime_dir is None or not runtime_dir.is_dir():
                raise RuntimeError('lokaler LED-Hardwaredienst ist nicht gestartet')
            deadline=time.monotonic()+20.0
            while not client.ping():
                if time.monotonic()>=deadline:
                    raise RuntimeError('lokaler LED-Hardwaredienst ist nach 20 s nicht erreichbar')
                time.sleep(0.25)
        self._hardware_client=client
    @property
    def enabled(self): return self._hardware_client is not None
    def _write_output(self, normalized, *, strict=False):
        if not self._hardware_client:
            error=RuntimeError('lokaler LED-Hardwaredienst ist nicht verbunden')
            if strict: raise error
            LOG.warning('%s LED-Ausgabe fehlgeschlagen: %s',self.kind.upper(),error)
            return None
        try:
            result=self._hardware_client.pixels(normalized)
            self._last_output_pixels=list(normalized)
            LOG.debug(
                '%s LED-Frame angewendet: gpio=%s active_pixels=%s scale=%s',
                self.kind.upper(), result.get('gpio'), result.get('active_pixels'),
                result.get('power_scale'),
            )
            return result
        except Exception as exc:
            LOG.warning('%s LED-Ausgabe fehlgeschlagen: %s',self.kind.upper(),exc)
            if strict: raise
            return None

    def _normalize_output(self,pixels):
        scale=max(0,min(100,self._brightness))/100
        normalized=[]
        for p in list(pixels)[:self.led_count]:
            vals=(list(p)+[0,0,0,0])[:4]
            normalized.append(tuple(max(0,min(255,int(v*scale))) for v in vals))
        if len(normalized)<self.led_count:
            normalized.extend([(0,0,0,0)]*(self.led_count-len(normalized)))
        return normalized

    def cancel_presentation_transition(self):
        stop=getattr(self,'_presentation_transition_stop',None)
        if stop is not None:
            stop.set()
        thread=getattr(self,'_presentation_transition_thread',None)
        if thread and thread is not threading.current_thread():
            thread.join(timeout=.5)
        self._presentation_transition_thread=None
        self._presentation_transition_started=0.0
        self._presentation_transition_until=0.0
        self._presentation_transition_stop=threading.Event()

    def begin_presentation_transition(self,seconds=2.0):
        """Blend only the next presentation ownership change locally.

        Module-internal updates do not call this method. While the transition is
        active, effects may keep updating their desired frame; the transition
        worker always blends from the physically visible start frame to the
        newest target and then hands ownership back without another jump.
        """
        duration=max(0.0,float(seconds or 0.0))
        if duration<=0 or not self.enabled:
            return
        self.cancel_presentation_transition()
        now=time.monotonic()
        with self._presentation_transition_lock:
            self._presentation_transition_started=now
            self._presentation_transition_until=now+duration
            self._presentation_transition_from=list(self._last_output_pixels)
            self._presentation_transition_target=list(self._last_output_pixels)
        stop=self._presentation_transition_stop

        def run():
            while not stop.is_set():
                now_mono=time.monotonic()
                with self._presentation_transition_lock:
                    started=self._presentation_transition_started
                    until=self._presentation_transition_until
                    source=list(self._presentation_transition_from)
                    target=list(self._presentation_transition_target)
                span=max(.001,until-started)
                ratio=max(0.0,min(1.0,(now_mono-started)/span))
                frame=[tuple(int(round(a+(b-a)*ratio)) for a,b in zip(left,right)) for left,right in zip(source,target)]
                self._write_output(frame)
                if ratio>=1.0:
                    break
                stop.wait(.05)
            if not stop.is_set():
                with self._presentation_transition_lock:
                    final=list(self._presentation_transition_target)
                    self._presentation_transition_until=0.0
                self._write_output(final)
                self._presentation_transition_thread=None

        self._presentation_transition_thread=threading.Thread(target=run,name='curnt-led-presentation-transition',daemon=True)
        self._presentation_transition_thread.start()

    def _show(self,pixels,*,strict=False,bypass_transition=False):
        normalized=self._normalize_output(pixels)
        if not bypass_transition and time.monotonic()<float(getattr(self,'_presentation_transition_until',0.0) or 0.0):
            with self._presentation_transition_lock:
                self._presentation_transition_target=list(normalized)
            return None
        return self._write_output(normalized,strict=strict)
    def hardware_test(self,duration_seconds=3.0):
        """Apply a deliberately obvious, power-safe physical LED test frame.

        Seven pixels are enough to verify data/output without dimming an entire
        60-pixel Pi-powered frame down to a barely visible level.
        """
        if not self.enabled:
            raise RuntimeError(f"{self.kind.upper()} LED-Hardwaredienst ist nicht verfügbar")
        self.stop_effect()
        count=max(1,min(7,self.led_count))
        test=[(255,255,255,255 if self.kind=='sk6812' else 0)]*count
        test.extend([(0,0,0,0)]*(self.led_count-count))
        old_brightness=self._brightness
        self._brightness=100.0
        try:
            return self._show(test,strict=True,bypass_transition=True)
        finally:
            # The presentation/runtime owner restores the current desired state
            # after the finite test window. Replaying _current_pixels here caused
            # stale full-strip frames to flash immediately before that restore.
            self._brightness=old_brightness

    def set_brightness(self, logical, *, apply=True):
        self._brightness=max(0,min(100,float(logical)))
        if not apply:
            return
        if self._brightness<=0:
            self._show([(0,0,0,0)]*self.led_count)
        else:
            self._show(self._current_pixels)

    def set(self,logical):
        self.set_brightness(logical, apply=True)
    def _baseline_led_indices(self, pattern):
        """Return zero-based pixels owned by the white baseline light.

        Pattern selection is deliberately local hardware behavior.  Corner mode
        derives its pixels from the physical side definitions: the first and
        last LED of every configured side.  No second corner mapping exists.
        """
        pattern=str(pattern or "all").strip().lower()
        if pattern == "alternate":
            return set(range(0, self.led_count, 2))
        if pattern == "corners":
            indices=set()
            for side in ("right", "top", "left", "bottom"):
                raw=self.segments.get(side, {})
                if not isinstance(raw, dict):
                    continue
                for edge in ("start", "end"):
                    try:
                        physical=int(raw.get(edge, 0) or 0)
                    except (TypeError, ValueError):
                        continue
                    if 1 <= physical <= self.led_count:
                        indices.add(physical - 1)
            return indices
        if pattern == "middle":
            indices=set()
            for side in ("right", "top", "left", "bottom"):
                raw=self.segments.get(side, {})
                if not isinstance(raw, dict):
                    continue
                try:
                    start=int(raw.get("start", 0) or 0)
                    end=int(raw.get("end", 0) or 0)
                except (TypeError, ValueError):
                    continue
                if not (1 <= start <= self.led_count and 1 <= end <= self.led_count):
                    continue
                # Pick exactly one physical midpoint.  For an even-sized side,
                # choose the of the two centre pixels nearest ``start`` so the
                # result stays deterministic even when a segment runs backwards.
                direction=1 if end >= start else -1
                count=abs(end-start)+1
                physical=start + direction*((count-1)//2)
                indices.add(physical-1)
            return indices
        return set(range(self.led_count))

    def solid(self, logical, color=None, *, baseline_led_pattern="all", strict=False):
        """Own the strip with one persistent local solid frame.

        """
        self.stop_effect()
        self._brightness=max(0,min(100,float(logical)))
        if color is None:
            color=(0,0,0,255) if self.kind=='sk6812' else (255,255,255,0)
        vals=(list(color)+[0,0,0,0])[:4]
        pixel=tuple(max(0,min(255,int(value))) for value in vals)
        pattern=str(baseline_led_pattern or "all").strip().lower()
        enabled=self._baseline_led_indices(pattern)
        self._current_pixels=[pixel if index in enabled else (0,0,0,0) for index in range(self.led_count)]
        return self._show(self._current_pixels, strict=strict)
    def off(self, *, strict=False):
        self.stop_effect()
        self._current_pixels=[(0,0,0,0)]*self.led_count
        return self._show(self._current_pixels, strict=strict)

    def apply_baseline(self, brightness, *, baseline_led_pattern="all"):
        """Local baseline writes must report failure so the arbiter can retry."""
        if brightness <= 0:
            return self.off(strict=True)
        return self.solid(brightness, baseline_led_pattern=baseline_led_pattern, strict=True)
    def fade_to(self,logical,seconds=.8,start=25): self.set(logical)
    def temporary_pulse(self, duration_seconds=60, min_brightness=10, max_brightness=80, color=None, key=""):
        """Bounded full-frame colour pulse; effect owns all LEDs, never baseline patterns."""
        self.stop_effect()
        duration=max(.1,float(duration_seconds or .1)); lo=max(0.,min(100.,float(min_brightness))); hi=max(lo,min(100.,float(max_brightness)))
        vals=(list(color or ((0,0,0,255) if self.kind=='sk6812' else (255,255,255,0)))+[0,0,0,0])[:4]
        pixel=tuple(max(0,min(255,int(v))) for v in vals)
        self._stop=threading.Event(); stop=self._stop
        def run():
            started=time.monotonic()
            while not stop.is_set():
                elapsed=time.monotonic()-started
                if elapsed >= duration: break
                phase=(elapsed % 2.4)/2.4
                wave=(1.0-abs(2.0*phase-1.0))
                self._brightness=lo+(hi-lo)*wave
                self._current_pixels=[pixel]*self.led_count
                self._show(self._current_pixels)
                stop.wait(.05)
            if not stop.is_set():
                self._brightness=0
                self._current_pixels=[(0,0,0,0)]*self.led_count
                self._show(self._current_pixels)
        self._thread=threading.Thread(target=run,name='curnt-led-meshcore-pulse',daemon=True); self._thread.start()

    def temporary_peak(self, duration_seconds=1.0, brightness=80, color=None, key=""):
        """Immediate full-frame peak followed by one linear fade to off."""
        self.stop_effect()
        duration=max(.1,float(duration_seconds or 1.0)); hi=max(0.,min(100.,float(brightness or 80)))
        vals=(list(color or ((0,0,0,255) if self.kind=='sk6812' else (255,255,255,0)))+[0,0,0,0])[:4]
        pixel=tuple(max(0,min(255,int(v))) for v in vals)
        self._stop=threading.Event(); stop=self._stop
        def run():
            started=time.monotonic()
            while not stop.is_set():
                elapsed=time.monotonic()-started
                if elapsed >= duration: break
                self._brightness=hi*max(0.0,1.0-(elapsed/duration))
                self._current_pixels=[pixel]*self.led_count
                self._show(self._current_pixels)
                stop.wait(.025)
            if not stop.is_set():
                self._brightness=0
                self._current_pixels=[(0,0,0,0)]*self.led_count
                self._show(self._current_pixels)
        self._brightness=hi
        self._current_pixels=[pixel]*self.led_count
        self._show(self._current_pixels)
        self._thread=threading.Thread(target=run,name='curnt-led-meshcore-peak',daemon=True); self._thread.start()

    def notification_pulse(self,seconds=20,restore_brightness=None):
        """Show a bounded white overlay and then restore the latest owned frame.

        Feedback must never become a second lighting owner. In particular it must
        not leave a latched white SK6812 frame behind after an unrelated touch.
        """
        duration=max(.1,float(seconds or 0.1))
        old_brightness=self._brightness
        feedback_brightness=max(old_brightness,70.0)
        self._brightness=feedback_brightness
        self.cancel_presentation_transition()
        try:
            self._show([(255,255,255,255 if self.kind=='sk6812' else 0)]*self.led_count)
        finally:
            self._brightness=old_brightness

        def restore():
            # _current_pixels is deliberately read at restore time. If a real
            # presentation/effect advanced while feedback was visible, restore
            # that newest state rather than a stale snapshot.
            self._show(list(self._current_pixels))
        timer=threading.Timer(duration,restore)
        timer.daemon=True
        timer.start()
    def touch_feedback(self,duration_ms=300,restore_brightness=None):
        self.notification_pulse(max(.1,float(duration_ms or 300)/1000.0),restore_brightness)
    def stop_effect(self):
        """Stop exactly one local effect before another writer may take ownership.

        Never replace the stop Event while the old thread is still alive: effect
        loops read ``self._stop`` dynamically, so doing that can resurrect an old
        thread and leave multiple LED writers competing for the same strip.
        """
        stop=getattr(self,"_stop",None)
        if stop is not None:
            stop.set()
        thread=getattr(self,"_thread",None)
        if thread and thread is not threading.current_thread():
            thread.join(timeout=2.0)
            if thread.is_alive():
                raise RuntimeError(f"LED-Effekt {thread.name} konnte nicht sauber beendet werden")
        self._thread=None
        self._stop=threading.Event()
        self._timed_progress_key=""


    @staticmethod
    def _center_out_groups(indices):
        """Return physical LED groups ordered from the segment centre outwards."""
        ordered=list(indices or [])
        if not ordered:
            return []
        groups=[]
        count=len(ordered)
        if count % 2:
            middle=count//2
            groups.append([ordered[middle]])
            offset=1
            while middle-offset >= 0 or middle+offset < count:
                group=[]
                if middle-offset >= 0:
                    group.append(ordered[middle-offset])
                if middle+offset < count:
                    group.append(ordered[middle+offset])
                groups.append(group)
                offset+=1
        else:
            left=count//2-1; right=count//2
            offset=0
            while left-offset >= 0 or right+offset < count:
                group=[]
                if left-offset >= 0:
                    group.append(ordered[left-offset])
                if right+offset < count:
                    group.append(ordered[right+offset])
                groups.append(group)
                offset+=1
        return groups

    @staticmethod
    def _timed_progress_state(*, elapsed, duration, groups, steps):
        """Return the currently filling group and its discrete brightness level.

        Completed groups are implicitly 100 %. The active group advances through
        the configured levels (25/50/75/100 by product default). This helper is
        shared by rendering and diagnostics so the log always describes exactly
        the state that was sent to the strip.
        """
        if not groups or duration <= 0:
            return 0, 0
        group_span=duration/len(groups)
        if elapsed >= duration:
            return len(groups)-1, 100
        group_index=min(len(groups)-1,max(0,int(elapsed/group_span))) if group_span>0 else len(groups)-1
        start=group_index*group_span
        phase=(elapsed-start)/group_span if group_span>0 else 1.0
        step_index=min(len(steps)-1,int(max(0.0,min(0.999999,phase))*len(steps)))
        return group_index, steps[step_index]

    @staticmethod
    def _ambient_gradient(ambient_indices, palette, segment_groups=()):
        """Map artwork colours symmetrically across the three-sided frame.

        Spotify ambience is cover-led, not height-led: the top is no longer a
        forced bright zone. With the normal right/top/left geometry, both side
        rails mirror each other by height and the top rail mirrors around its
        centre. Near-white output is capped at 25% of the actual ambient LEDs;
        the independent bottom progress segment is not part of this mapping.
        """
        ordered=list(ambient_indices or ())
        colours=[tuple(max(0,min(255,int(v or 0))) for v in (list(c)+[0,0,0,0])[:4]) for c in (palette or ())]
        if not ordered or not colours:
            return {}
        if len(colours)==1:
            return {idx: colours[0] for idx in ordered}

        from curnt.lighting.color_utils import near_white

        # Spread palette positions instead of sorting them spatially by
        # luminance. The permutation deliberately alternates distant palette
        # entries, giving neighbouring LEDs useful cover variation.
        order=[]
        lo,hi=0,len(colours)-1
        while lo <= hi:
            order.append(lo)
            lo += 1
            if lo <= hi:
                order.append(hi)
                hi -= 1
        sequence=[colours[i] for i in order]

        groups=[list(group) for group in (segment_groups or ()) if group]
        result={}
        if len(groups) == 3:
            right,top,left=groups
            # Right is normally bottom->top and left top->bottom in the CURNT
            # segment map, hence the reversed side lookup for true mirroring.
            for pos,idx in enumerate(right):
                colour=sequence[pos % len(sequence)]
                result[idx]=colour
                if pos < len(left):
                    result[left[-1-pos]]=colour
            # Any asymmetric surplus remains deterministic rather than dark.
            for pos,idx in enumerate(left):
                result.setdefault(idx,sequence[(len(right)-1-pos) % len(sequence)])
            half=(len(top)+1)//2
            for pos in range(half):
                # Top is an equal part of the cover mapping. Start with the
                # same mixed sequence instead of skipping its darkest entry;
                # this prevents an implicit bright-only top zone.
                colour=sequence[pos % len(sequence)]
                result[top[pos]]=colour
                result[top[-1-pos]]=colour
        else:
            # Compatibility for callers/tests without physical segment groups.
            for pos,idx in enumerate(ordered):
                result[idx]=sequence[pos % len(sequence)]

        # Enforce the cap on *output LEDs*, while preserving mirror symmetry by
        # replacing white-family LEDs in symmetric groups together.
        cap=int(len(ordered)*0.25)
        nonwhite=[c for c in sequence if not near_white(c) and max(c[:3])-min(c[:3]) >= 24]
        if nonwhite and sum(1 for idx in ordered if near_white(result.get(idx,(0,0,0,0)))) > cap:
            replacement=max(nonwhite,key=lambda c:max(c[:3])-min(c[:3]))
            symmetric=[]
            if len(groups) == 3:
                right,top,left=groups
                for pos,idx in enumerate(right):
                    pair=[idx]
                    if pos < len(left): pair.append(left[-1-pos])
                    symmetric.append(pair)
                for pos in range((len(top)+1)//2):
                    pair=[top[pos]]
                    other=top[-1-pos]
                    if other != top[pos]: pair.append(other)
                    symmetric.append(pair)
            else:
                symmetric=[[idx] for idx in ordered]
            for pair in symmetric:
                current=sum(1 for idx in ordered if near_white(result.get(idx,(0,0,0,0))))
                if current <= cap:
                    break
                if any(near_white(result.get(idx,(0,0,0,0))) for idx in pair):
                    for idx in pair:
                        result[idx]=replacement
        return result

    @staticmethod
    def _drift_ambient(gradient, elapsed):
        """Move broad cover-colour fields along the physical ambient path.

        The ordered mapping follows right, top, left; bottom is never part
        of this effect. A complete circuit takes 24 seconds. Adjacent LEDs
        sample the same continuous field at different spatial positions.
        """
        from curnt.lighting.color_utils import near_white, hue_distance
        indices=list(gradient)
        colours=list(dict.fromkeys(gradient.values()))
        if not colours:
            return {}
        phase=(max(0.0,elapsed)%24.0)/24.0
        if len(colours)==1:
            colour=colours[0]
            return {idx:tuple(round(v*(1.0-0.08*(1-math.cos(2*math.pi*(phase-pos/len(indices))))/2)) for v in colour)
                    for pos,idx in enumerate(indices)}
        # Preserve the static mapping's white budget for chromatic covers.
        # A smooth chroma-preserving brightness ceiling avoids accidental
        # bright whites when complementary hues are interpolated.
        chromatic=any(max(c[:3])-min(c[:3])>=24 and not near_white(c) for c in colours)
        white_budget=sum(near_white(c) for c in gradient.values())
        contrasting = [not near_white(a) and not near_white(b)
                       and min(max(a[:3])-min(a[:3]), max(b[:3])-min(b[:3])) >= 24
                       and hue_distance(a,b) >= 1/6
                       for a,b in zip(colours, colours[1:]+colours[:1])]
        result={}
        for pos,idx in enumerate(indices):
            x=((pos/len(indices)-phase)%1.0)*len(colours)
            k=int(x)%len(colours)
            t=x-int(x)
            a,b=colours[k],colours[(k+1)%len(colours)]
            # Keep broad fields of contrasting artwork hues visible instead of
            # spending almost the whole cycle mixing complementary colours.
            # No extra brightness or new palette anchors; continuous endpoints.
            if contrasting[k]:
                t=max(0.0,min(1.0,(t-.15)/.70))
            t=t*t*(3-2*t)
            mixed=tuple(round(u+(v-u)*t) for u,v in zip(a,b))
            result[idx]=mixed
        if chromatic:
            whites=[idx for idx in indices if near_white(result[idx])]
            # Keep the brightest white-family samples; suppress excess only.
            whites.sort(key=lambda idx:max(result[idx][:3]),reverse=True)
            for idx in whites[white_budget:]:
                c=result[idx]
                factor=144/max(c[:3])
                result[idx]=tuple(round(v*factor) for v in c)
        return result

    @staticmethod
    def _timed_progress_pixels(*, led_count, elapsed, duration, ambient_indices, groups, ambient, progress, steps, ambient_palette=(), ambient_segment_groups=(), ambient_gradient=None):
        px=[(0,0,0,0)]*int(led_count)
        gradient=ambient_gradient if ambient_gradient is not None else (AddressableLighting._ambient_gradient(ambient_indices, ambient_palette, ambient_segment_groups) if ambient_palette else {})
        for physical_index in ambient_indices:
            if 0 <= physical_index < led_count:
                px[physical_index]=gradient.get(physical_index, ambient)
        active_group, active_level=AddressableLighting._timed_progress_state(
            elapsed=elapsed, duration=duration, groups=groups, steps=steps,
        )
        for group_index,group in enumerate(groups):
            level=100 if group_index < active_group else active_level if group_index == active_group else 0
            if level <= 0:
                continue
            colour=tuple(int(round(channel*level/100.0)) for channel in progress)
            for physical_index in group:
                if 0 <= physical_index < led_count:
                    px[physical_index]=colour
        return px

    def temporary_solid(self, duration_seconds=60.0, brightness=60.0, color=(255,255,255,0)):
        """Show one solid colour locally for a bounded time, then fail safe to off."""
        duration=max(1.0,float(duration_seconds or 60.0))
        level=max(0.0,min(100.0,float(brightness or 0.0)))
        colour=tuple(max(0,min(255,int(v or 0))) for v in (list(color)+[0,0,0,0])[:4])
        self.stop_effect()
        self.set_brightness(level, apply=False)

        def run():
            frame=[colour]*self.led_count
            self._current_pixels=list(frame)
            self._show(frame)
            if not self._stop.wait(duration):
                self._current_pixels=[(0,0,0,0)]*self.led_count
                self._show(self._current_pixels)

        self._thread=threading.Thread(target=run,name="curnt-led-temporary-solid",daemon=True)
        self._thread.start()

    def timed_progress(
        self,
        duration_seconds,
        position_seconds=0.0,
        *,
        ambient_color=(255,255,255,0),
        ambient_palette=(),
        ambient_segments=("right","top","left"),
        progress_segment="bottom",
        progress_color=(255,255,255,255),
        progress_mode="center_out",
        brightness_steps=(25,50,75,100),
        fade_in_seconds=0.0,
        fade_out_seconds=0.0,
        crossfade_seconds=0.0,
        ambient_drift=False,
        key=None,
    ):
        """Run a generic node-local timed progress effect.

        The caller supplies semantic timing and colours once. The node owns all
        intermediate LED updates locally, so no per-frame network streaming is
        required.  The physical segment map remains node-owned.
        """
        from curnt.gen2.state import segment_led_indices
        duration=float(duration_seconds or 0.0)
        if duration <= 0:
            raise ValueError("timed_progress benötigt eine positive Dauer")
        position=max(0.0,min(duration,float(position_seconds or 0.0)))
        mode=str(progress_mode or "center_out").strip().lower()
        if mode != "center_out":
            raise ValueError(f"Nicht unterstützter Fortschrittsmodus: {progress_mode}")
        progress_indices=segment_led_indices(self.segments,str(progress_segment),self.led_count)
        if not progress_indices:
            raise ValueError(f"timed_progress: Progress-Segment {progress_segment!r} ist lokal nicht konfiguriert")
        groups=self._center_out_groups(progress_indices)
        if not groups:
            raise ValueError("timed_progress: Progress-Segment ist leer")
        ambient=tuple(max(0,min(255,int(v or 0))) for v in (list(ambient_color)+[0,0,0,0])[:4])
        palette=tuple(tuple(max(0,min(255,int(v or 0))) for v in (list(item)+[0,0,0,0])[:4]) for item in (ambient_palette or ()))
        progress=tuple(max(0,min(255,int(v or 0))) for v in (list(progress_color)+[0,0,0,0])[:4])
        steps=tuple(max(0,min(100,int(v or 0))) for v in list(brightness_steps or (25,50,75,100)))
        steps=steps or (100,)
        fade_in=max(0.0,float(fade_in_seconds or 0.0))
        fade_out=max(0.0,float(fade_out_seconds or 0.0))
        effect_key=str(key or "")
        if effect_key and getattr(self,"_timed_progress_key","")==effect_key and self._thread and self._thread.is_alive():
            return
        previous_timed = bool(getattr(self, "_timed_progress_key", ""))
        ambient_indices=[]
        ambient_segment_groups=[]
        ambient_sizes={}
        for segment in ambient_segments or ():
            indices=segment_led_indices(self.segments,str(segment),self.led_count)
            ambient_sizes[str(segment)]=len(indices)
            if not indices:
                raise ValueError(f"timed_progress: Ambient-Segment {segment!r} ist lokal nicht konfiguriert")
            ambient_indices.extend(indices)
            ambient_segment_groups.append(indices)
        if set(ambient_indices).intersection(progress_indices):
            raise ValueError("timed_progress: Ambient- und Progress-Segmente überschneiden sich")
        LOG.info(
            "timed_progress gestartet: duration=%.2fs position=%.2fs ambient=%s progress=%s(%d)",
            duration, position, ambient_sizes, progress_segment, len(progress_indices),
        )
        # Stop the old writer before sampling its final raw frame. The strip
        # stays latched; neither stop_effect nor this handover writes black.
        self.stop_effect()
        self._timed_progress_key=effect_key
        crossfade=max(0.0,float(crossfade_seconds or 0.0))
        previous_pixels=list(self._current_pixels) if previous_timed else [(0,0,0,0)]*self.led_count
        anchor=time.monotonic()-position
        effect_started=time.monotonic()
        base_gradient=self._ambient_gradient(ambient_indices,palette,ambient_segment_groups) if palette else {}
        ordered_gradient={idx:base_gradient[idx] for idx in ambient_indices if idx in base_gradient}
        drift=bool(ambient_drift and base_gradient)
        LOG.info("timed_progress ambient_drift: requested=%s active=%s colours=%d interval=%.0fms mode=spatial_wave",
                 bool(ambient_drift), drift, len(set(base_gradient.values())), 100 if drift else 0)

        def run():
            last_log_state=None
            while not self._stop.is_set():
                now_mono=time.monotonic()
                elapsed=max(0.0,min(duration,now_mono-anchor))
                px=self._timed_progress_pixels(
                    led_count=self.led_count, elapsed=elapsed, duration=duration,
                    ambient_indices=ambient_indices, groups=groups, ambient=ambient,
                    progress=progress, steps=steps, ambient_palette=palette,
                    ambient_segment_groups=ambient_segment_groups,
                    ambient_gradient=self._drift_ambient(ordered_gradient, now_mono-effect_started) if drift else base_gradient,
                )
                fade=1.0
                if fade_in > 0:
                    fade=min(fade,max(0.0,min(1.0,(now_mono-effect_started)/fade_in)))
                if fade_out > 0:
                    remaining=max(0.0,duration-elapsed)
                    fade=min(fade,max(0.0,min(1.0,remaining/fade_out)))
                if fade < 1.0:
                    px=[tuple(int(round(channel*fade)) for channel in pixel) for pixel in px]
                if crossfade > 0:
                    ratio=min(1.0,max(0.0,(now_mono-effect_started)/crossfade))
                    # Only ambient channels blend; the bottom segment remains
                    # the current track's exact local progress indicator.
                    for i in ambient_indices:
                        px[i]=tuple(round(a+(b-a)*ratio) for a,b in zip(previous_pixels[i],px[i]))
                self._current_pixels=list(px)
                result=self._show(px)
                progress_group, progress_level=self._timed_progress_state(
                    elapsed=elapsed, duration=duration, groups=groups, steps=steps,
                )
                log_state=(progress_group,progress_level,elapsed>=duration)
                if not drift or log_state != last_log_state:
                    LOG.info(
                        "timed_progress Zustand: group=%d/%d brightness=%d%% elapsed=%.2fs/%.2fs active_pixels=%s power_scale=%s",
                        progress_group+1, len(groups), progress_level, elapsed, duration,
                        result.get("active_pixels") if isinstance(result,dict) else "?",
                        result.get("power_scale") if isinstance(result,dict) else "?",
                    )
                    last_log_state=log_state
                if elapsed >= duration:
                    # Keep the final ambient frame latched, even if the new
                    # cover has not arrived. Finish an in-flight blend first.
                    self._stop.wait(0.1 if crossfade > 0 and now_mono-effect_started < crossfade else 3600.0)
                    continue
                group_span=duration/len(groups)
                group_index=min(len(groups)-1,int(elapsed/group_span)) if group_span>0 else len(groups)-1
                within=elapsed-group_index*group_span
                sub_span=group_span/len(steps)
                next_boundary=(group_index*group_span)+(int(within/sub_span)+1)*sub_span if sub_span>0 else duration
                wait=max(0.02,next_boundary-elapsed)
                if ((crossfade > 0 and (now_mono-effect_started) < crossfade)
                        or (fade_in > 0 and (now_mono-effect_started) < fade_in)
                        or (fade_out > 0 and (duration-elapsed) <= fade_out)):
                    # Fades are local visual animation, not network streaming.
                    # Keep them smooth while the node owns the strip.
                    wait=min(wait,0.1)
                if drift:
                    wait=min(wait,0.1)
                self._stop.wait(wait)

        self._thread=threading.Thread(target=run,name="curnt-led-timed-progress",daemon=True)
        self._thread.start()
    def effect(self,name):
        self.stop_effect()
        fn=getattr(self,f'_effect_{name}',None)
        if fn and self.enabled:
            self._thread=threading.Thread(target=fn,name=f'curnt-led-{name}',daemon=True); self._thread.start()
    def _splash_target_indices(self):
        """Return one quiet splash marker on the physical lower edge.

        Side/top markers were visually noisy on the real portrait frame.  The
        splash intentionally owns only the innermost bottom-centre LED.
        """
        from curnt.gen2.state import segment_led_indices
        bottom=segment_led_indices(self.segments,"bottom",self.led_count)
        if not bottom:
            return set()
        center_group=self._center_out_groups(bottom)
        if not center_group or not center_group[0]:
            return set()
        return {center_group[0][0]}

    def _effect_splash_logo(self):
        """Quiet white splash markers derived from the configured frame geometry."""
        targets=self._splash_target_indices()
        if not targets:
            return
        colour=(0,0,0,255) if self.kind=="sk6812" else (255,255,255,0)
        started=time.monotonic()
        while not self._stop.is_set():
            fade=max(0.0,min(1.0,(time.monotonic()-started)/10.0))
            px=[(0,0,0,0)]*self.led_count
            scaled=tuple(int(round(channel*fade)) for channel in colour)
            for index in targets:
                if 0 <= index < self.led_count:
                    px[index]=scaled
            self._current_pixels=list(px)
            self._show(px)
            self._stop.wait(0.1 if fade < 1.0 else 1.0)

    def _effect_kitt(self):
        # Splash only: red scanner on the configured physical lower edge.
        from curnt.gen2.state import segment_led_indices
        bottom=segment_led_indices(self.segments,"bottom",self.led_count)
        if not bottom:
            return
        n=len(bottom)
        while not self._stop.is_set():
            reverse=range(max(0,n-2),0,-1) if n>2 else range(0)
            for seq in (range(n),reverse):
                for pos in seq:
                    px=[(0,0,0,0)]*self.led_count
                    for d,v in ((0,255),(1,100),(-1,100)):
                        logical=pos+d
                        if 0<=logical<n:px[bottom[logical]]=(v,0,0,0)
                    self._show(px); time.sleep(.045)
    def _effect_warp_core(self):
        # Light-blue sides, white energy gradient repeatedly moving from centre up/down.
        mid=(self.led_count-1)/2
        while not self._stop.is_set():
            for step in range(max(2,self.led_count//2+4)):
                px=[(80,190,255,0)]*self.led_count
                for i in range(self.led_count):
                    dist=abs(abs(i-mid)-step)
                    if dist<4:
                        a=max(0,1-dist/4); px[i]=(int(80+175*a),int(190+65*a),255,int(255*a) if self.kind=='sk6812' else 0)
                self._show(px); time.sleep(.07)
    def _effect_flux_capacitor(self):
        while not self._stop.is_set():
            for level in list(range(20,256,24))+list(range(255,19,-24)):
                w=level if self.kind=='sk6812' else 0; rgb=0 if self.kind=='sk6812' else level
                self._show([(rgb,rgb,rgb,w)]*self.led_count); time.sleep(.06)
    def _effect_blue_pulse(self):
        while not self._stop.is_set():
            for level in list(range(20,181,16))+list(range(180,19,-16)):
                self._show([(0,int(level*.55),level,0)]*self.led_count); time.sleep(.07)
    def _effect_red_breathe(self):
        while not self._stop.is_set():
            for level in list(range(8,150,10))+list(range(150,7,-10)):
                self._show([(level,0,0,0)]*self.led_count); time.sleep(.08)
    def _effect_green_data(self):
        while not self._stop.is_set():
            for pos in range(self.led_count):
                px=[(0,10,0,0)]*self.led_count; px[pos]=(0,220,40,0); self._show(px); time.sleep(.035)
    def _effect_cyan_run(self):
        while not self._stop.is_set():
            for pos in range(self.led_count):
                px=[(0,20,25,0)]*self.led_count
                for d in range(4): px[(pos-d)%self.led_count]=(0,max(30,210-d*50),max(40,255-d*50),0)
                self._show(px); time.sleep(.04)
    def _effect_death_star(self):
        while not self._stop.is_set():
            self._show([(20,20,20,0)]*self.led_count)
            if self._stop.wait(8): break
            for level in range(20,256,30): self._show([(10,level,10,0)]*self.led_count); time.sleep(.05)
            if self._stop.wait(.25): break
    def _effect_behemoth(self):
        while not self._stop.is_set():
            for pos in range(self.led_count):
                px=[(0,0,3,0)]*self.led_count
                for d in range(8):
                    j=pos-d
                    if j>=0:px[j]=(0,max(5,100-d*10),max(10,255-d*25),0)
                self._show(px); time.sleep(.05)
    def cleanup(self):
        self.cancel_presentation_transition()
        self.stop_effect()
        if self._hardware_client:
            try:self._hardware_client.off()
            except Exception as exc:LOG.warning('%s LED-Ausgabe konnte nicht ausgeschaltet werden: %s',self.kind.upper(),exc)
        self._hardware_client=None
