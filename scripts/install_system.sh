#!/usr/bin/env bash
# Jednorazowo: sudo scripts/install_system.sh
# Poprawia usługę Solr z AUR, zakłada kolekcję „rynek”, włącza timer pobierania co godzinę
# i robi pierwsze pobranie. Można uruchomić ponownie (np. po zmianie schematu).
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Uruchom przez sudo: sudo $0" >&2; exit 1; }
USER_NAME=${SUDO_USER:?Uruchom przez sudo ze swojego konta, nie jako root}
REPO=$(cd "$(dirname "$0")/.." && pwd)
[[ -x $REPO/.venv/bin/python ]] || { echo "Brak $REPO/.venv: python -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2; exit 1; }
[[ -d /usr/lib/jvm/java-21-openjdk ]] || { echo "Brak Javy 21: pacman -S jdk21-openjdk" >&2; exit 1; }

echo "1/4 Nakładka na solr.service"
install -Dm644 "$REPO/deploy/solr-rynek.conf" /etc/systemd/system/solr.service.d/rynek.conf

echo "2/4 Usługa i timer pobierania"
sed -e "s|@USER@|$USER_NAME|g" -e "s|@REPO@|$REPO|g" "$REPO/deploy/rynek-pobieranie.service" \
    > /etc/systemd/system/rynek-pobieranie.service
install -m644 "$REPO/deploy/rynek-pobieranie.timer" /etc/systemd/system/rynek-pobieranie.timer
systemctl daemon-reload

echo "3/4 Start Solr i kolekcja"
systemctl restart solr.service
sudo -u "$USER_NAME" "$REPO/.venv/bin/python" "$REPO/harvest.py" --setup

echo "4/4 Timer i pierwsze pobranie (ok. 1 min)"
systemctl enable --now rynek-pobieranie.timer
systemctl start rynek-pobieranie.service || true
tail -n 1 "$REPO/logs/pobrania.jsonl" 2>/dev/null || journalctl -u rynek-pobieranie.service -n 20 --no-pager
systemctl list-timers rynek-pobieranie.timer --no-pager
