from pathlib import Path
p=Path(__file__).resolve().parents[1]/'curnt/screens/curnt_mode.py'
s=p.read_text(encoding='utf-8')
assert 'bounded set of deterministic editorial zones' in s
assert 'ranked=ranked[:34]' in s
assert 'for _ in range(attempts)' not in s
assert 'fillers=list(tokens)' not in s
assert 'every selected term is drawn at most once' in s
print('rc33 MeshCore editorial art contract: OK')
