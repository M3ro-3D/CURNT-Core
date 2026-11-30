from pathlib import Path

src = (Path(__file__).resolve().parents[1] / "curnt" / "web_setup_view_impl.py").read_text(encoding="utf-8")
assert "if(scope.matches&&scope.matches('[data-meshcore-light]'))boxes.push(scope)" in src
assert "syncLight(e.target.closest('[data-meshcore-light]'))" in src
assert "details.hidden=!enabled" in src
assert "details.classList.toggle('is-open',enabled)" in src
assert "details.querySelectorAll('[data-meshcore-light-duration]').forEach(el=>el.hidden=peak)" in src
print("rc64 MeshCore lighting UI contract: OK")
