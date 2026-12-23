#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
cache="/var/tmp/cube-f411-$UID"
mkdir -p -m 700 "$cache"
[[ -O "$cache" && ! -L "$cache" ]] || exit 1
export ARDUINO_DIRECTORIES_DATA="$cache/data"
export ARDUINO_DIRECTORIES_DOWNLOADS="$cache/downloads"
export ARDUINO_DIRECTORIES_USER="$cache/user"
export ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS=https://github.com/stm32duino/BoardManagerFiles/raw/main/package_stmicroelectronics_index.json
export XDG_CACHE_HOME="$cache/build-cache"
cli="$cache/arduino-cli"
if [[ ! -x "$cli" ]]; then
    curl -fsSL https://downloads.arduino.cc/arduino-cli/arduino-cli_1.5.1_Linux_64bit.tar.gz -o "$cache/cli.tar.gz"
    echo "28a8e119c498a25607821c36cb2dc49e8463941b261a0d99091baa7bc692dd2b  $cache/cli.tar.gz" | sha256sum -c -
    tar -xzf "$cache/cli.tar.gz" -C "$cache" arduino-cli
fi
if [[ ! -e "$cache/data/packages/STMicroelectronics/hardware/stm32/3.1.0/boards.txt" ]]; then
    "$cli" core update-index
    "$cli" core install STMicroelectronics:stm32@3.1.0
fi
if [[ ${1:-} == --setup ]]; then exit 0; fi
target=STMicroelectronics:stm32:GenF4:pnum=GENERIC_F411CEUX,usb=CDCgen,xusb=FS
"$cli" compile -j 6 -b "$target" --output-dir "$cache/out" CubeIMU
cp "$cache/out/CubeIMU.ino.bin" CubeIMU.bin
sha256sum CubeIMU.bin > CubeIMU.sha256
cat CubeIMU.sha256
