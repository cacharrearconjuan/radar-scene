#!/bin/sh
# Cambia la clave de la pasarela super-ia que usaba OpenHands (UNI_API_KEY).
# No toca la clave de GitHub/radar (GH_ACTIONS_KEY) ni la de administrador.
# Uso (consola de la LXC 118):  sh /root/rotar-clave-openhands.sh
set -eu
DIR=${DIR:-/opt/super-ia}
ENV="$DIR/.env"
YAML="$DIR/uniapi/api.yaml"
URL=${URL:-http://127.0.0.1:8001/v1/models}

[ -f "$ENV" ] && [ -f "$YAML" ] || { echo "❌ No encuentro $ENV o $YAML"; exit 1; }
VIEJA=$(sed -n 's/^UNI_API_KEY=//p' "$ENV" | tr -d '"'"'"' \r' | head -n1)
[ -n "$VIEJA" ] || { echo "❌ No hay UNI_API_KEY en .env"; exit 1; }
for k in GH_ACTIONS_KEY UNI_ADMIN_KEY; do
  OTRA=$(sed -n "s/^$k=//p" "$ENV" | tr -d '"'"'"' \r' | head -n1)
  [ "$OTRA" != "$VIEJA" ] || { echo "❌ UNI_API_KEY es igual que $k: no sigo para no romper el radar"; exit 1; }
done
N=$(grep -cF -- "$VIEJA" "$YAML" || true)
[ "$N" -ge 1 ] || { echo "❌ La clave de OpenHands no aparece en api.yaml: no sigo (pásame la salida)"; exit 1; }

codigo() { curl -s -o /dev/null -w '%{http_code}' -m 10 -H "Authorization: Bearer $1" "$URL" || echo 000; }
[ "$(codigo "$VIEJA")" = 200 ] || echo "⚠️  La clave vieja ya no respondía bien antes del cambio (sigo igualmente)"

NUEVA="sk-$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
FECHA=$(date +%Y%m%d-%H%M)
cp -p "$ENV" "$ENV.antes-rotar-$FECHA"
cp -p "$YAML" "$YAML.antes-rotar-$FECHA"
chmod 600 "$ENV.antes-rotar-$FECHA" "$YAML.antes-rotar-$FECHA"

# Sustitución literal (sin expresiones regulares)
cambia() {
  awk -v v="$VIEJA" -v n="$NUEVA" '{ s=$0; o=""; while ((i=index(s,v))>0) { o=o substr(s,1,i-1) n; s=substr(s,i+length(v)) } print o s }' "$1" > "$1.tmp"
  cat "$1.tmp" > "$1" && rm -f "$1.tmp"
}
cambia "$ENV"
cambia "$YAML"
[ -f "$YAML.nuevo" ] && cambia "$YAML.nuevo"
echo "· Clave cambiada en .env y api.yaml ($N sitio(s)). Copias: *.antes-rotar-$FECHA"

echo "· Esperando a que la pasarela recargue…"
i=0
while [ $i -lt 12 ]; do
  sleep 5; i=$((i+1))
  NV=$(codigo "$NUEVA"); VJ=$(codigo "$VIEJA")
  [ "$NV" = 200 ] && [ "$VJ" != 200 ] && break
done
if [ "$NV" != 200 ]; then
  echo "· No ha recargado sola: reinicio uni-api"
  docker restart uni-api >/dev/null 2>&1 || true
  sleep 8; NV=$(codigo "$NUEVA"); VJ=$(codigo "$VIEJA")
fi

if [ "$NV" = 200 ] && [ "$VJ" != 200 ]; then
  echo "✅ Hecho: la clave nueva funciona y la vieja ya no (responde $VJ)."
else
  echo "❌ Algo no cuadra (nueva: $NV, vieja: $VJ). Vuelvo a como estaba."
  cat "$ENV.antes-rotar-$FECHA" > "$ENV"
  cat "$YAML.antes-rotar-$FECHA" > "$YAML"
  docker restart uni-api >/dev/null 2>&1 || true
  exit 1
fi

printf '¿Vas a volver a usar OpenHands y quieres ver la clave nueva para pegarla allí? [s/N] '
{ read -r R </dev/tty; } 2>/dev/null || R=n
case "$R" in s|S|si|sí) echo; echo "$NUEVA"; echo; echo "Pégala en OpenHands y borra esta pantalla (clear).";; *) echo "Vale, no la enseño. Está en $ENV (UNI_API_KEY).";; esac
