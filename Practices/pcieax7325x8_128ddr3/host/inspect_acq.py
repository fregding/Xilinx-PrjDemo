"""Validate and summarize ACQ1 capture files produced by pcie_acq.py."""

import argparse
import os
import sys

import numpy as np

import acq_format as fmt


def inspect(path, show_samples=8):
    size = os.path.getsize(path)
    with open(path, "rb") as fp:
        header = fmt.unpack_file_header(fp.read(fmt.FILE_HDR_SIZE))
        block_bytes = header["block_bytes"]
        block_count = header["block_count"]
        if header["version"] != fmt.VERSION:
            raise ValueError(f"不支持的 ACQ 版本: {header['version']}")
        if block_bytes <= 0 or block_bytes % 2:
            raise ValueError(f"无效块长度: {block_bytes}")
        expected_size = fmt.FILE_HDR_SIZE + block_count * (
            fmt.BLK_HDR_SIZE + block_bytes)
        if size != expected_size:
            raise ValueError(f"文件长度不匹配: 期望 {expected_size}, 实际 {size}")

        print(f"文件: {path}")
        print(f"格式 ACQ{header['version']}  |  {header['sample_rate']} Sa/s  |  "
              f"{header['channels']} 通道  |  ADC {header['adc_bits']} bit / "
              f"存储 {header['storage_bits']} bit")
        print(f"块数 {block_count}  |  每块 {block_bytes} B  |  "
              f"总样本 {block_count * block_bytes // 2}")

        errors = 0
        for index in range(block_count):
            raw_header = fp.read(fmt.BLK_HDR_SIZE)
            if len(raw_header) != fmt.BLK_HDR_SIZE:
                raise ValueError(f"块 {index} 的块头不完整")
            block = fmt.unpack_block_header(raw_header)
            payload = fp.read(block_bytes)
            if len(payload) != block_bytes:
                raise ValueError(f"块 {index} 的数据不完整")

            issues = []
            if block["seq"] != index:
                issues.append(f"序号={block['seq']}，期望={index}")
            if block["bytes"] != block_bytes:
                issues.append(f"长度={block['bytes']}，期望={block_bytes}")
            actual_crc = fmt.crc32(payload)
            if actual_crc != block["crc32"]:
                issues.append(f"CRC={actual_crc:08X}，头中={block['crc32']:08X}")

            samples = np.frombuffer(payload, dtype="<u2")
            preview = " ".join(f"{int(x):04X}" for x in samples[:show_samples])
            print(f"块 {index:4d}: seq={block['seq']:4d}  "
                  f"t={block['t_ns'] / 1e6:.3f} ms  "
                  f"min={int(samples.min()):5d} max={int(samples.max()):5d}  "
                  f"head=[{preview}]")
            if issues:
                errors += 1
                print("  错误: " + "; ".join(issues))

    if errors:
        print(f"校验失败：{errors} 个块存在错误")
        return 1
    print("ACQ1 文件结构、块序号和 CRC 全部通过")
    return 0


def main():
    parser = argparse.ArgumentParser(description="检查 ACQ1 采集文件结构和 CRC")
    parser.add_argument("file", help="pcie_acq.py 生成的 .bin 文件")
    parser.add_argument("--show-samples", type=int, default=8,
                        help="每块显示的开头样本数，默认 8")
    args = parser.parse_args()
    if args.show_samples < 0:
        parser.error("--show-samples 不能小于 0")
    try:
        return inspect(args.file, args.show_samples)
    except (OSError, ValueError) as exc:
        print(f"读取失败: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
