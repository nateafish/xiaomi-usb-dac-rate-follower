#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
    echo "usage: $0 ADB_SERIAL MODULE_ZIP NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
SERIAL=$1
ARCHIVE=$2
OUTPUT=$3
ADB_BIN=${ADB:-adb}

die() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

[[ -n "$SERIAL" && -r "$ARCHIVE" && -f "$ARCHIVE" && -n "$OUTPUT" ]] \
    || die "a device serial, readable module ZIP and new output directory are required"
[[ ! -e "$OUTPUT" && ! -L "$OUTPUT" ]] || die "output already exists: $OUTPUT"
cmp -s "$ROOT_DIR/module/module.prop" <(unzip -p "$ARCHIVE" module.prop) \
    || die "use the checkout corresponding to the module ZIP"

source "$ROOT_DIR/targets/android-17/target.conf"
AUDIO_PATHS=("$POLICY_PATH" "$COMPONENTS_PATH" "$POLICY_IMPL_PATH"
    "$FLINGER_PATH" "$USB_PATH" "$CORE_HAL_PATH")

adb_run() {
    "$ADB_BIN" -s "$SERIAL" "$@"
}

snapshot() {
    adb_run shell -T sh -s -- "${AUDIO_PATHS[@]}" <<'DEVICE'
set -eu

fail() {
    echo "Error: $*" >&2
    exit 1
}

[ "$(id -u)" = 0 ] || fail "enable ADB root on the phone first"
[ "$(getprop ro.product.device)" = nezha ] &&
    [ "$(getprop ro.build.version.sdk)" = 37 ] &&
    [ "$(getprop ro.soc.model)" = SM8850 ] &&
    [ "$(getprop ro.board.platform)" = canoe ] || fail "expected Nezha / SDK 37 / SM8850 / canoe"
case "$(getprop ro.build.version.incremental)" in
    OS4.0.*) ;;
    *) fail "expected HyperOS 4.0" ;;
esac
for directory in /data/adb/modules /data/adb/modules_update; do
    module=$directory/xiaomi-usb-dac-rate-follower
    [ ! -e "$module" ] && [ ! -L "$module" ] \
        || fail "remove the existing or pending rate-follower module and boot stock first"
done

server_pid=$(pidof audioserver) || fail "audioserver is not running"
hal_pid=$(pidof audiohalservice.qti) || fail "Qualcomm audio HAL is not running"
for process in "$server_pid" "$hal_pid"; do
    case "$process" in
        ''|*[!0-9]*) fail "expected one PID per audio service" ;;
    esac
done

for path do
    [ -f "$path" ] && [ "$(readlink -f "$path")" = "$path" ] \
        || fail "unexpected source path: $path"
    partition=${path#/}
    partition=${partition%%/*}
    inode=$(stat -Lc '%d:%i' "$path")
    for process in self 1 "$server_pid" "$hal_pid"; do
        awk -v path="$path" -v partition="$partition" '
            $5 == "/" || $5 == path || index(path, $5 "/") == 1 {
                if (length($5) < longest) next
                if (length($5) > longest) {
                    longest = length($5)
                    matches = 0
                }
                matches++
                for (field = 7; field <= NF && $field != "-"; field++) {}
                stock = ($4 == "/" && $6 ~ /(^|,)ro(,|$)/ &&
                    ($(field + 1) == "erofs" || $(field + 1) == "ext4") &&
                    $(field + 2) ~ /^\/dev\/block\// &&
                    ($5 == "/" partition || ($5 == "/" && partition == "system")))
            }
            END {exit !(matches == 1 && stock)}
        ' "/proc/$process/mountinfo" || fail "non-stock mount for $path in PID $process"
        [ "$(stat -Lc '%d:%i' "/proc/$process/root$path")" = "$inode" ] \
            || fail "different file visible to PID $process: $path"
    done
done

for property in ro.product.device ro.build.version.sdk ro.soc.model ro.board.platform \
        ro.build.version.incremental ro.system.build.version.incremental \
        ro.vendor.build.version.incremental ro.build.fingerprint; do
    printf '%s=%s\n' "$property" "$(getprop "$property")"
done
printf 'boot_id=%s\naudioserver_pid=%s\naudiohal_pid=%s\n' \
    "$(cat /proc/sys/kernel/random/boot_id)" "$server_pid" "$hal_pid"
sha256sum "$@"
DEVICE
}

mkdir -p "$(dirname "$OUTPUT")"
mkdir "$OUTPUT"
printf 'Evidence directory: %s\n' "$OUTPUT"
snapshot > "$OUTPUT/device-before.txt"
for path in "${AUDIO_PATHS[@]}"; do
    mkdir -p "$OUTPUT/audio${path%/*}"
    adb_run pull "$path" "$OUTPUT/audio$path"
done
snapshot > "$OUTPUT/device-after.txt"
cmp -s "$OUTPUT/device-before.txt" "$OUTPUT/device-after.txt" \
    || die "device, services or source libraries changed during capture"
sed -n 's/^\([0-9a-f]\{64\}\)  \//\1  /p' \
    "$OUTPUT/device-before.txt" > "$OUTPUT/SHA256SUMS"
[[ $(wc -l < "$OUTPUT/SHA256SUMS") -eq ${#AUDIO_PATHS[@]} ]] \
    || die "missing original library hashes"
(cd "$OUTPUT/audio" && sha256sum -c ../SHA256SUMS)

sha256sum "$ARCHIVE" > "$OUTPUT/module.sha256"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror \
    "$ROOT_DIR/tools/elfpatcher/main.cpp" -o "$OUTPUT/elfpatcher-host"
bash "$ROOT_DIR/scripts/validate_offline_target.sh" 17 "$OUTPUT/audio" "$ARCHIVE" \
    "$OUTPUT/elfpatcher-host" nezha-sm8850-canoe.conf 2>&1 | tee "$OUTPUT/validation.log"
sha256sum -c "$OUTPUT/module.sha256"
echo "Offline compatibility verified; nothing was installed or restarted."
