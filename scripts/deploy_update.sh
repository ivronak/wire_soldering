#!/bin/bash
# Live update (server par root se chalta hai): band karo -> DB backup -> GitHub se naya code -> migrations -> chalu karo -> check.
# Kahin bhi fail hua to purana code aur purana database apne aap wapas.
set -u
APP=/home/portal.ivinfotech.com/wire_soldering
OWNER=porta1691
V=$APP/venv/bin
ENVFILE=/etc/wire-soldering.env
BK=/root/deploy_wire/backups/update_$(date +%Y%m%d_%H%M%S)
cd "$APP" || exit 1

SECRET=$(grep -E '^ERP_SECRET_KEY=' "$ENVFILE" 2>/dev/null | head -1 | cut -d= -f2-)
[ "${#SECRET}" -ge 32 ] || { echo "ERP_SECRET_KEY not found in $ENVFILE. Nothing was changed."; exit 1; }
# Flask command hamesha service user se, warna database file root ki ho jaati hai ("readonly database")
as_owner() { runuser -u $OWNER -- env HOME=/home/portal.ivinfotech.com FLASK_APP=run.py ERP_SECRET_KEY="$SECRET" "$@"; }
fix_owner() { find "$APP" -path "$APP/venv" -prune -o -exec chown $OWNER:$OWNER {} + ; }

git fetch origin main || { echo "Could not fetch from GitHub. Nothing was changed."; exit 1; }
git merge-base --is-ancestor HEAD origin/main || { echo "The server has commits that are not on GitHub. Nothing was changed."; exit 1; }
OLD_HEAD=$(git rev-parse HEAD)
mkdir -p "$BK"
echo "$OLD_HEAD" > "$BK/old_head.txt"

systemctl stop wire-soldering || { echo "Could not stop the service. Nothing was changed."; exit 1; }
$V/python - "$APP/instance/erp.db" "$BK/erp_before.db" <<'PY' || { systemctl start wire-soldering; echo "Database backup failed. Nothing was changed."; exit 1; }
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
assert dst.execute("pragma integrity_check").fetchone()[0] == "ok"
print("database backup ok, version", dst.execute("select version_num from alembic_version").fetchone()[0])
PY
echo "backup folder: $BK"

rollback() {
  echo "!!! FAILED at: $1 -> putting the old version back"
  systemctl stop wire-soldering
  git reset --hard "$OLD_HEAD"
  cp "$BK/erp_before.db" "$APP/instance/erp.db"
  fix_owner
  systemctl start wire-soldering
  echo "Old version restored."
  exit 1
}

git merge --ff-only origin/main || rollback "code update"
fix_owner
echo "code now at: $(git log --oneline -1)"
as_owner $V/flask db upgrade || rollback "database migration"
echo "database version: $(as_owner $V/flask db current 2>/dev/null | tail -1)"
systemctl start wire-soldering || rollback "start"

OK=0
for i in 1 2 3 4 5 6 7 8 9 10; do
  [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:5060/login)" = "200" ] && { OK=1; break; }
  sleep 2
done
[ "$OK" = "1" ] || rollback "login page check"
echo "DEPLOY OK. Backup is in $BK"
