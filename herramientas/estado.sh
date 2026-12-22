#!/bin/sh
# Trae o guarda un fichero JSON en una rama huérfana de un único commit usando cabecera HTTP efímera.
# Uso: sh herramientas/estado.sh {traer|guardar} <rama> <carpeta> <fichero.json>
set -eu

ACCION=${1:-}
RAMA=${2:-}
CARPETA=${3:-}
FICHERO=${4:-}

[ -n "$ACCION" ] && [ -n "$RAMA" ] && [ -n "$CARPETA" ] && [ -n "$FICHERO" ] || {
  echo "::error::Uso: estado.sh {traer|guardar} <rama> <carpeta> <fichero.json>"
  exit 1
}
[ -n "${GH_TOKEN:-}" ] || { echo "::error::Falta GH_TOKEN"; exit 1; }
[ -n "${GITHUB_REPOSITORY:-}" ] || { echo "::error::Falta GITHUB_REPOSITORY"; exit 1; }

REPO_URL="https://github.com/${GITHUB_REPOSITORY}.git"
AUTH=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 | tr -d '\n')

git_auth() {
  git -c http.https://github.com/.extraheader= \
      -c "http.https://github.com/.extraheader=AUTHORIZATION: basic ${AUTH}" "$@"
}

case "$ACCION" in
  traer)
    rc=1
    for i in 1 2 3; do
      rc=0
      git_auth ls-remote --exit-code --heads "$REPO_URL" "$RAMA" >/dev/null 2>&1 || rc=$?
      if [ "$rc" = 0 ] || [ "$rc" = 2 ]; then break; fi
      sleep 5
    done
    rm -rf "$CARPETA"
    mkdir -p "$CARPETA"
    git -C "$CARPETA" init -q -b "$RAMA"
    git -C "$CARPETA" remote add origin "$REPO_URL"
    if [ "$rc" = 2 ]; then
      echo "No hay rama «$RAMA»: se empieza de cero"
      exit 0
    elif [ "$rc" != 0 ]; then
      echo "::error::No se pudo consultar la rama «$RAMA» (código $rc). No sigo para no perder el estado."
      exit 1
    fi
    ok=0
    for i in 1 2 3; do
      if git_auth -C "$CARPETA" fetch -q --depth=1 origin "$RAMA"; then ok=1; break; fi
      sleep 5
    done
    if [ "$ok" != 1 ]; then
      echo "::error::No se pudo descargar la rama «$RAMA»."
      exit 1
    fi
    git -C "$CARPETA" checkout -q -B "$RAMA" FETCH_HEAD
    ;;

  guardar)
    if [ ! -d "$CARPETA" ]; then
      echo "No existe la carpeta «$CARPETA»; no hay nada que guardar."
      exit 0
    fi
    RUTA="$CARPETA/$FICHERO"
    if [ ! -f "$RUTA" ]; then
      echo "No existe «$RUTA»; no hay nada que guardar."
      exit 0
    fi
    python3 -c 'import json, sys; json.load(open(sys.argv[1], encoding="utf-8"))' "$RUTA" || {
      echo "::error::$RUTA no es un JSON válido; no subo para no corromper la rama «$RAMA»."
      exit 1
    }
    git -C "$CARPETA" config user.name "radar-bot"
    git -C "$CARPETA" config user.email "radar-bot@users.noreply.github.com"
    git -C "$CARPETA" add "$FICHERO"
    if git -C "$CARPETA" rev-parse -q --verify HEAD >/dev/null 2>&1; then
      if git -C "$CARPETA" diff --cached --quiet; then
        echo "Sin cambios en «$RUTA»."
        exit 0
      fi
      git -C "$CARPETA" commit -q --amend -m "estado"
    else
      git -C "$CARPETA" commit -q -m "estado"
    fi
    for i in 1 2 3 4 5; do
      if git_auth -C "$CARPETA" push -q -f "$REPO_URL" "$RAMA"; then
        exit 0
      fi
      echo "push a «$RAMA» falló (intento $i); reintento"
      sleep $((i * 5))
    done
    echo "::error::No se pudo guardar el estado en la rama «$RAMA»"
    exit 1
    ;;

  *)
    echo "::error::Acción no válida: $ACCION (usa traer o guardar)"
    exit 1
    ;;
esac
