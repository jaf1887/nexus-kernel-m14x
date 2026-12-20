#!/system/bin/sh
# Use with adb shell sh < scripts/observe-m14x.sh. Reads only public counters.
set -eu
device=$(getprop ro.product.vendor.device)
model=$(getprop ro.product.vendor.model)
[ "$device" = m14x ] && [ "$model" = SM-M146B ] || {
    echo "Expected SM-M146B m14x" >&2
    exit 2
}
printf 'kernel=%s\n' "$(uname -r)"
printf 'selinux=%s\n' "$(getenforce)"
printf 'encryption=%s\n' "$(getprop ro.crypto.state)"
for path in /proc/uptime /proc/pressure/cpu /proc/pressure/io /proc/pressure/memory \
    /sys/kernel/mm/lru_gen/enabled /sys/module/workqueue/parameters/power_efficient \
    /sys/module/damon_reclaim/parameters/enabled /sys/block/zram0/comp_algorithm \
    /sys/block/zram0/mm_stat /sys/block/zram0/bd_stat \
    /sys/block/sd?/queue/scheduler /sys/block/sd?/queue/read_ahead_kb /sys/block/sd?/queue/wbt_lat_usec \
    /sys/class/power_supply/battery/temp /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/charge_counter /sys/class/power_supply/battery/status \
    /sys/devices/system/cpu/cpufreq/policy*/scaling_governor /sys/devices/system/cpu/cpufreq/policy*/stats/time_in_state \
    /sys/devices/system/cpu/cpu*/cpuidle/state*/name /sys/devices/system/cpu/cpu*/cpuidle/state*/time /sys/devices/system/cpu/cpu*/cpuidle/state*/usage \
    /sys/class/thermal/thermal_zone*/type /sys/class/thermal/thermal_zone*/temp /sys/power/suspend_stats/success /sys/power/suspend_stats/fail \
    /proc/sys/net/ipv4/tcp_congestion_control /proc/sys/net/ipv4/tcp_fastopen; do
    if [ -r "$path" ]; then
        printf '%s\n' "$path"
        cat "$path" || echo unavailable
    fi
done
echo /proc/meminfo
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
echo /proc/vmstat
grep -E '^(allocstall|pgscan_|pgsteal_|compact_|workingset_refault|pswpin|pswpout)' /proc/vmstat
