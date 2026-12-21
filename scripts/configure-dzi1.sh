#!/usr/bin/env bash
# DZI1 r2 recipe from jaf1887/ReCoreUI-Nexus-M14-5G@88b5cbae.
# This prepares build sources only. No device operations.
set -euo pipefail
source_pin=906601a25962356b037817ed5deaa483b44b9233
manager_pin=dca70aefe5dc9e3abc09f2998ac643ffc83fd60f
test "$(git -C kernel-src rev-parse HEAD)" = "$source_pin"
git -C kernel-src diff --quiet HEAD
# The original lightweight tag is no longer advertised upstream. Restore its
# archived target in this disposable checkout, never on the manager commit.
rc3=239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb
git init -q bakasu
git -C bakasu remote add origin https://github.com/Baka-SU/BakaSU.git
git -C bakasu fetch --no-tags --filter=blob:none origin "$manager_pin"
test "$(git -C bakasu rev-parse FETCH_HEAD)" = "$manager_pin"
git -C bakasu merge-base --is-ancestor "$rc3" "$manager_pin"
test "$(git -C bakasu rev-list --count "$manager_pin")" = 4607
git -C bakasu tag v4.2.0-rc3 "$rc3"
test "$(git -C bakasu describe --tags --abbrev=0 "$manager_pin")" = v4.2.0-rc3
git -C bakasu checkout --detach "$manager_pin"
test "$(git -C bakasu rev-parse HEAD)" = "$manager_pin"
test "$(git -C bakasu rev-parse --is-shallow-repository)" = false
git -C bakasu diff --quiet HEAD
ln -s ../../bakasu/kernel kernel-src/drivers/kernelsu
test "$(realpath kernel-src/drivers/kernelsu)" = "$PWD/bakasu/kernel"
sed -i '/^endmenu/i source "drivers/kernelsu/Kconfig"' kernel-src/drivers/Kconfig
printf '\nobj-$(CONFIG_KSU) += kernelsu/\n' >> kernel-src/drivers/Makefile
diff_sha=$(git -C kernel-src diff --no-color --abbrev=9 HEAD -- drivers/Kconfig drivers/Makefile | sha256sum | cut -d' ' -f1)
test "$diff_sha" = d01a8a2700ef07bae4631cff3a77d9f6a38a0a0064bc5581ea8c3afcee8be904
mkdir -p out work/reports
printf 'source_commit=%s\nbakasu_commit=%s\nintegration_diff=%s\n' \
  "$source_pin" "$manager_pin" "$diff_sha" > work/reports/dzi1-inputs.txt
profile=${1:-dzi1-35307}
printf '%s\n' "$profile" > work/reports/optimization-profile.txt
clang --version | head -n 1 > work/reports/compiler.txt
build() { make -C kernel-src O="$PWD/out" ARCH=arm64 LLVM=1 "$@"; }
build m14x_defconfig
kernel-src/scripts/config --file out/.config \
  --disable LOCALVERSION_AUTO --set-str LOCALVERSION '@jaf1887' \
  --enable KSU --enable KSU_TRACEPOINT_HOOK --disable KSU_SUSFS \
  --disable KSU_DISABLE_POLICY --disable KSU_DEBUG --disable KSU_MULTI_MANAGER_SUPPORT \
  --set-str KSU_FULL_NAME_FORMAT '%TAG_NAME%-%COMMIT_SHA%@%REPO_NAME%' \
  --enable SECURITY_SELINUX
build olddefconfig
python3 -B scripts/dzi1.py out/.config
case "$profile" in
  dzi1-35307) ;;
  recore85-lz4|recore85-zstd|recore85-lz4-nexus)
    if [[ "$profile" == recore85-lz4-nexus ]]; then
      # Only this profile targets the ReCore OTG workaround.
      driver=drivers/usb/host/xhci-exynos.c
      test "$(git -C kernel-src hash-object --no-filters "$driver")" = 24a9c8cf64d99abdff398fb2ea0f06a564439852
      git -C kernel-src apply --check "$PWD/patches/m14x-xhci-otg.patch"
      git -C kernel-src apply "$PWD/patches/m14x-xhci-otg.patch"
      test "$(git -C kernel-src hash-object --no-filters "$driver")" = 49372d186cbbd145e65bc157ec7cf694e4474ed7
      python3 -B scripts/nexus_pair.py | tee work/reports/nexus-certificate.txt
      test "$(git -C bakasu diff --name-only HEAD)" = kernel/manager/manager_sign.h
    fi
    cp out/.config work/reports/baseline-nexus.config
    git -C kernel-src apply --check "$PWD/patches/scheduler-stable.patch" "$PWD/patches/samsung-debug-stack.patch"
    git -C kernel-src apply "$PWD/patches/scheduler-stable.patch" "$PWD/patches/samsung-debug-stack.patch"
    python3 -B scripts/recore_profile.py kernel-src out "$profile"
    python3 kernel-src/scripts/diffconfig work/reports/baseline-nexus.config out/.config > work/reports/optimization-config-diff.txt
    ;;
  *) exit 3 ;;
esac
cp out/.config work/reports/resolved-nexus.config
# The standalone driver target does not depend on SELinux header generation.
# avc.o owns that prerequisite in the pinned security/selinux/Makefile.
build security/selinux/avc.o
test -s out/security/selinux/flask.h
test -s out/security/selinux/av_permissions.h
# Catch mismatched interfaces before spending a full Image build.
build -j"$(nproc)" drivers/kernelsu/supercall/dispatch.o
