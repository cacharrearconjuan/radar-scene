#!/bin/sh
# Cambia la clave de la pasarela super-ia que usaba OpenHands (UNI_API_KEY).
# No toca la clave de GitHub/radar (GH_ACTIONS_KEY) ni la de administrador.
# Vale para api.yaml con la clave escrita o con ${UNI_API_KEY} (sale de .env).
# Uso (consola de la LXC 118):  sh /root/rotar-clave-openhands.sh
set -eu
umask 077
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
if grep -qF -- "$VIEJA" "$YAML"; then MODO=escrita
elif grep -qF -- '${UNI_API_KEY}' "$YAML"; then MODO=env
else echo "❌ api.yaml no usa la clave de OpenHands ni \${UNI_API_KEY}: no sigo (pásame la salida)"; exit 1; fi

if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
codigo() { printf 'header = "Authorization: Bearer %s"\n' "$1" | curl -s -o /dev/null -w '%{http_code}' -m 10 -K - "$URL" || echo 000; }
recrear() { (cd "$DIR" && $DC up -d --no-deps uni-api >/dev/null 2>&1) || docker restart uni-api >/dev/null 2>&1 || true; }
if [ "$MODO" = env ]; then
  (cd "$DIR" && $DC config --services 2>/dev/null | grep -qx uni-api) || {
    echo "❌ docker compose no encuentra el servicio uni-api en $DIR: no sigo (pásame la salida de: cd $DIR && ls; $DC config --services)"; exit 1; }
fi
limpia() { sed -n "s/^$1=//p" "$ENV" | tr -d '"'"'"' \r' | head -n1; }
ADMIN=$(limpia UNI_ADMIN_KEY); GH=$(limpia GH_ACTIONS_KEY)
[ "$(codigo "$VIEJA")" = 200 ] || echo "⚠️  La clave vieja ya no respondía bien antes del cambio (sigo igualmente)"
ANT_ADMIN=$( [ -n "$ADMIN" ] && codigo "$ADMIN" || echo -); ANT_GH=$( [ -n "$GH" ] && codigo "$GH" || echo -)
echo "· Antes: admin $ANT_ADMIN · GitHub/radar $ANT_GH"

NUEVA=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')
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
if [ "$MODO" = escrita ]; then
  cambia "$YAML"
  [ -f "$YAML.nuevo" ] && cambia "$YAML.nuevo"
fi
echo "· Clave cambiada en .env$([ "$MODO" = escrita ] && echo ' y api.yaml'). Copias: *.antes-rotar-$FECHA"

if [ "$MODO" = env ]; then
  echo "· Vuelvo a crear uni-api para que lea la clave nueva…"
  recrear
fi
echo "· Compruebo…"
i=0; NV=000; VJ=000
while [ $i -lt 12 ]; do
  sleep 5; i=$((i+1))
  NV=$(codigo "$NUEVA"); VJ=$(codigo "$VIEJA")
  DES_ADMIN=$( [ -n "$ADMIN" ] && codigo "$ADMIN" || echo -); DES_GH=$( [ -n "$GH" ] && codigo "$GH" || echo -)
  [ "$NV" = 200 ] && [ "$VJ" != 200 ] && [ "$DES_ADMIN" = "$ANT_ADMIN" ] && [ "$DES_GH" = "$ANT_GH" ] && break
  [ "$MODO" = escrita ] && [ $i -eq 6 ] && { echo "· No ha recargado sola: reinicio uni-api"; docker restart uni-api >/dev/null 2>&1 || true; }
done

if [ "$NV" = 200 ] && [ "$VJ" != 200 ] && [ "$DES_ADMIN" = "$ANT_ADMIN" ] && [ "$DES_GH" = "$ANT_GH" ]; then
  echo "✅ Hecho: la clave nueva funciona y la vieja ya no (responde $VJ)."
  echo "✅ Las otras siguen igual: admin $DES_ADMIN · GitHub/radar $DES_GH"
else
  echo "❌ Algo no cuadra (nueva: $NV, vieja: $VJ, admin: $ANT_ADMIN→$DES_ADMIN, GitHub: $ANT_GH→$DES_GH). Vuelvo a como estaba."
  cat "$ENV.antes-rotar-$FECHA" > "$ENV"
  cat "$YAML.antes-rotar-$FECHA" > "$YAML"
  recrear
  exit 1
fi

printf '¿Vas a volver a usar OpenHands y quieres ver la clave nueva para pegarla allí? [s/N] '
{ read -r R </dev/tty; } 2>/dev/null || R=n
case "$R" in s|S|si|sí) echo; echo "$NUEVA"; echo; echo "Pégala en OpenHands y borra esta pantalla (clear).";; *) echo "Vale, no la enseño. Está en $ENV (UNI_API_KEY).";; esac
echo "ℹ️  Cuando verifiques que todo funciona bien, borra las copias con la clave antigua: rm -f \"$ENV.antes-rotar-$FECHA\" \"$YAML.antes-rotar-$FECHA\""
