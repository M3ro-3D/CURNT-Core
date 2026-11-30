from pathlib import Path
import ast
root=Path(__file__).resolve().parents[1]
runtime=(root/'curnt/modules/meshcoretastic/runtime.py').read_text()
app=(root/'curnt/app.py').read_text()
assert 'pending_presentation=[]' in runtime
assert 'lambda msg: self._emit(msg, pending_presentation)' in runtime
assert 'self._publish_messages(pending_presentation)' in runtime
assert runtime.index('result=MeshCorePoller') < runtime.index('self._publish_messages(pending_presentation)')
assert 'if self.on_message:\n                self.on_message(received)' not in runtime
assert app.index('self._render_lock = threading.Lock()') < app.index('self._meshcore_runtime.start()')
assert app.index('self._notification: Notification | None = None') < app.index('self._meshcore_runtime.start()')
assert app.index('self._night_end = night_window.end') < app.index('self._meshcore_runtime.start()')
ast.parse(runtime); ast.parse(app)
print('0.6.15rc86 MeshCore BLE/presentation boundary: OK')
