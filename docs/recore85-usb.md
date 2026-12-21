# ReCore 8.5 USB comparison

**Do not flash r3 on this ROM.** The DZI1 bootloader alone cannot establish stock partition identity.

Connect one authorized USB device. Use the original ReCore 8.5 boot image and the unmodified Build 15 artifact archive.

```sh
python -B scripts/check_recore85.py /path/to/boot.img /path/to/build15.zip
```

Exit 1 indicates incomplete evidence or a mismatch. Exit 2 means the comparison ran and flashing remains blocked. No exit code authorizes installation. The script reads selected properties, kernel release, SELinux mode, configuration and loaded module names in memory. It writes nothing to the phone and emits only summary fields. Keep local reports private.

## Interpreting differences

The reference boot kernel is 5.15.189-android13-8. The 5.15.180 version in vendor module metadata describes a different build. Matching module names cannot verify the loaded objects or their symbol versions.

In Samsung source 906601a25962, drivers/net/wireless/scsc/netif.c selects the AP interface name. The USB notification Makefile links dock_notify and usb_notify into usb_notify_layer and builds usb_notifier separately. Both configurations select these three drivers as modules. Replacing the kernel alone does not replace those module binaries. Preserve swlan0 and lockscreen USB restrictions when evaluating replacement modules.

Build 15 also lacks BLOCK_LEGACY_AUTOLOAD from the reference. Review that built-in change separately. Keep Samsung security features, SELinux, encryption and thermal controls intact. Do not relax stock installer checks.

Before considering a separate port package, establish the installed boot, init_boot, vendor_boot and dtbo contents from trusted backups, verify driver compatibility, encryption and bootloader status, and resolve manager signing compatibility. Physical boot and functional tests remain necessary.
