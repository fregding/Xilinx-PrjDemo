"""ACQ1 文件校验与快速预览。

用法：
    python acq_check.py cap.bin
    python acq_check.py cap.bin --plot 2000      # 另存 cap.png，看首块波形

检查项：文件头、逐块 crc32、序号连续性、样本统计。
"""

import argparse
import sys

import numpy as np

import acq_format as fmt
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties

# 指定字体的绝对路径，确保路径正确且没有不可见字符
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号


def load(path, want_blocks=None):
    out = {"blocks": [], "seqs": [], "crc_bad": 0, "truncated": False,
           "arrays": []}
    with open(path, "rb") as fp:
        hdr = fmt.unpack_file_header(fp.read(fmt.FILE_HDR_SIZE))
        out["header"] = hdr

        dtype = "<u2" if hdr["storage_bits"] == 16 else "<u1"
        n = 0
        while want_blocks is None or n < want_blocks:
            raw = fp.read(fmt.BLK_HDR_SIZE)
            if len(raw) < fmt.BLK_HDR_SIZE:
                if raw:
                    out["truncated"] = True
                break
            bh = fmt.unpack_block_header(raw)
            payload = fp.read(bh["bytes"])
            if len(payload) != bh["bytes"]:
                out["truncated"] = True
                break
            if fmt.crc32(payload) != bh["crc32"]:
                out["crc_bad"] += 1
            out["blocks"].append(bh)
            out["seqs"].append(bh["seq"])
            out["arrays"].append(np.frombuffer(payload, dtype=dtype))
            n += 1
    return out


def report(path, data):
    h = data["header"]
    seqs = data["seqs"]
    print(f"文件      {path}")
    print(f"版本      v{h['version']}   头长度 {h['header_bytes']} B")
    print(f"采样率    {h['sample_rate'] / 1e6:.3f} MSPS")
    print(f"通道      {h['channels']}   交错 {'通道' if h['interleave'] == 1 else '块'}")
    print(f"位宽      ADC {h['adc_bits']} bit → 存储 {h['storage_bits']} bit")
    print(f"块大小    {h['block_bytes'] / (1 << 20):.3f} MB   "
          f"块数 {len(seqs)}（文件头声明 {h['block_count']}）")

    if not seqs:
        print("文件无数据块")
        return 1

    gaps = [(a, b) for a, b in zip(seqs, seqs[1:]) if b != a + 1]
    span = (seqs[-1] - seqs[0] + 1) if len(seqs) > 1 else 1
    print(f"序号      {seqs[0]} … {seqs[-1]}"
          + (f"   缺口 {gaps}" if gaps else "   连续"))

    n = data["arrays"][0].size
    allv = np.concatenate(data["arrays"])
    print(f"样本      每块 {n}   总计 {allv.size}")
    print(f"取值      min {allv.min()}   max {allv.max()}   mean {allv.mean():.2f}")

    t0, t1 = data["blocks"][0]["t_ns"], data["blocks"][-1]["t_ns"]
    if t1 > t0:
        rate = h["block_bytes"] * (len(seqs) - 1) / ((t1 - t0) / 1e9) / 1e9
        print(f"块间隔    平均 {(t1 - t0) / 1e9 / max(len(seqs) - 1, 1) * 1e3:.2f} ms  "
              f"({rate:.2f} GB/s)")

    crc_bad = data["crc_bad"]
    ok = crc_bad == 0 and not gaps and not data["truncated"]
    print(f"CRC       " + ("全部通过" if crc_bad == 0 else f"{crc_bad} 块失败"))
    print(f"结论      " + ("通过" if ok else "存在问题"))
    return 0 if ok else 1


def plot(data, count, out_png):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("未安装 matplotlib，跳过绘图：python -m pip install matplotlib")
        return
    x = data["arrays"][0][:count]
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.plot(np.arange(x.size), x, lw=0.6)
    ax.set_xlabel("sample")
    ax.set_ylabel("code")
    ax.set_title("ACQ1 block 0")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_png, dpi=120)
    print(f"波形已保存 {out_png}")


def main():
    p = argparse.ArgumentParser(description="ACQ1 文件校验")
    p.add_argument("path")
    p.add_argument("--plot", type=int, default=0,
                   help="绘制首块前 N 个样本，另存为同名 .png")
    p.add_argument("--blocks", type=int, default=None, help="只校验前 N 块")
    args = p.parse_args()

    data = load(args.path, args.blocks)
    rc = report(args.path, data)
    if args.plot and data["seqs"]:
        plot(data, args.plot, args.path.rsplit(".", 1)[0] + ".png")
    return rc


if __name__ == "__main__":
    sys.exit(main())
