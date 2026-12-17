#!/bin/sh
# Installs (or updates) JustDashboards (the app "GoUp Converter" before 0.3.8) on a Mac:
#   curl -fsSL https://raw.githubusercontent.com/G-JustGoUp/GoUp-Converter/main/install-mac.sh | sh
# Downloads the newest release for this Mac (Apple silicon or Intel) into Applications.
# Downloaded with curl, the app isn't marked as coming from a browser, so macOS opens
# it without the "could not verify" message.
set -e
case "$(uname -m)" in arm64) f=mac-arm64 ;; *) f=mac-intel ;; esac
url=$(curl -fsSL https://api.github.com/repos/G-JustGoUp/GoUp-Converter/releases/latest \
      | grep -o "https://github.com/G-JustGoUp/GoUp-Converter/releases/download/[^\"]*-$f.zip" | head -1)
[ -n "$url" ] || { echo "Could not find the download. Get it from https://github.com/G-JustGoUp/GoUp-Converter/releases"; exit 1; }
dest="${GOUP_DEST:-/Applications}"
[ -w "$dest" ] || dest="$HOME/Applications"
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo "Downloading $(basename "$url")..."
curl -fL --progress-bar "$url" -o "$tmp/goup.zip"
ditto -x -k "$tmp/goup.zip" "$tmp"
# the app is "JustDashboards" from 0.3.8, "GoUp Converter" before
app=""
for name in "JustDashboards" "GoUp Converter"; do
  [ -d "$tmp/$name.app" ] && { app="$name.app"; break; }
done
[ -n "$app" ] || { echo "The download has no app in it."; exit 1; }
rm -rf "$dest/$app"
ditto "$tmp/$app" "$dest/$app"
[ "$app" = "GoUp Converter.app" ] || rm -rf "$dest/GoUp Converter.app"     # the copy under the old name
echo "Installed: $dest/$app"
[ -n "$GOUP_NO_OPEN" ] || open "$dest/$app"
