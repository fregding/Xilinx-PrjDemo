"""XDMA 采集主机端原型。

三种模式：
    --sim   纯软件内存模拟，无需板卡，用于验证组帧/落盘/校验链路
    --dev   当前 bitstream（单从设备直连 DDR）下做图样写入 + 读回比对，
            验证设备层、地址映射、带宽
    --ddr   只从 DDR 读块并落盘（等 FPGA 采集逻辑就绪后使用）

用法：
    python pcie_acq.py --sim  --blocks 8  --out cap_sim.bin
    python pcie_acq.py --dev  --blocks 16 --block-size 4194304 --ring 4
    python pcie_acq.py --ddr  --blocks 100 --out cap.bin

约定：
    主机只认「块」。DDR 上是一个环形缓冲，第 i 块落在
    base + (i % ring) * block_size；块头、序号、时间戳全部由主机生成，
    FPGA 不参与任何格式打包。
"""

import argparse
import ctypes
import os
import sys
import time
from ctypes import wintypes

import numpy as np

import acq_format as fmt

# ---------------------------------------------------------------- Win32 常量

GUID_DEVINTERFACE_XDMA = None  # 平台相关，见下方 _init_win32

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_BEGIN = 0
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
MEM_COMMIT_RESERVE = 0x3000
PAGE_READWRITE = 0x04

_kernel32 = None
_setupapi = None
_ptr_size = ctypes.sizeof(ctypes.c_void_p)


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD),
                ("InterfaceClassGuid", GUID),
                ("Flags", wintypes.DWORD),
                ("Reserved", ctypes.c_void_p)]


def _init_win32():
    """装载 setupapi/kernel32 并声明函数原型，只在 Windows 上调用。"""
    global _kernel32, _setupapi, GUID_DEVINTERFACE_XDMA
    if _kernel32 is not None:
        return
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _setupapi = ctypes.WinDLL("setupapi", use_last_error=True)

    _kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    _kernel32.CreateFileW.restype = ctypes.c_void_p
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.SetFilePointerEx.argtypes = [
        ctypes.c_void_p, ctypes.c_longlong, ctypes.c_void_p, wintypes.DWORD]
    _kernel32.SetFilePointerEx.restype = wintypes.BOOL
    for fn in (_kernel32.ReadFile, _kernel32.WriteFile):
        fn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                       ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        fn.restype = wintypes.BOOL
    _kernel32.VirtualAlloc.argtypes = [
        ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    _kernel32.VirtualAlloc.restype = ctypes.c_void_p
    _kernel32.VirtualFree.argtypes = [
        ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    _kernel32.VirtualFree.restype = wintypes.BOOL

    _setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(GUID), wintypes.LPCWSTR, ctypes.c_void_p,
        wintypes.DWORD]
    _setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    _setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID),
        wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
    _setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
    _setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p]
    _setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
    _setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    _setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

    GUID_DEVINTERFACE_XDMA = GUID(
        0x74c7e4a9, 0x6d5d, 0x4a70,
        (ctypes.c_ubyte * 8)(0xbc, 0x0d, 0x20, 0x69, 0x1d, 0xff, 0x9e, 0x9d))


def _win_error(msg):
    err = ctypes.get_last_error()
    return OSError(f"{msg}（Win32 错误 {err}）")


# ---------------------------------------------------------------- 设备发现


def list_device_paths():
    """枚举 XDMA 设备接口路径，返回字符串列表。"""
    _init_win32()
    hdev = _setupapi.SetupDiGetClassDevsW(
        ctypes.byref(GUID_DEVINTERFACE_XDMA), None, None,
        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not hdev or hdev == INVALID_HANDLE_VALUE:
        raise _win_error("SetupDiGetClassDevs 失败")

    paths = []
    try:
        idx = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not _setupapi.SetupDiEnumDeviceInterfaces(
                    hdev, None, ctypes.byref(GUID_DEVINTERFACE_XDMA), idx,
                    ctypes.byref(iface)):
                break
            buf = ctypes.create_string_buffer(2048)
            detail_size = ctypes.c_uint32(8 if _ptr_size == 8 else 6)
            ctypes.memmove(buf, ctypes.byref(detail_size), 4)
            ok = _setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(iface), buf, len(buf), None, None)
            if ok:
                paths.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
            idx += 1
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(hdev)

    if not paths:
        raise RuntimeError("未找到 XDMA 设备：确认驱动已安装且板卡已枚举")
    return paths


# ---------------------------------------------------------------- 缓冲


class Buffer:
    """页对齐传输缓冲。XDMA 驱动要求缓冲页对齐、长度 4 KiB 整数倍。"""

    def __init__(self, size):
        _init_win32()
        self.size = int(size)
        if self.size % 4096:
            raise ValueError("缓冲长度必须是 4 KiB 的整数倍")
        self.addr = _kernel32.VirtualAlloc(
            None, self.size, MEM_COMMIT_RESERVE, PAGE_READWRITE)
        if not self.addr:
            raise _win_error("VirtualAlloc 失败")
        self.view = np.ctypeslib.as_array(
            (ctypes.c_ubyte * self.size).from_address(self.addr))

    def free(self):
        if self.addr:
            _kernel32.VirtualFree(self.addr, 0, 0x8000)
            self.addr = None
            self.view = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.free()


# ---------------------------------------------------------------- 设备


class XdmaDevice:
    """通过 \\h2c_0 与 \\c2h_0 访问 DDR。地址由 SetFilePointerEx 给出。"""

    def __init__(self, dev_path=None):
        _init_win32()
        if dev_path is None:
            dev_path = list_device_paths()[0]
        self.path = dev_path
        self.h2c = self._open(dev_path + "\\h2c_0", GENERIC_WRITE)
        self.c2h = self._open(dev_path + "\\c2h_0", GENERIC_READ)

    @staticmethod
    def _open(path, access):
        h = _kernel32.CreateFileW(path, access, 0, None, OPEN_EXISTING,
                                  FILE_ATTRIBUTE_NORMAL, None)
        if not h or h == INVALID_HANDLE_VALUE:
            raise _win_error(f"打开 {path} 失败")
        return h

    @staticmethod
    def _seek(handle, addr):
        if not _kernel32.SetFilePointerEx(handle, addr, None, FILE_BEGIN):
            raise _win_error("SetFilePointerEx 失败")

    def write(self, addr, data):
        n = data.nbytes
        done = 0
        while done < n:
            chunk = min(n - done, 1 << 24)
            self._seek(self.h2c, addr + done)
            nbytes = wintypes.DWORD(0)
            ptr = ctypes.c_void_p(data.ctypes.data + done)
            if not _kernel32.WriteFile(self.h2c, ptr, chunk,
                                       ctypes.byref(nbytes), None):
                raise _win_error("WriteFile 失败")
            if nbytes.value != chunk:
                raise OSError(f"WriteFile 短写：{nbytes.value}/{chunk}")
            done += chunk

    def read(self, addr, out):
        n = out.nbytes
        done = 0
        while done < n:
            chunk = min(n - done, 1 << 24)
            self._seek(self.c2h, addr + done)
            nbytes = wintypes.DWORD(0)
            ptr = ctypes.c_void_p(out.ctypes.data + done)
            if not _kernel32.ReadFile(self.c2h, ptr, chunk,
                                      ctypes.byref(nbytes), None):
                raise _win_error("ReadFile 失败")
            if nbytes.value != chunk:
                raise OSError(f"ReadFile 短读：{nbytes.value}/{chunk}")
            done += chunk

    def close(self):
        for h in (self.h2c, self.c2h):
            if h:
                _kernel32.CloseHandle(h)
        self.h2c = self.c2h = None


class SimDevice:
    """内存模拟 DDR：按地址切片存取，用于无板卡跑通全链路。"""

    def __init__(self):
        self._mem = {}

    def write(self, addr, data):
        self._mem[addr] = data.tobytes()

    def read(self, addr, out):
        buf = self._mem.get(addr)
        if buf is None:
            out[:] = 0
        else:
            out[:] = np.frombuffer(buf, dtype=np.uint8)

    def close(self):
        self._mem.clear()


# ---------------------------------------------------------------- 采集


def make_pattern(buf_view, seq, block_bytes):
    """u16 递增计数，带 seq 偏移，便于校验错块/错序。"""
    u16 = buf_view[:block_bytes].view(np.uint16)
    n = u16.size
    base = (seq * n) & 0xFFFF
    u16[:] = (base + np.arange(n, dtype=np.uint32)).astype(np.uint16)


def run_mock(dev, args):
    """写入图样 → 读回比对 → 落盘。验证设备层与整条主机链路。"""
    block_bytes = args.block_size
    samples = block_bytes // 2
    t0 = time.perf_counter_ns()
    t0_unix = time.time_ns()
    total = 0
    mismatches = 0
    h2c_ns = 0
    c2h_ns = 0

    with Buffer(block_bytes) as wbuf, Buffer(block_bytes) as rbuf, \
            open(args.out, "wb") as fp:
        fp.write(fmt.pack_file_header(
            args.sample_rate, args.channels, args.adc_bits, 16,
            fmt.SIGNED_OFFSET_BINARY, fmt.INTERLEAVE_CHANNEL,
            block_bytes, 0, t0_unix))

        for seq in range(args.blocks):
            addr = args.ddr_base + (seq % args.ring) * block_bytes
            make_pattern(wbuf.view, seq, block_bytes)

            # 读回缓冲先填哨兵值：若 C2H 没有真正搬运，比对必然失败，
            # 不会因为两块内存恰好都是 0 而误判通过。
            rbuf.view[:] = 0xA5

            t_xfer = time.perf_counter_ns()
            dev.write(addr, wbuf.view)
            h2c_dt = time.perf_counter_ns() - t_xfer
            h2c_ns += h2c_dt
            if args.inject_offset >= 0:
                # 自检：写入后篡改期望值，验证比对确实会报错
                wbuf.view[args.inject_offset] ^= 0xFF
            t_xfer = time.perf_counter_ns()
            dev.read(addr, rbuf.view)
            c2h_dt = time.perf_counter_ns() - t_xfer
            c2h_ns += c2h_dt

            if not np.array_equal(wbuf.view, rbuf.view):
                bad = int(np.flatnonzero(wbuf.view != rbuf.view)[0])
                mismatches += 1
                print(f"  [块 {seq}] 读回失配 @ 偏移 {bad}（地址 0x{addr + bad:08X}）")

            # 落盘的是读回缓冲，文件里的每个字节都经过 C2H 搬运
            payload = rbuf.view.tobytes()
            fp.write(fmt.pack_block_header(
                seq, time.perf_counter_ns() - t0, block_bytes, 0,
                fmt.crc32(payload)))
            fp.write(payload)
            total += block_bytes

            if not args.summary_only:
                mb = block_bytes / (1 << 20)
                h2c_gbps = block_bytes / max(h2c_dt, 1)
                c2h_gbps = block_bytes / max(c2h_dt, 1)
                print(f"  块 {seq:4d}  addr=0x{addr:08X}  {mb:6.2f} MiB  "
                      f"H2C {h2c_dt / 1e6:7.3f} ms ({h2c_gbps:5.2f} GB/s)  "
                      f"C2H {c2h_dt / 1e6:7.3f} ms ({c2h_gbps:5.2f} GB/s)")

        end = time.perf_counter_ns()
        fp.seek(0)
        fp.write(fmt.pack_file_header(
            args.sample_rate, args.channels, args.adc_bits, 16,
            fmt.SIGNED_OFFSET_BINARY, fmt.INTERLEAVE_CHANNEL,
            block_bytes, args.blocks, t0_unix))

    elapsed = (end - t0) / 1e9
    print(f"\n完成 {args.blocks} 块 / {total / (1 << 20):.1f} MiB，"
          f"耗时 {elapsed:.2f} s，单块 {samples} 样本")
    print(f"DMA 平均速率：H2C {total / max(h2c_ns, 1):.2f} GB/s，"
          f"C2H {total / max(c2h_ns, 1):.2f} GB/s，"
          f"合计 {2 * total / max(h2c_ns + c2h_ns, 1):.2f} GB/s")
    if mismatches:
        print(f"警告：{mismatches} 块读回失配")
        return 1
    print("读回比对全部一致")
    return 0


def run_ddr_read(dev, args):
    """只从 DDR 读块落盘。寄存器/中断握手待 FPGA 侧实现。"""
    block_bytes = args.block_size
    t0 = time.perf_counter_ns()
    t0_unix = time.time_ns()
    total = 0
    mismatches = 0

    with Buffer(block_bytes) as buf, open(args.out, "wb") as fp:
        fp.write(fmt.pack_file_header(
            args.sample_rate, args.channels, args.adc_bits, 16,
            fmt.SIGNED_OFFSET_BINARY, fmt.INTERLEAVE_CHANNEL,
            block_bytes, 0, t0_unix))

        for seq in range(args.blocks):
            addr = args.ddr_base + (seq % args.ring) * block_bytes
            t_blk = time.perf_counter_ns()
            dev.read(addr, buf.view)
            dt = time.perf_counter_ns() - t_blk

            if args.verify_counter:
                samples = buf.view[:block_bytes].view(np.uint16)
                expected = (np.arange(samples.size, dtype=np.uint32) + seq).astype(
                    np.uint16)
                bad = np.flatnonzero(samples != expected)
                if bad.size:
                    idx = int(bad[0])
                    mismatches += 1
                    print(f"  [块 {seq}] 计数图样失配 @ 样本 {idx}: "
                          f"期望 {int(expected[idx])}, 实际 {int(samples[idx])}")

            payload = buf.view.tobytes()
            fp.write(fmt.pack_block_header(
                seq, time.perf_counter_ns() - t0, block_bytes, 0,
                fmt.crc32(payload)))
            fp.write(payload)
            total += block_bytes
            print(f"  块 {seq:4d}  addr=0x{addr:08X}  "
                  f"{dt / 1e6:8.3f} ms  "
                  f"({block_bytes / max(dt, 1):5.2f} GB/s)")

        end = time.perf_counter_ns()
        fp.seek(0)
        fp.write(fmt.pack_file_header(
            args.sample_rate, args.channels, args.adc_bits, 16,
            fmt.SIGNED_OFFSET_BINARY, fmt.INTERLEAVE_CHANNEL,
            block_bytes, args.blocks, t0_unix))

    print(f"\n完成 {args.blocks} 块 / {total / (1 << 20):.1f} MB，"
          f"耗时 {(end - t0) / 1e9:.2f} s")
    print("提示：块间未与 FPGA 握手，仅验证读通路与落盘")
    if args.verify_counter:
        if mismatches:
            print(f"FPGA 计数图样校验失败：{mismatches} 块失配")
            return 1
        print("FPGA 计数图样校验全部通过")
    return 0


def main():
    p = argparse.ArgumentParser(description="XDMA 采集主机端原型")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--sim", action="store_true", help="内存模拟，无板卡")
    g.add_argument("--dev", action="store_true", help="真实设备，写图样并读回")
    g.add_argument("--ddr", action="store_true", help="真实设备，只读 DDR 落盘")
    p.add_argument("--blocks", type=int, default=8)
    p.add_argument("--block-size", type=int, default=4 << 20,
                   help="块字节数，默认 4 MiB，须 4 KiB 整数倍")
    p.add_argument("--ring", type=int, default=4, help="环形缓冲块数")
    p.add_argument("--ddr-base", type=lambda s: int(s, 0), default=0x80000000)
    p.add_argument("--sample-rate", type=int, default=100_000_000)
    p.add_argument("--channels", type=int, default=1)
    p.add_argument("--adc-bits", type=int, default=12)
    p.add_argument("--out", default="cap.bin")
    p.add_argument("--dev-path", default=None, help="手动指定设备接口路径")
    p.add_argument("--inject-offset", type=int, default=-1,
                   help="自检用：写入后篡改该字节偏移的期望值，应报失配")
    p.add_argument("--summary-only", action="store_true",
                   help="--dev 仅显示汇总，隐藏逐块输出")
    p.add_argument("--verify-counter", action="store_true",
                   help="--ddr 校验 FPGA 写入的 uint16 递增计数图样")
    args = p.parse_args()

    if not (args.sim or args.dev or args.ddr):
        p.error("必须指定 --sim / --dev / --ddr 之一")
    if args.verify_counter and not args.ddr:
        p.error("--verify-counter 只能与 --ddr 一起使用")
    if args.block_size % 4096:
        p.error("--block-size 必须是 4 KiB 的整数倍")

    ring_bytes = args.ring * args.block_size
    if ring_bytes > (2 << 30):
        p.error("环形缓冲超出 2 GiB DDR 容量")

    if not args.sim:
        if os.name != "nt":
            p.error("真实设备模式仅支持 Windows")
        if args.dev_path is None:
            paths = list_device_paths()
            print("发现 XDMA 设备：")
            for x in paths:
                print("  " + x)
            args.dev_path = paths[0]
        dev = XdmaDevice(args.dev_path)
    else:
        dev = SimDevice()

    try:
        if args.sim or args.dev:
            rc = run_mock(dev, args)
        else:
            rc = run_ddr_read(dev, args)
    finally:
        dev.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
