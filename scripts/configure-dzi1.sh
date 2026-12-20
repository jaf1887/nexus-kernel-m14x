#!/usr/bin/env bash
# DZI1 r2 recipe from jaf1887/ReCoreUI-Nexus-M14-5G@88b5cbae.
# This prepares build sources only. No device operations.
set -euo pipefail
source_pin=906601a25962356b037817ed5deaa483b44b9233
manager_pin=dca70aefe5dc9e3abc09f2998ac643ffc83fd60f
test "$(git -C kernel-src rev-parse HEAD)" = "$source_pin"
git -C kernel-src diff --quiet HEAD
git clone --filter=blob:none --no-checkout https://github.com/Baka-SU/BakaSU.git bakasu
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
echo dzi1-35307 > work/reports/optimization-profile.txt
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
cp out/.config work/reports/resolved-nexus.config
python3 -B scripts/dzi1.py out/.config
# The standalone driver target does not depend on SELinux header generation.
# avc.o owns that prerequisite in the pinned security/selinux/Makefile.
build security/selinux/avc.o
test -s out/security/selinux/flask.h
test -s out/security/selinux/av_permissions.h
# Catch mismatched interfaces before spending a full Image build.
build -j"$(nproc)" drivers/kernelsu/supercall/dispatch.o
