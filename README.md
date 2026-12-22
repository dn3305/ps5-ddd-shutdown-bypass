# PS5 DDD Shutdown Bypass — ps5debug-NG + ps5-blu-point



Bypass the `ahcich1: BD\_drive Suspend` message that appears when the DDD (Disc Drive Disable) shutdown dialog is acknowledged on a jailbroken PS5.



\*\*Target firmware:\*\* 13.60  

\*\*Mechanism:\*\* Patch `turnOffBdDrive` (RVA `0x3BC190`) to `31 C0 C3 90` (`xor eax, eax; ret; nop`) so the Blu-ray drive stays powered during shutdown.



> The patch script is not reproduced in this README. Run it directly from the repository (`ddd\_patch\_via\_ps5debug.py`). It requires only the Python 3 standard library.



\---



\## Table of contents



\- \[How it works](#how-it-works)

\- \[Prerequisites](#prerequisites)

\- \[Why this cannot be done directly from Relapse](#why-this-cannot-be-done-directly-from-relapse)

\- \[Step-by-step](#step-by-step)

\- \[Expected output](#expected-output)

\- \[Troubleshooting](#troubleshooting)

\- \[Why `/proc` does not work](#why-proc-does-not-work)

\- \[Firmware portability](#firmware-portability)

\- \[Credits](#credits)

\- \[License](#license)



\---



\## How it works



Relapse provides kernel read/write but cannot patch SceShellCore's code directly during the exploit chain. The solution routes the write through \*\*ps5debug-NG\*\*, which runs inside SceShellCore and exposes kernel-backed primitives over TCP port `744`.



Full chain:



1\. \*\*ps5-blu-point\*\* boots the network stack and runs the Relapse kernel exploit.

2\. Relapse finishes and starts \*\*elfldr\*\* on TCP port `9021`.

3\. \*\*ps5debug-NG\*\* is loaded into elfldr. It injects a debugger thread into SceShellCore and starts its command server on port `744`.

4\. `ddd\_patch\_via\_ps5debug.py` connects to port `744`, requests the process list, finds SceShellCore's PID, retrieves its memory maps to locate the executable base, computes `base + 0x3BC190`, and writes `31 C0 C3 90` through `CMD\_PROC\_WRITE`.

5\. The DDD dialog is acknowledged. `turnOffBdDrive` returns immediately and the Blu-ray drive is not suspended.



\---



\## Prerequisites



| Requirement | Why it is needed | Source |

|---|---|---|

| \*\*ps5-blu-point\*\* (Relapse chain) | Provides kernel R/W and launches elfldr on port `9021`. Without it there is no payload channel. | \[Gl0ttis/ps5-blu-point](https://github.com/Gl0ttis/ps5-blu-point) |

| \*\*elfldr\*\* | Listens on TCP `9021` after Relapse completes. Delivers all subsequent payloads. | Bundled with ps5-blu-point; upstream \[ps5-payload-dev/elfldr](https://github.com/ps5-payload-dev/elfldr) |

| \*\*ps5debug-NG\*\* v1.3.0+ | Command server on TCP `744`. `CMD\_PROC\_WRITE` is a kernel-backed, content-verified write; `CMD\_PROC\_MAPS` returns the memory layout. | \[Pharaoh2k/ps5debug-NG](https://github.com/Pharaoh2k/ps5debug-NG) |

| \*\*Python 3\*\* (host PC) | Runs `ddd\_patch\_via\_ps5debug.py`. No third-party packages. | — |

| \*\*`ddd\_patch\_via\_ps5debug.py`\*\* | The patch script included in this repository. | This repo |



\*\*Firmware note:\*\* `0x3BC190` is specific to \*\*13.60\*\*. If you are on a different firmware, re-derive the offset in IDA before using this. See \[Firmware portability](#firmware-portability).



\---



\## Why this cannot be done directly from Relapse



The naive approach is to call `kwrite32(shellcore\_base + 0x3BC190, 0x90C3C031)` inside Relapse itself, right after reading the SceShellCore base and before Batch 5 zeroes the segment address. In practice this crashes the console at the write site—the log stops immediately after printing the base, before any confirmation message.



The reason is \*\*XOM (eXecute-Only Memory)\*\*. SceShellCore's `.text` mapping is execute-only; any write to it faults. kstuff defeats XOM, but kstuff is \*\*not loaded at the Relapse stage\*\*—it is delivered through elfldr \*after\* Relapse finishes. Therefore the write must happen after kstuff has run.



ps5debug-NG avoids this because `CMD\_PROC\_WRITE` uses a \*\*kernel-side DMAP page-table-walk write\*\* (with an `mdbg` fallback) rather than a userland `/proc/<pid>/mem` write. Because it is a kernel primitive, XOM does not block it in the same way.



\---



\## Step-by-step



\### 1. Boot and let Relapse finish



Power-cycle the PS5. The ps5-blu-point chain runs automatically. Wait for the router log to show:



\~\~\~text

RELAPSE: DONE — thread halted, TCP closed

elfldr payload server should be on port 9021

\~\~\~



elfldr is now listening on `9021`. The DDD dialog is on screen. \*\*Do not press OK yet.\*\*



\### 2. Load ps5debug-NG through elfldr



Send the ps5debug-NG ELF to port `9021`:



\*\*Windows PowerShell:\*\*

\~\~\~powershell

cmd /c 'ncat <PS5\_IP> 9021 < "C:\\path\\to\\ps5debug-NG.elf"'

\~\~\~



\*\*Linux / macOS:\*\*

\~\~\~sh

nc -q0 <PS5\_IP> 9021 < ps5debug-NG.elf

\~\~\~



Wait \*\*3–5 seconds\*\*. ps5debug-NG's installer locates SceShellCore, injects the debugger thread, and starts the command server on \*\*TCP `744`\*\*.



Confirm the server is live:



\~\~\~powershell

Test-NetConnection <PS5\_IP> -Port 744

\~\~\~



`TcpTestSucceeded : True` means you can proceed.



\### 3. Run the patch script



Open `ddd\_patch\_via\_ps5debug.py` from this repository and set `PS5\_IP` at the top of the file to your console's IP address.



Run it:



\~\~\~powershell

python ddd\_patch\_via\_ps5debug.py

\~\~\~



\### 4. Acknowledge the DDD dialog and verify



Once the script prints `\[+] Patch written successfully`, press \*\*OK\*\* on the PS5's DDD dialog.



Watch the router log:



\~\~\~sh

logread -f | grep -i ahcich1

\~\~\~



\- \*\*`ahcich1: BD\_drive Suspend` does not appear\*\* → the patch worked. The drive remains powered.

\- \*\*`ahcich1: BD\_drive Suspend` still appears\*\* → the base address or the RVA is wrong. See \[Troubleshooting](#troubleshooting).



\---



\## Expected output



Running `ddd\_patch\_via\_ps5debug.py` against a 13.60 console produces:



\~\~\~text

\[\*] Connected to ps5debug-NG on port 744

\[+] Found SceShellCore: pid=59, name='SceShellCore'

\[!] No named SceShellCore mapping; using first exec map: 0x6c94c000

\[+] Patch target: 0x6cd08190

\[+] Patch written successfully

\~\~\~



\- `pid=` will differ between consoles.

\- The `\[!] No named SceShellCore mapping` line is normal. `CMD\_PROC\_MAPS` does not always label the main executable mapping with a name, so the script falls back to the first executable (`r-xp`) mapping.

\- `0x6cd08190` is `0x6c94c000 + 0x3BC190`. On a different firmware the base will differ; the script enforces that the target stays below `0x100000000`.



\---



\## Troubleshooting



| Symptom | Likely cause | Fix |

|---|---|---|

| `SceShellCore not found` in the process list | `CMD\_PROC\_LIST` entry field order mismatch | The script expects `name\[32]` first, then `pid` at offset 32. If your ps5debug-NG build uses a different layout, adjust the offsets in `list\_processes()`. |

| `No named SceShellCore mapping` and the patch has no effect | The first `r-xp` mapping is not SceShellCore's base | Dump the maps and identify the correct mapping by size or offset. SceShellCore's executable mapping is typically the largest `r-xp` region or the one at the lowest userland address. |

| `PROC\_WRITE phase 2` returns an error | ps5debug-NG's content-verification failed—the write did not land | Confirm kstuff (or another XOM-defeat payload) has run before ps5debug-NG. `CMD\_PROC\_WRITE` on FW ≥ 8.40 uses a DMAP page-table walk; if the page is still XOM the verification fails. |

| `ahcich1: BD\_drive Suspend` still appears after OK | RVA `0x3BC190` is wrong for your firmware, or the base is wrong | Re-derive `turnOffBdDrive` in IDA for your exact firmware. |

| `Connection refused` on port `744` | ps5debug-NG did not finish initializing | Re-send ps5debug-NG to port `9021`, wait longer, and re-check `Test-NetConnection <IP> -Port 744`. |

| `ncat: Invalid -q timeout "0"` on Windows | Windows ncat requires `-q > 0` | Do not use `-q`. Use `cmd /c 'ncat <IP> 9021 < file.elf'` so the shell handles `<`. |

| `ncat: Got more than one port specification` | File path was passed as a positional argument | Use input redirection (`<`), not a positional file argument. |



\---



\## Why `/proc` does not work



A userland ELF loaded via elfldr \*\*does not have `/proc` mounted\*\* in its sandbox. Attempts to read `/proc/self/comm`, `/proc/self/maps`, or `/proc/<pid>/mem` fail with `ENOENT` (`errno=2`). That is why a naive "read `/proc/<pid>/maps`, write `/proc/<pid>/mem`" payload cannot work.



ps5debug-NG solves this by running inside SceShellCore and using kernel primitives:



\- `CMD\_PROC\_LIST` walks the kernel \*\*`allproc`\*\* linked list via `kernel\_copyout\_fast`.

\- `CMD\_PROC\_MAPS` reads the target's \*\*`vmspace`\*\* and `map` entries via `kernel\_copyout\_fast`, augmented by a page-table walk.

\- `CMD\_PROC\_WRITE` uses a \*\*content-verified DMAP page-table-walk write\*\* on FW ≥ 8.40, with an `mdbg` fallback.



None of these touch `/proc`.



\---



\## Firmware portability



`0x3BC190` is the offset of `turnOffBdDrive` on \*\*13.60 only\*\*. To port to another firmware:



1\. Dump `SceShellCore.elf` from your firmware.

2\. Load it in IDA.

3\. Locate `turnOffBdDrive`. Search for the string or IOCTL path that leads to the `ahcich1: BD\_drive Suspend` message, or cross-reference the BD driver suspend path.

4\. Confirm the function entry is a normal C prologue and takes no arguments—the `31 C0 C3 90` patch (`xor eax, eax; ret; nop`) assumes an `int` return with no side-effecting arguments.

5\. Update `TURN\_OFF\_BD\_DRIVE\_RVA` in `ddd\_patch\_via\_ps5debug.py`.



If the function actually takes arguments or returns a pointer, `xor eax, eax` will return NULL and the caller may dereference it. Adjust the patch bytes accordingly.



\---



\## Credits



This work stands on three independent projects:



\- \*\*\[Gl0ttis/ps5-blu-point](https://github.com/Gl0ttis/ps5-blu-point)\*\* — DHCPv6 pre-auth RCE chain and the Relapse kernel exploit integration. Without it there is no kernel R/W and no elfldr on port `9021`.

\- \*\*\[Gl0ttis/ps5-blu-point](https://github.com/Gl0ttis/ps5-blu-point)\*\* — For the whole idea of DDD Shutdown Bypass`.

\- \*\*\[ps5-payload-dev/elfldr](https://github.com/ps5-payload-dev/elfldr)\*\* — ELF loader that accepts payloads on port `9021` and runs them in isolated processes. It is the delivery mechanism for ps5debug-NG.

\- \*\*\[Pharaoh2k/ps5debug-NG](https://github.com/Pharaoh2k/ps5debug-NG)\*\* — debugger payload whose `CMD\_PROC\_WRITE` and `CMD\_PROC\_MAPS` make a post-Relapse code patch possible without `/proc` and without a separate kernel module.



The DDD bypass itself is a firmware-specific patch (`turnOffBdDrive`, RVA `0x3BC190`, 13.60) applied through ps5debug-NG's kernel-backed write path.



\---



\## License



MIT — see `LICENSE`.

