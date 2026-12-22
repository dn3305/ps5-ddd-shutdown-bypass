# PS5 DDD shutdown bypass

This guide describes a firmware-specific patch intended to prevent the Blu-ray drive from being suspended when the DDD shutdown dialog is acknowledged. It uses ps5debug-NG, delivered through ps5-blu-point's payload chain.

**Target firmware:** 13.60  
**Patch:** `turnOffBdDrive` at RVA `0x3BC190`  
**Bytes:** `31 C0 C3 90` (`xor eax, eax; ret; nop`)

The patch script is `ddd_patch_via_ps5debug.py` in this repository. It uses only the Python 3 standard library. Review and run it directly from the repository.

> The RVA and patch bytes are specific to firmware 13.60. Do not use them on another firmware without re-deriving and validating the function and patch.

## How it works

The flow uses ps5debug-NG after the Relapse exploit has completed:

1. ps5-blu-point starts the network stack and runs Relapse.
2. Relapse starts elfldr on TCP port `9021`.
3. ps5debug-NG is sent to elfldr. It injects a debugger thread into SceShellCore and starts its command server on port `744`.
4. The patch script connects to port `744`, finds SceShellCore's PID and executable base, calculates `base + 0x3BC190`, and writes the patch using `CMD_PROC_WRITE`.
5. After the DDD dialog is acknowledged, the patched function returns immediately.

## Requirements

| Requirement | Purpose |
|---|---|
| [ps5-blu-point](https://github.com/Gl0ttis/ps5-blu-point) | Starts the Relapse chain and provides the payload channel. |
| [elfldr](https://github.com/ps5-payload-dev/elfldr) | Receives payloads on TCP port `9021`. |
| [ps5debug-NG](https://github.com/Pharaoh2k/ps5debug-NG), v1.3.0 or later | Provides process maps and the `CMD_PROC_WRITE` command over TCP port `744`. |
| Python 3 | Runs the patch script on the host computer. No third-party packages are required. |
| `ddd_patch_via_ps5debug.py` | Patch script from this repository. |

## Procedure

### 1. Boot the console

Power-cycle the PS5 and wait for the ps5-blu-point chain to finish. The router log should indicate that Relapse is done and elfldr is listening on port `9021`.

Keep the DDD dialog open; do not acknowledge it yet.

### 2. Send ps5debug-NG to elfldr

On Windows PowerShell, send the payload with `ncat`:

```powershell
cmd /c 'ncat <PS5_IP> 9021 < "C:\path\to\ps5debug-NG.elf"'
```

On Linux or macOS:

```sh
nc -q0 <PS5_IP> 9021 < ps5debug-NG.elf
```

Wait a few seconds for ps5debug-NG to initialize. Then check that its command server is reachable from PowerShell:

```powershell
Test-NetConnection <PS5_IP> -Port 744
```

Proceed when `TcpTestSucceeded` is `True`.

### 3. Apply the patch

Set `PS5_IP` near the top of `ddd_patch_via_ps5debug.py` to the console's IP address, then run:

```powershell
python .\ddd_patch_via_ps5debug.py
```

Continue only if the script reports that the patch was written successfully.

### 4. Acknowledge the dialog and check the log

Press OK on the DDD dialog. On the router, watch for the drive suspend message:

```sh
logread -f | grep -i ahcich1
```

If `ahcich1: BD_drive Suspend` does not appear, the patch may have worked. If it still appears, check the firmware, executable base, and RVA before trying again.

## Example output

An example run on firmware 13.60:

```text
[*] Connected to ps5debug-NG on port 744
[+] Found SceShellCore: pid=59, name='SceShellCore'
[!] No named SceShellCore mapping; using first exec map: 0x6c94c000
[+] Patch target: 0x6cd08190
[+] Patch written successfully
```

The PID and base address vary. The example target is `0x6c94c000 + 0x3BC190`. The script's fallback to the first executable mapping is not proof that the mapping is correct; verify the map if the patch has no effect.

## Troubleshooting

| Symptom | Possible cause and next step |
|---|---|
| `SceShellCore not found` | The process-list structure may differ in your ps5debug-NG build. Check the field layout expected by `list_processes()` in the script. |
| No named SceShellCore mapping and no effect | The first executable mapping may not be the main SceShellCore image. Inspect the maps and identify the correct base. |
| `PROC_WRITE phase 2` error | The write verification failed. Confirm the expected payload/kernel setup is active and inspect ps5debug-NG's error output. |
| `BD_drive Suspend` still appears | The RVA or base may be wrong. Re-derive the function address for the exact firmware. |
| Connection refused on port `744` | ps5debug-NG may not have initialized. Check that delivery to port `9021` succeeded, wait, then test port `744` again. |
| `ncat: Invalid -q timeout "0"` on Windows | Omit `-q` on Windows. Use the PowerShell command above so `cmd` handles input redirection. |
| `ncat: Got more than one port specification` | Pass the ELF through input redirection (`<`); do not pass its path as another positional argument. |

## Why `/proc` is not used

The guide's approach does not rely on `/proc` being mounted in the payload's environment. Instead, ps5debug-NG supplies process and mapping information and writes through its kernel-backed commands:

- `CMD_PROC_LIST` obtains process information.
- `CMD_PROC_MAPS` obtains mapping information.
- `CMD_PROC_WRITE` attempts the target memory write and verifies its contents.

The precise behavior depends on the ps5debug-NG version and console firmware; consult that project's implementation when validating these details.

## Firmware portability

RVA `0x3BC190` is stated to be for firmware 13.60 only. For another firmware:

1. Obtain the matching SceShellCore image.
2. Locate and verify `turnOffBdDrive` in a disassembler.
3. Confirm the function's calling convention, arguments, return value, and call sites.
4. Update the RVA and patch only after validating the replacement behavior for that firmware.

The bytes `31 C0 C3 90` return zero immediately. That is only safe if the function's expected behavior and callers make that return appropriate. A wrong RVA or return value can crash the shell or cause other problems.

## Credits

- [ps5-blu-point](https://github.com/Gl0ttis/ps5-blu-point) — exploit and payload chain.
- [elfldr](https://github.com/ps5-payload-dev/elfldr) — payload delivery.
- [ps5debug-NG](https://github.com/Pharaoh2k/ps5debug-NG) — debugger commands used by the described workflow.

## License

MIT. See the repository's `LICENSE` file.
