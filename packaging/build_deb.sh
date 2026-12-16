#!/usr/bin/env bash
# Construit le paquet .deb autonome de Venom (Ubuntu x86_64).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="$(uv run python -c 'import venom; print(venom.__version__)')"
ARCH="$(dpkg --print-architecture)"
BUILD="$ROOT/build/deb"
STAGE="$BUILD/venom-assistant_${VERSION}_${ARCH}"
DIST="$ROOT/dist"

echo "==> Dépendances de build"
uv sync --extra desktop --extra voice --extra wake --extra server --extra packaging

echo "==> Bundle PyInstaller"
uv run pyinstaller --noconfirm --clean packaging/venom.spec

if [ ! -x "$DIST/venom/venom-app" ]; then
  echo "Bundle introuvable : $DIST/venom/venom-app" >&2
  exit 1
fi

echo "==> Arborescence du paquet"
rm -rf "$STAGE"
mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/opt/venom" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/scalable/apps"

cp -a "$DIST/venom/." "$STAGE/opt/venom/"
install -m 0644 packaging/venom.svg "$STAGE/usr/share/icons/hicolor/scalable/apps/venom.svg"
install -m 0644 packaging/venom.desktop "$STAGE/usr/share/applications/venom.desktop"
install -m 0644 packaging/venom-setup.desktop \
  "$STAGE/usr/share/applications/venom-setup.desktop"

cat > "$STAGE/usr/bin/venom-app" <<'EOF'
#!/bin/sh
exec /opt/venom/venom-app "$@"
EOF
cat > "$STAGE/usr/bin/venom" <<'EOF'
#!/bin/sh
exec /opt/venom/venom-app --cli "$@"
EOF
cat > "$STAGE/usr/bin/venom-setup" <<'EOF'
#!/bin/sh
exec /opt/venom/venom-app --cli setup "$@"
EOF
chmod 0755 "$STAGE/usr/bin/venom-app" "$STAGE/usr/bin/venom" "$STAGE/usr/bin/venom-setup"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: venom-assistant
Version: ${VERSION}
Architecture: ${ARCH}
Maintainer: Carlos Assemou <assemou007@users.noreply.github.com>
Installed-Size: $(du -sk "$STAGE/opt" | cut -f1)
Section: sound
Priority: optional
Homepage: https://github.com/Assemou007/venom
Depends: libc6, libstdc++6, libgcc-s1, libgl1, libegl1, libxkbcommon0, libxkbcommon-x11-0, libdbus-1-3, libfontconfig1, libfreetype6, libglib2.0-0, libx11-6, libx11-xcb1, libxcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libasound2t64 | libasound2, libportaudio2, alsa-utils, ca-certificates
Recommends: pipewire-bin | pulseaudio-utils, fonts-dejavu-core, xdg-utils
Description: Venom — assistant personnel vocal local-first
 Assistant vocal en français, mot de réveil « Hey Venom », conversation
 continue, interface circulaire native Qt et feuille de route.
 Recherche de fichiers, dossiers XDG et lancement d'applications.
 Le modèle peut être local (Ollama) ou en ligne ; la voix reste locale.
EOF

mkdir -p "$STAGE/usr/share/doc/venom-assistant"
cp LICENSE "$STAGE/usr/share/doc/venom-assistant/copyright"
cat > "$STAGE/usr/share/doc/venom-assistant/changelog" <<EOF
venom-assistant (${VERSION}) stable; urgency=medium

  * Application desktop Qt native : fenêtre, HUD, tray, autostart.
  * Assistant de configuration « venom setup » et clés API au trousseau.
  * Fournisseur LLM local Ollama ou en ligne compatible OpenAI.
  * Conversation continue après le réveil, veille sur « mets-toi en veille ».
  * Interface 100 % vocale, panneau droit à onglets README modifiable et
    feuille de route rechargée à chaud.
  * Whisper base-fr et Piper préchargés, synthèse phrase par phrase.
  * Recherche de fichiers par nom, dossiers XDG et lancement d'applications
    sans shell ; exécutables et scripts refusés à l'ouverture.
  * Guide clés API : ChatGPT Plus et Claude Pro ne fournissent pas d'API.
  * Réveil Vosk : locale numérique C (JSON Vosk sous Qt en français).
  * Groq : modèle gpt-oss-20b par défaut et repli sans outils.

 -- Carlos Assemou <assemou007@users.noreply.github.com>  $(date -R)
EOF
gzip -9n "$STAGE/usr/share/doc/venom-assistant/changelog"

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi
echo "Venom installé. Lance « venom setup » pour configurer le modèle, la voix et le réveil."
exit 0
EOF

cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/postrm"

echo "==> Construction du .deb"
mkdir -p "$DIST"
DEB="$DIST/venom-assistant_${VERSION}_${ARCH}.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$DEB" >/dev/null
dpkg-deb --info "$DEB"
echo "Paquet prêt : $DEB"
