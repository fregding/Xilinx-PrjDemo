"""ACQ1 → HDF5 转换。

采集阶段仍写 ACQ1：追加写、无第三方依赖、不拖慢实时通路。
落盘后转成 HDF5，便于用 HDFView / h5py / MATLAB 直接查看和切片。

用法：
    python acq2h5.py cap.bin cap.h5
    python acq2h5.py cap.bin cap.h5 --compress gzip
    python acq2h5.py cap.bin cap.h5 --compress none

生成的 HDF5 结构：
    /data            采样矩阵，(块, 帧) 或 (块, 帧, 通道)
    /block/seq       每块序号
    /block/t_ns      每块主机时间戳
    /block/crc32     每块 CRC32
    根属性            采样率、通道、位宽、块大小等
"""

import argparse
import sys

import h5py
import numpy as np

import acq_format as fmt


def convert(src, dst, compress="lzf", progress=16):
    with open(src, "rb") as fp, h5py.File(dst, "w") as h5:
        hdr = fmt.unpack_file_header(fp.read(fmt.FILE_HDR_SIZE))
        ch = hdr["channels"]
        dtype = np.dtype("<u2" if hdr["storage_bits"] == 16 else "u1")
        samples = hdr["block_bytes"] // dtype.itemsize
        if ch > 1:
            if samples % ch:
                raise ValueError("块样本数不能被通道数整除")
            tail = (samples // ch, ch)
        else:
            tail = (samples,)

        comp = None if compress == "none" else compress
        args = {"compression": comp} if comp else {}
        dset = h5.create_dataset("data", shape=(0,) + tail,
                                 maxshape=(None,) + tail, dtype=dtype,
                                 chunks=(1,) + tail, **args)
        ds_seq = h5.create_dataset("block/seq", (0,), maxshape=(None,),
                                   dtype=np.uint32)
        ds_t = h5.create_dataset("block/t_ns", (0,), maxshape=(None,),
                                 dtype=np.uint64)
        ds_crc = h5.create_dataset("block/crc32", (0,), maxshape=(None,),
                                   dtype=np.uint32)

        n = 0
        crc_bad = 0
        while True:
            raw = fp.read(fmt.BLK_HDR_SIZE)
            if len(raw) < fmt.BLK_HDR_SIZE:
                break
            bh = fmt.unpack_block_header(raw)
            payload = fp.read(bh["bytes"])
            if len(payload) != bh["bytes"]:
                print(f"文件在第 {n} 块处截断，已保留前面的数据")
                break
            if fmt.crc32(payload) != bh["crc32"]:
                crc_bad += 1

            dset.resize((n + 1,) + tail)
            dset[n] = np.frombuffer(payload, dtype=dtype).reshape(tail)
            for d, v in ((ds_seq, bh["seq"]), (ds_t, bh["t_ns"]),
                         (ds_crc, bh["crc32"])):
                d.resize((n + 1,))
                d[n] = v

            n += 1
            if progress and n % progress == 0:
                print(f"  已转换 {n} 块", flush=True)

        a = h5.attrs
        a["format"] = "ACQ1"
        a["format_version"] = hdr["version"]
        a["sample_rate"] = hdr["sample_rate"]
        a["channels"] = ch
        a["adc_bits"] = hdr["adc_bits"]
        a["storage_bits"] = hdr["storage_bits"]
        a["signedness"] = hdr["signedness"]
        a["interleave"] = hdr["interleave"]
        a["block_bytes"] = hdr["block_bytes"]
        a["blocks"] = n
        a["t0_unix_ns"] = hdr["t0_unix_ns"]
        a["layout"] = "block,frame" if ch == 1 else "block,frame,channel"

    return n, crc_bad


def main():
    p = argparse.ArgumentParser(description="ACQ1 转 HDF5")
    p.add_argument("src")
    p.add_argument("dst", nargs="?", help="默认与 src 同名 .h5")
    p.add_argument("--compress", default="lzf",
                   choices=["lzf", "gzip", "none"])
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args()

    dst = args.dst or args.src.rsplit(".", 1)[0] + ".h5"
    n, crc_bad = convert(args.src, dst, args.compress,
                         0 if args.quiet else 16)

    with h5py.File(dst, "r") as h5:
        d = h5["data"]
        print(f"\n{dst}")
        print(f"  data  {d.shape}  {d.dtype}  "
              f"{d.id.get_storage_size() / (1 << 20):.1f} MB on disk")
    print(f"  块数 {n}" + ("" if crc_bad == 0 else f"，{crc_bad} 块 CRC 失败"))
    return 0 if crc_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
