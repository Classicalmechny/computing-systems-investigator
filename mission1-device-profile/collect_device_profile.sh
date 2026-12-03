#!/bin/zsh
# Mission 1 – Know Your Machine
# Collects a device profile using ONLY built-in macOS utilities.
# Sensitive identifiers (serial numbers, UUIDs, MAC addresses, IP addresses)
# are filtered out before anything is written, as the assignment requires.
#
# Usage:  zsh collect_device_profile.sh > device_profile.txt

REDACT='serial|uuid|udid|provisioning|ethernet address|part number|bsd name|mount point|activation lock'

section() { echo; echo "=================== $1 ==================="; }

section "Date of capture"
date

section "Operating system  (sw_vers, uname -m)"
sw_vers
echo "Architecture: $(uname -m)"
echo "Kernel (Darwin) release: $(uname -r)"

section "Hardware overview  (system_profiler SPHardwareDataType)"
system_profiler SPHardwareDataType 2>/dev/null | grep -viE "$REDACT"

section "Processor topology  (sysctl)"
echo "CPU brand string: $(sysctl -n machdep.cpu.brand_string)"
sysctl hw.physicalcpu hw.logicalcpu hw.nperflevels \
       hw.perflevel0.name hw.perflevel0.physicalcpu hw.perflevel0.l1icachesize hw.perflevel0.l1dcachesize hw.perflevel0.l2cachesize \
       hw.perflevel1.name hw.perflevel1.physicalcpu hw.perflevel1.l1icachesize hw.perflevel1.l1dcachesize hw.perflevel1.l2cachesize \
       hw.cachelinesize hw.pagesize 2>/dev/null

section "Memory  (system_profiler SPMemoryDataType, sysctl hw.memsize)"
system_profiler SPMemoryDataType 2>/dev/null | grep -viE "$REDACT"
echo "hw.memsize (bytes): $(sysctl -n hw.memsize)"

section "Memory in use right now  (top header, vm_stat page size)"
top -l 1 -n 0 | grep -E "PhysMem|VM:|Processes"
sysctl vm.swapusage

section "Storage  (df -h, diskutil info /)"
df -h /System/Volumes/Data
diskutil info / | grep -E "Volume Name|File System Personality|Protocol|Solid State|Device Location|Container Total Space|Container Free Space"

section "Storage device  (system_profiler SPNVMeDataType)"
system_profiler SPNVMeDataType 2>/dev/null | grep -viE "$REDACT" | grep -E "Model|Capacity:|TRIM|S.M.A.R.T|Removable" | head -6

section "Network interfaces  (networksetup -listallhardwareports, MACs removed)"
networksetup -listallhardwareports | grep -viE "$REDACT" | grep -E "Hardware Port|Device"
echo "Interface carrying the default route: $(route -n get default 2>/dev/null | awk '/interface/{print $2}')"

section "I/O: Thunderbolt / USB4 ports  (system_profiler SPThunderboltDataType)"
system_profiler SPThunderboltDataType 2>/dev/null | grep -E "Bus [0-9]|Speed" | grep -viE "$REDACT"

section "I/O: Graphics and displays  (system_profiler SPDisplaysDataType)"
system_profiler SPDisplaysDataType 2>/dev/null | grep -viE "$REDACT" | grep -E "Chipset|Type:|Total Number of Cores|Metal|Resolution|UI Looks like|Display Type|Connection Type"

section "Battery  (system_profiler SPPowerDataType)"
system_profiler SPPowerDataType 2>/dev/null | grep -E "Cycle Count|Condition|Maximum Capacity"

section "Python and Git available on this device"
echo "python3: $(command -v python3) -> $(python3 --version 2>&1)"
python3 -c "import sys; print('GIL present (CPython build with GIL):', not hasattr(sys,'_is_gil_enabled') or sys._is_gil_enabled())"
git --version
