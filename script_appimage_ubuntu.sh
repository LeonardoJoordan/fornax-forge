#!/bin/bash
# Compila o AppImage dentro de um Ubuntu 22.04, para abrir também em Linux mais
# antigos que o deste computador (Linux Mint 21 e Ubuntu 22.04 em diante).
# Usa o último commit: mudanças ainda não gravadas no Git não entram.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

IMAGE="fornax-build:22.04"
OLDEST_GLIBC="GLIBC_2.35"
WORK="$PWD/build/ubuntu-2204"
RUNTIME="${FORNAX_APPIMAGE_RUNTIME:-$PWD/build/appimage-tools/runtime-x86_64}"
[[ -x ./appimagetool && -f "$RUNTIME" ]] || { echo "Faltam appimagetool ou $RUNTIME (ver docs/RELEASE.md)." >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || echo "⚠️  Há mudanças fora do Git: elas não entram neste pacote."

echo "🐧 Preparando o Ubuntu 22.04..."
tar -c scripts/ubuntu-2204.Dockerfile requirements/linux-py313-build.lock \
    | docker build -q -t "$IMAGE" -f scripts/ubuntu-2204.Dockerfile -

rm -rf "$WORK"
mkdir -p "$WORK"
git clone -q --no-hardlinks . "$WORK/src"
mkdir -p "$WORK/src/build/appimage-tools"
cp appimagetool "$WORK/src/"
cp "$RUNTIME" "$WORK/src/build/appimage-tools/runtime-x86_64"

# Sem rede: tudo o que a compilação usa já está na imagem, conferido por hash.
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$WORK/src:/src" -w /src \
    -e HOME=/tmp/casa -e APPIMAGE_EXTRACT_AND_RUN=1 -e QT_QPA_PLATFORM=offscreen \
    -e FORNAX_BUILD_JOBS="${FORNAX_BUILD_JOBS:-$(( ($(nproc) + 1) / 2 ))}" \
    -e FORNAX_APPIMAGE_RUNTIME=/src/build/appimage-tools/runtime-x86_64 \
    -e OLDEST_GLIBC="$OLDEST_GLIBC" "$IMAGE" bash -euo pipefail -c '
        mkdir -p "$HOME"
        /opt/venv/bin/python script_nuitka.py
        needed=$(find build/main.dist -type f \( -name "*.so*" -o -name FORNAX_Forge \) -exec objdump -T {} + \
                 | grep -o "GLIBC_2\.[0-9]*" | sort -Vu | tail -1)
        echo "🔎 Linux mais antigo aceito: $needed (limite: $OLDEST_GLIBC)"
        [[ "$(printf "%s\n" "$needed" "$OLDEST_GLIBC" | sort -V | tail -1)" == "$OLDEST_GLIBC" ]] \
            || { echo "O pacote passou a exigir um Linux mais novo que o combinado." >&2; exit 1; }
        bash script_appimage.sh'

cp "$WORK/src/FORNAX_Forge.AppImage" FORNAX_Forge.AppImage
echo "✅ FORNAX_Forge.AppImage copiado para a raiz. Inventário em $WORK/src/build/release-inventory."
