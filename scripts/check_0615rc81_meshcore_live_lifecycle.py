from pathlib import Path

root = Path(__file__).resolve().parents[1]
view = (root / 'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
loading = (root / 'curnt/web_loading.py').read_text(encoding='utf-8')
version = (root / 'VERSION').read_text(encoding='utf-8').strip()

checks = {
    'version': version == '0.6.15rc81',
    'navigation event emitted': "window.dispatchEvent(new Event('curnt:navigation-start'))" in loading,
    'mesh listens for navigation': "window.addEventListener('curnt:navigation-start',stopLive,{once:true})" in view,
    'in-flight requests abortable': 'new AbortController()' in view and 'signal:liveAbort.signal' in view,
    'cleanup aborts requests': 'liveAbort.abort()' in view,
    'no interval poller': 'setInterval(()=>{refreshChannelHeads();refreshCurrent()},3000)' not in view,
    'non-overlap guard': 'liveBusy' in view and 'if(!liveActive||liveBusy||document.hidden)return' in view,
    'next poll scheduled after completion': 'Promise.allSettled([refreshChannelHeads(),refreshCurrent()]).finally' in view and 'liveTimer=setTimeout(runLive,3000)' in view,
    'pagehide cleanup retained': "window.addEventListener('pagehide',stopLive,{once:true})" in view,
}
failed = [name for name, ok in checks.items() if not ok]
if failed:
    raise SystemExit('rc81 lifecycle regression failed: ' + ', '.join(failed))
print('rc81 MeshCore live lifecycle contract: OK')
