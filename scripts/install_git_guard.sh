#!/usr/bin/env bash
set -euo pipefail
cd /opt/curnt
mkdir -p .git/hooks
cat > .git/hooks/pre-commit <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
python3 privacy_scan.py
EOF
cat > .git/hooks/pre-push <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
python3 privacy_scan.py
EOF
chmod +x .git/hooks/pre-commit .git/hooks/pre-push
python3 privacy_scan.py
