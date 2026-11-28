"""ACQ1 采集文件格式。

结构：
    文件头 512 B + N × (块头 32 B + payload)

文件头、块头均由主机生成；FPGA 侧只负责按块写入 DDR 与维护块计数，
不参与任何格式打包。
"""

import struct
import zlib

MAGIC = b"ACQ1"
VERSION = 1
FILE_HDR_SIZE = 512
BLK_HDR_SIZE = 32

# magic, version, header_bytes, sample_rate, channels, adc_bits, storage_bits,
# signedness, interleave, block_bytes, block_count, t0_unix_ns, flags
_FILE_FMT = "<4sHHIHHHBBIQQI"

# seq, t_ns, payload_bytes, flags, crc32, reserved
_BLK_FMT = "<IQIIII"

SIGNED_OFFSET_BINARY = 0
SIGNED_TWOS_COMPLEMENT = 1

# v1 规定样例为小端字节序（x86 主机原生，无需交换）
SAMPLE_LITTLE_ENDIAN = 0
SAMPLE_BIG_ENDIAN = 1

INTERLEAVE_CHANNEL = 1  # 通道交错
INTERLEAVE_BLOCK = 0    # 每通道连续存放


def pack_file_header(sample_rate, channels, adc_bits, storage_bits,
                     signedness, interleave, block_bytes, block_count, t0_ns):
    body = struct.pack(_FILE_FMT, MAGIC, VERSION, FILE_HDR_SIZE, sample_rate,
                       channels, adc_bits, storage_bits, signedness,
                       interleave, block_bytes, block_count, t0_ns, 0)
    return body + b"\x00" * (FILE_HDR_SIZE - len(body))


def unpack_file_header(buf):
    if len(buf) < FILE_HDR_SIZE:
        raise ValueError("文件头长度不足")
    (magic, version, hdr_bytes, sample_rate, channels, adc_bits,
     storage_bits, signedness, interleave, block_bytes, block_count,
     t0_ns, flags) = struct.unpack(_FILE_FMT,
                                   buf[:struct.calcsize(_FILE_FMT)])
    if magic != MAGIC:
        raise ValueError("magic 不匹配，不是 ACQ1 文件")
    return {
        "version": version, "header_bytes": hdr_bytes,
        "sample_rate": sample_rate, "channels": channels,
        "adc_bits": adc_bits, "storage_bits": storage_bits,
        "signedness": signedness, "interleave": interleave,
        "block_bytes": block_bytes, "block_count": block_count,
        "t0_unix_ns": t0_ns, "flags": flags,
    }


def pack_block_header(seq, t_ns, payload_bytes, flags, crc):
    body = struct.pack(_BLK_FMT, seq, t_ns, payload_bytes, flags, crc, 0)
    return body + b"\x00" * (BLK_HDR_SIZE - len(body))


def unpack_block_header(buf):
    seq, t_ns, payload_bytes, flags, crc, _ = struct.unpack(
        _BLK_FMT, buf[:struct.calcsize(_BLK_FMT)])
    return {"seq": seq, "t_ns": t_ns, "bytes": payload_bytes,
            "flags": flags, "crc32": crc}


def crc32(payload):
    return zlib.crc32(payload) & 0xFFFFFFFF
