#!/bin/sh
# Instala o actualiza el chat con FreeLLMAPI en la LXC 118.
#   curl -fsSL https://raw.githubusercontent.com/cacharrearconjuan/radar-scene/main/chat/instalar.sh -o /root/instalar-chat-ia.sh && sh /root/instalar-chat-ia.sh
set -eu
RAW=https://raw.githubusercontent.com/cacharrearconjuan/radar-scene/main/chat
DIR=/opt/chat-ia
mkdir -p "$DIR/datos"
cd "$DIR"
echo "· Descargando el chat…"
curl -fsSL "$RAW/chat_ia.py" -o chat_ia.py
curl -fsSL "$RAW/docker-compose.yml" -o docker-compose.yml
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
YAML=/opt/super-ia/uniapi/api.yaml
[ -f "$YAML" ] || YAML=/dev/null
if [ "${1:-}" != "--solo-actualizar" ] || [ ! -f datos/config.env ]; then
  docker run --rm -it --network host \
    -v "$DIR/chat_ia.py:/app/chat_ia.py:ro" -v "$DIR/datos:/data" -v "$YAML:/uniapi/api.yaml:ro" \
    python:3.13-alpine python /app/chat_ia.py --configurar </dev/tty
fi
$DC up -d --force-recreate
sleep 4
echo
docker logs --tail 5 chat-ia
echo
echo "✅ Listo. Prueba en el grupo: /ia qué es kstuff"
echo "   Ver registro:  docker logs -f chat-ia      Actualizar:  sh /root/instalar-chat-ia.sh --solo-actualizar"
