#!/bin/sh
# Empaqueta el código. El entorno Python se instala fuera del montaje de solo lectura.
set -eu
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
app="$stage/ZeraiME.AppDir"
mkdir -p "$app/scripts" dist
cp -R model services utils view view_qt resources docker "$app/"
cp VERSION requirements.txt main_qt.py zeraime*.ico "$app/"
cp scripts/install_linux.sh "$app/scripts/"
cp docs/identidad/zeraime-morado.png "$app/zeraime.png"
cat > "$app/zeraime.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=ZeraiME
Exec=AppRun
Icon=zeraime
Categories=Development;
Terminal=true
EOF
cat > "$app/AppRun" <<'EOF'
#!/bin/sh
set -eu
cd "$APPDIR"
hash=$(sha256sum requirements.txt | cut -c1-16)
export ZERAI_VENV="${XDG_DATA_HOME:-$HOME/.local/share}/ZeraiME/venv-$hash"
if [ ! -f "$ZERAI_VENV/.ready" ]; then
    sh scripts/install_linux.sh
    touch "$ZERAI_VENV/.ready"
fi
exec "$ZERAI_VENV/bin/python" main_qt.py "$@"
EOF
chmod +x "$app/AppRun"
curl -fsSL https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage -o "$stage/tool"
echo "e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03  $stage/tool" | sha256sum -c -
chmod +x "$stage/tool"
ARCH=x86_64 "$stage/tool" --appimage-extract-and-run "$app" dist/ZeraiME-x86_64.AppImage
