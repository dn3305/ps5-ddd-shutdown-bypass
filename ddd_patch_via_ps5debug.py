import socket
import struct
import sys

PS5_IP = "192.168.2.55"
PORT = 744
PACKET_MAGIC = 0xFFAABBCC
CMD_SUCCESS_RAW = 0x80000000  # bitswapped 0x40000000

CMD_PROC_LIST  = 0xBDAA0001
CMD_PROC_WRITE = 0xBDAA0003
CMD_PROC_MAPS  = 0xBDAA0004

TURN_OFF_BD_DRIVE_RVA = 0x3BC190 #specific_to_FW13.60
PATCH_BYTES = 0x90C3C031  # xor eax,eax; ret; nop


def send_cmd(sock, cmd, body=b""):
    header = struct.pack("<III", PACKET_MAGIC, cmd, len(body))
    sock.sendall(header + body)


def recv_status(sock):
    raw = sock.recv(4)
    if len(raw) < 4:
        raise RuntimeError("short read on status")
    (val,) = struct.unpack("<I", raw)
    return val


def expect_success(sock, label):
    val = recv_status(sock)
    if val != CMD_SUCCESS_RAW:
        raise RuntimeError(f"{label}: unexpected status 0x{val:08x}")
    return val


def list_processes(sock):
    send_cmd(sock, CMD_PROC_LIST)
    expect_success(sock, "PROC_LIST")

    raw = sock.recv(4)
    (count,) = struct.unpack("<I", raw)

    entry_size = 36
    data = b""
    while len(data) < count * entry_size:
        chunk = sock.recv(count * entry_size - len(data))
        if not chunk:
            break
        data += chunk

    procs = []
    for i in range(count):
        off = i * entry_size
        name = data[off:off + 32].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        pid = struct.unpack_from("<i", data, off + 32)[0]
        procs.append((pid, name))
    return procs


def get_maps(sock, pid):
    body = struct.pack("<I", pid)
    send_cmd(sock, CMD_PROC_MAPS, body)
    expect_success(sock, "PROC_MAPS")

    raw = sock.recv(4)
    (num,) = struct.unpack("<I", raw)

    entry_size = 58
    data = b""
    while len(data) < num * entry_size:
        chunk = sock.recv(num * entry_size - len(data))
        if not chunk:
            break
        data += chunk

    maps = []
    for i in range(num):
        off = i * entry_size
        name = data[off:off + 32].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        start, end, offset = struct.unpack_from("<QQQ", data, off + 32)
        (prot,) = struct.unpack_from("<H", data, off + 56)
        maps.append({"name": name, "start": start, "end": end, "offset": offset, "prot": prot})
    return maps


def write_memory(sock, pid, address, data):
    body = struct.pack("<IQI", pid, address, len(data))
    send_cmd(sock, CMD_PROC_WRITE, body)
    expect_success(sock, "PROC_WRITE phase 1 (ack)")
    sock.sendall(data)
    expect_success(sock, "PROC_WRITE phase 2 (verify)")


def main():
    sock = socket.create_connection((PS5_IP, PORT), timeout=10)
    try:
        print("[*] Connected to ps5debug-NG on port 744")

        procs = list_processes(sock)
        shellcore_pid = None
        for pid, name in procs:
            if "SceShellCore" in name or "sce_shellcore" in name:
                shellcore_pid = pid
                print(f"[+] Found SceShellCore: pid={pid}, name={name!r}")
                break
        if shellcore_pid is None:
            print("[-] SceShellCore not found. Processes:")
            for pid, name in procs:
                print(f"    pid={pid} name={name!r}")
            return 1

        maps = get_maps(sock, shellcore_pid)
        exec_base = None
        for m in maps:
            if m["prot"] & 0x4:
                if "SceShellCore" in m["name"] or "sce_shellcore" in m["name"]:
                    exec_base = m["start"]
                    print(f"[+] Exec mapping: name={m['name']!r} start=0x{m['start']:x} end=0x{m['end']:x}")
                    break
        if exec_base is None:
            for m in maps:
                if m["prot"] & 0x4:
                    exec_base = m["start"]
                    print(f"[!] No named SceShellCore mapping; using first exec map: 0x{exec_base:x}")
                    break
        if exec_base is None:
            print("[-] No executable mapping found")
            return 1

        target = exec_base + TURN_OFF_BD_DRIVE_RVA
        print(f"[+] Patch target: 0x{target:x}")
        if target < 0x10000:
            print("[-] Target out of range")
            return 1

        patch = struct.pack("<I", PATCH_BYTES)
        write_memory(sock, shellcore_pid, target, patch)
        print("[+] Patch written successfully")
        return 0
    finally:
        sock.close()


if __name__ == "__main__":
    sys.exit(main())