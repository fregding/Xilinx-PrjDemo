# 一、AX7325B PCIe–DDR3 数据通路

`Practices/pcieax7325x8_128ddr3` 为基于 Kintex-7 XC7K325T（AX7325B）的 PCIe 存储访问工程。主机经 XDMA 通道对板载 DDR3 执行 DMA 读写。工程在数据搬运通路之外，新增了可选的递增图样写入器（`axi_ddr_pattern_writer`）与 VIO/ILA 调试核，并配套主机侧采集原型，用于验证「FPGA → DDR3 → PCIe → PC」方向。


| 项目        | 配置                                                          |
| ------------- | --------------------------------------------------------------- |
| 器件 / 工具 | `xc7k325tffg900-2` / Vivado 2024.2                            |
| 顶层        | `PCIe_wrapper`（由 Block Design 生成）                        |
| 构建流程    | `synth_2` / `impl_2`                                          |
| PCIe        | XDMA，Gen2 x8，AXI4-MM 128 bit @ 250 MHz，1 组 H2C / 1 组 C2H |
| DDR3        | MIG 7 Series，64 bit，2 GiB，tCK 1250 ps                      |
| AXI 映射    | `0x8000_0000` 起，2 GiB                                       |

这一周的目标定为： **用 AX7325B 完成“测试数据产生 → FPGA 板载 DDR → PCIe → PC 文件”的可校验数据链**


| 天      | 工作                                                                                                                                                           | 当天验收                                                          |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| 第 1 天 | 整理工程基线。复制 AX7325B 厂商的`30_PCIE_test`到`Practices/AX7325B_PCIE_DDR3_test`，原工程保留不动；记录板卡型号、Vivado 版本、bitstream、驱动和测速结果。    | 副本能打开；明确本周始终使用哪一个 bitstream。                    |
| 第 2 天 | 看懂数据通路。在 Vivado Block Design 中确认 XDMA → AXI Interconnect → MIG DDR3；看一遍`pciespeed`如何选`h2c_0/c2h_0`和设置地址。                             | 能画出 H2C 与 C2H 的方向，知道设备地址对应板载 DDR 地址窗口。     |
| 第 3 天 | 做 DDR 数据校验。写一个小型 PC 测试程序：产生递增数或固定伪随机数据，经 H2C 写入 DDR，再用 C2H 读回并比较。先用较小长度和已确认的 DDR 地址。                   | 例如 4 KiB、1 MiB 两种长度均无 mismatch；记录错误位置和读写长度。 |
| 第 4 天 | 测传输吞吐和稳定性。逐步增加块大小，分别测 H2C、C2H；做多轮校验，并确认访问地址不越出 DDR 映射范围。                                                           | 得到“长度、方向、耗时、带宽、错误数”记录。                      |
| 第 5 天 | 用 FPGA 产生测试采样流。先做递增计数器或 LFSR，配上有效信号和样本计数；把数据写入 DDR，再从 PC 读回验证顺序、丢样和边界。                                      | PC 文件中数据连续、长度正确、无意外断点。                         |
| 第 6 天 | 接入现有高速采集例程的思路。检查`19_adc_test_4ch_125M`和`16_ad9238_hdmi_test`的 ADC 时钟、数据位宽、采样沿、帧/通道组织；先不接 PCIe，确认器件与板卡版本一致。 | 画出 ADC 到 FIFO/DDR 的接口草图，列出电压范围、采样率和时钟要求。 |
| 第 7 天 | 做小型端到端演示和复盘。若手头 ADC/采集子卡可用，就尝试采一段并经 DDR/PCIe 导出；否则用 LFSR 测试流完成链路演示，整理真实采集所缺的硬件。                      | 有一个可重复运行的 PC 端数据文件，以及明确的下一阶段清单。        |

## 1 工程概览

### 1.1 数据通路

```
H2C（写）：Host buffer → XDMA → AXI4-MM 128 bit → Interconnect → MIG → DDR3
C2H（读）：DDR3 → MIG → Interconnect → AXI4-MM 128 bit → XDMA → Host buffer
```


| 层级   | 组件                              | 说明                                                             |
| -------- | ----------------------------------- | ------------------------------------------------------------------ |
| 主机侧 | Xilinx XDMA 驱动 +`pciespeed.exe` | 打开`h2c_0` / `c2h_0` 通道；文件偏移直接作为 AXI 地址下发        |
| PCIe   | `xdma_0`                          | 端点 + DMA 引擎，Master 侧；BAR0 128 KiB，AXI-Lite 主/从口均关闭 |
| 桥接   | `axi_interconnect_0`              | 内置`auto_cc`（时钟域转换）与 `auto_us`（128→512 bit）          |
| 存储   | `mig_7series_0`                   | DDR3 控制器，Slave 侧；AXI 512 bit / 31 bit 地址，容量 2 GiB     |
| 器件   | 4 × MT41J256M16                  | 64 bit 数据宽度，单 rank，DDR 时钟 800 MHz                       |

带宽上限：PCIe Gen2 x8 经 8b/10b 编码后约 4 GB/s，DDR3 64 bit @ 1600 MT/s 约 12.8 GB/s，瓶颈位于 PCIe 侧。工程在 `pattern_writer_0` 上例化了 VIO 与 ILA，可观测启动/完成/错误状态及 MIG 侧写事务；AXI Performance Monitor 未例化。BAR0 为 XDMA 配置空间，不含 DDR 映射；DDR 访问仅可经 DMA 通道。其中，`pciespeed.exe`不访问 BAR 寄存器，只走 XDMA 驱动暴露的 DMA 通道设备文件：

- 取得句柄 ：用`GUID_DEVINTERFACE_XDMA` 枚举设备，在设备路径后拼接`\h2c_0` 或`\c2h_0` ，`CreateFile` 打开；写线程要`GENERIC_WRITE` ，读线程要`GENERIC_READ` ，见 xdma_programe.cpp 。通道名定义在 xdma_public.h
- 寻址方式 ：对句柄调用`SetFilePointerEx` ，传入的值直接就是 AXI 地址，驱动不做偏移换算。例程固定为`1024*1024*1024 - 8*1024*1024` ，即`0x3F80_0000` ；缓冲区 8 MiB，恰好到 1 GiB 边界（ L13-L27 ）。
- 传输 ：每轮先重设文件指针，再`WriteFile` /`ReadFile` 8 MiB，由驱动下发一次块 DMA，FPGA 侧 XDMA 把数据搬到该 AXI 地址或从该地址取回。
- 测速 ：两个线程分别跑 H2C 和 C2H，同时进行；每满 0.5 s 用累计字节数除以时间算出 MB/s（ L67-L78 ），显示时数值放大 100 倍并在 LCD 里再除回来（ check_speed.cpp ）。
  因此它的行为特征是： 地址永远不变、只打同一 8 MiB 窗口；缓冲区是未初始化的堆内存；读回的数据从不与写入比较 。

### 1.2 板卡运行内容

板子被配置成一块插在 PCIe 插槽上的 2 GiB 内存盘：Gen2 x8 链路上只有 XDMA 一个端点，内部仅一个 H2C 写通道和一个 C2H 读通道；DMA 请求经 AXI 互联完成 128→512 位宽转换和时钟域切换后，直接落在 MIG 控制的 DDR3 上。上电后 MIG 自行完成 DDR3 初始化与读写校准，`led_ddr3` 只报告校准完成；除此之外，FPGA 内仅有 `pattern_writer_0`：由 VIO 触发后从 `0x8000_0000` 起连续写入 4 MiB 递增 16 bit 图样，写满后置位 `done`；不响应主机对自定义寄存器的读写。主机侧的"文件偏移"就是这个 AXI 地址，读写即对应 DDR 的字节地址。DDR校验不需要改 FPGA，bitstream 已经是完整通路，缺的只是主机侧一个会比对数据的程序。

## 2 设计组成

### 2.1 Block Design


| 实                                         例 | IP                     | 关键配置                                           | 作用                 |
| -------------------------------------------------------------------- | ------------------------ | ---------------------------------------------------- | ---------------------- |
| `xdma_0`                                                           | XDMA                   | Gen2 x8，AXI 128 bit @ 250 MHz，单队列，MSI 1 向量 | PCIe 端点与 DMA 主口 |
| `axi_interconnect_0`                                               | AXI Interconnect       | 128→512 bit，跨时钟域                             | 连接 XDMA 与 MIG     |
| `mig_7series_0`                                                    | MIG 7 Series           | DDR3 64 bit，2 GiB，PHY 4:1                        | DDR3 控制器          |
| `clk_wiz_0`                                                        | Clocking Wizard        | 输出 MIG 工作时钟                                  | 时钟生成             |
| `rst_mig_7series_0_100M`                                           | Processor System Reset | 同步复位                                           | 复位生成             |
| `util_ds_buf_0`                                                    | Util DS Buffer         | 差分缓冲                                           | PCIe 参考时钟缓冲    |

### 2.2 顶层与约束

- `hdl/PCIe_wrapper.v` 由 BD 自动生成，仅承担端口引出，不包含业务逻辑。
- `fan`（AE26）为手工添加并赋 `fan=0`，重新生成 wrapper 时会被覆盖。
- PCIe 使用 GT 硬核 `PCIE_X0Y0`，lane0–7 映射至 `GTXE2_CHANNEL_X0Y7`–`X0Y0`；差分对为 GT 专用引脚，不由主 XDC 分配。

## 3 目录与构建产物

```
pcieax7325x8_128ddr3/
├─ PCIe.xpr                          工程入口
├─ PCIe.srcs/                        设计输入
│  ├─ sources_1/bd/PCIe/PCIe.bd      模块、连线、地址映射
│  ├─ sources_1/bd/PCIe/hdl/         生成的 wrapper
│  ├─ sources_1/bd/PCIe/ip/          XDMA / MIG 等 IP 配置
│  │   ├─ PCIe_xdma_1_0/*.xci        速率、宽度、通道、BAR
│  │   └─ PCIe_mig_7series_0_0/mig_*.prj   DDR3 型号、时序、引脚
│  ├─ constrs_1/new/PCIe.xdc         板级时钟、复位、LED、风扇引脚
│  ├─ sources_1/new/axi_ddr_pattern_writer.v  递增图样写入器（AXI Master）
│  └─ utils_1/imports/synth_2/*.dcp  增量综合参考检查点
├─ host/                             主机侧 XDMA 采集原型（Python）
├─ scripts/                          BD 修改、综合与实现脚本
├─ PCIe.runs/                        构建输出（113 MB）
└─ PCIe.cache/ .ip_user_files/ .sim/ .hw/ .Xil/ PCIe.mcs   工具生成物，可删除
```

### 3.1 runs 目录构成


| 目                              录 | 内容                                                                           | 处理 |
| --------------------------------------------------- | -------------------------------------------------------------------------------- | ------ |
| `synth_2` / `impl_2`                              | 当前综合与实现流程；`impl_2` 占 113 MB，含布线结果与比特流                     | 保留 |
| `PCIe_<ip>_synth_1`                               | 在用 IP 的 OOC 综合目录（xdma、mig、clk_wiz、rst、auto_cc/us、ds_buf 共 7 个） | 保留 |

单次 run 内的文件：


| 文                                                         件 | 内容                                  | 用途                  |
| -------------------------------------------------------------------------------------------- | --------------------------------------- | ----------------------- |
| `PCIe_wrapper.bit` / `.bin`                                                                | 最终比特流                            | 上板烧写              |
| `*.dcp`                                                                                    | 各阶段检查点（opt / placed / routed） | 复盘与增量综合        |
| `*_timing_summary_routed.rpt`                                                              | 布线后时序汇总                        | 时序收敛确认          |
| `*_utilization_placed.rpt`                                                                 | 资源占用                              | LUT / BRAM / DSP 统计 |
| `*_drc_routed.rpt`、`*_methodology_drc_routed.rpt`                                         | DRC 与方法学检查                      | 违例排查              |
| `*.pb` / `*.rpx`                                                                           | 报告二进制数据                        | 图形化查看            |
| `runme.log`、`vivado.jou`、`htr.txt`、`clockInfo.txt`                                      | 运行日志                              | 失败排查              |
| `runme.bat/.sh`、`ISEWrap.js`、`*.tcl`                                                     | 自动生成的批处理脚本                  | 不手工修改            |
| `*.begin.rst` / `*.end.rst`、`__*_complete__`                                              | 阶段状态标记                          | 忽略                  |

实际只需关注 `impl_2/PCIe_wrapper.bit` 与三份 `.rpt`，其余均为可重建的中间产物。

## 4 地址映射


| 来源                                        | 地址                            |
| --------------------------------------------- | --------------------------------- |
| `PCIe.bd` addressing：`xdma_0/M_AXI` → MIG | 基地址`0x8000_0000`，长度 2 GiB |
| MIG AXI 地址宽度                            | 31 bit（2 GiB）                 |
| 厂商`pciespeed` 文件偏移                    | `0x3F80_0000`（1 GiB − 8 MiB） |

Xilinx XDMA 驱动将 DMA 通道的文件偏移直接作为 AXI 地址。按当前映射，`0x3F80_0000` 位于 MIG 窗口之外，校验前需统一地址，将 Address Editor 中 MIG 段地址改为 `0x0000_0000`，与厂商程序兼容；或保持 `0x8000_0000`，自写程序从 `0x8000_0000` 起寻址。

### 上电与初始化

1. `sys_clk`（100 MHz）送入 XDMA，PCIe 链路开始测试。
2. 链路建立，`user_lnk_up` 置高。
3. `sys_ddr_clk_p/n`（200 MHz）送入 MIG，初始化 DDR3 并执行读写校准。
4. 校准完成，`init_calib_complete` 置高并连接至 `led_ddr3`。该指示仅表示校准完成，不表示数据正确。
5. 主机枚举设备，XDMA 驱动创建 `h2c_0` / `c2h_0` 通道，随后可执行传输与校验。

### DDR 数据校验方法

1. **主机侧写读比对**：生成“字值 = 字索引”的图样，经 H2C 写入，C2H 读回后逐字节比较，将错误偏移换算为 DDR 字地址。可覆盖全片并定位地址线、字节序与位拼接问题。
2. **ILA 波形**：在 MIG 的 `app_*` 接口例化 ILA，观测 `app_addr`、`app_wdf_data`、`app_rd_data`。512 bit 对应 8 个 64 bit 字，低地址字节位于 `app_wdf_data[7:0]`，`app_addr` 步进为 8。
3. **JTAG-to-AXI Master**：插入 debug bridge，经 Hardware Manager 直接读写 DDR 空间，绕过 DMA。该方式占用逻辑资源并影响时序。

## 版本控制

```bat
cd /d D:\code\SystemVerilog

:: 提交单个工程
git add Practices\pcieax7325x8_128ddr3
git commit -m "pcieax7325x8_128ddr3: <说明>"
git push

:: 丢弃该工程未提交的改动
git restore Practices\pcieax7325x8_128ddr3

:: 将该工程恢复至指定提交，其他工程不变
git log --oneline -- Practices/pcieax7325x8_128ddr3 找修改记录和需回退的版本
git rm -r -f Practices\pcieax7325x8_128ddr3
git checkout <sha> -- Practices/pcieax7325x8_128ddr3
git commit -m "回退 pcieax7325x8_128ddr3 至 <sha>"
git push
```

单工程回退不得使用 `git reset --hard <sha>`，该命令作用于整个仓库。回退 `.bd` / `.xci` 后需在 Vivado 中 Reset Output Products 并重新 Generate。

## 附录 A 板级引脚


| 信                          号 | 引脚        | 电平 / 频率          | 用途                                   |
| --------------------------------------------- | ------------- | ---------------------- | ---------------------------------------- |
| `sys_rst_n`                                 | B18         | LVCMOS33，上拉       | XDMA / PCIe 侧复位                     |
| `sys_rst`                                   | AG27        | LVCMOS33             | 时钟模块复位                           |
| `sys_clk_clk_p`                             | U8          | 100 MHz 差分         | PCIe 参考时钟，负端未在主 XDC 显式约束 |
| `sys_ddr_clk_p/n`                           | AE10 / AF10 | DIFF_SSTL15，200 MHz | MIG 系统时钟                           |
| `user_lnk_up`                               | A22         | LVCMOS33             | PCIe 链路状态                          |
| `msi_enable`                                | C19         | LVCMOS33             | MSI 状态                               |
| `led_ddr3`                                  | B19         | LVCMOS33             | `init_calib_complete`                  |
| `fan`                                       | AE26        | LVCMOS33             | 风扇控制                               |

## 附录 B DDR3 引脚


| 信                                    号 | 引脚                                                                                                                                          |
| ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `addr[0..14]`                                               | 0:AA12, 1:AB12, 2:AA8, 3:AB8, 4:AB9, 5:AC9, 6:AB13, 7:Y10, 8:AA11, 9:AA10, 10:AA13, 11:AD8, 12:AB10, 13:AC10, 14:AJ9                          |
| `ba[0..2]`                                                  | 0:AE8, 1:AC12, 2:AC11                                                                                                                         |
| `dq[0..15]`                                                 | 0:AD18, 1:AB18, 2:AD17, 3:AB19, 4:AD16, 5:AC19, 6:AE18, 7:AB17, 8:AG19, 9:AK19, 10:AD19, 11:AJ19, 12:AF18, 13:AH19, 14:AE19, 15:AG18          |
| `dq[16..31]`                                                | 16:AK15, 17:AJ17, 18:AH15, 19:AF15, 20:AG14, 21:AH17, 22:AG15, 23:AK16, 24:AE15, 25:Y16, 26:AC14, 27:AA15, 28:AA17, 29:AD14, 30:AA16, 31:AB15 |
| `dq[32..47]`                                                | 32:AK6, 33:AJ8, 34:AJ6, 35:AF8, 36:AK4, 37:AK8, 38:AK5, 39:AG7, 40:AE4, 41:AF1, 42:AE5, 43:AE1, 44:AF6, 45:AE3, 46:AF5, 47:AF2                |
| `dq[48..63]`                                                | 48:AH4, 49:AJ2, 50:AH5, 51:AJ4, 52:AH2, 53:AK1, 54:AH6, 55:AJ1, 56:AC2, 57:AC5, 58:AD3, 59:AC7, 60:AE6, 61:AD6, 62:AC1, 63:AC4                |
| `dqs_p[0..7]`                                               | 0:Y19, 1:AJ18, 2:AH16, 3:AC16, 4:AH7, 5:AG4, 6:AG2, 7:AD2                                                                                     |
| `dqs_n[0..7]`                                               | 0:Y18, 1:AK18, 2:AJ16, 3:AC15, 4:AJ7, 5:AG3, 6:AH1, 7:AD1                                                                                     |
| `dm[0..7]`                                                  | 0:AA18, 1:AF17, 2:AE16, 3:Y15, 4:AF7, 5:AF3, 6:AJ3, 7:AD4                                                                                     |
| `ck_p / ck_n`                                               | AG10 / AH10                                                                                                                                   |
| `cke[0] / cs_n[0]`                                          | AD12 / AF11                                                                                                                                   |
| `ras_n / cas_n / we_n`                                      | AE9 / AE11 / AD9                                                                                                                              |
| `odt[0] / reset_n`                                          | AD11 / Y11                                                                                                                                    |

## 附录 C 变更记录

- 已升级至 Vivado 2024.2，重新生成 BD 输出与 wrapper，构建流程切换为 `synth_2` / `impl_2`。
- 新版 BD 无 `fan` 端口，在 wrapper 中补充 `fan=0` 并约束至 AE26。初始使用 LVCMOS25 与同 Bank 的 `sys_rst`（LVCMOS33）冲突，改为 LVCMOS33 后实现通过。
- 升级后 MIG AXI 段地址变为 `0x8000_0000`，与厂商程序偏移 `0x3F80_0000` 不一致，详见第 4 节。
- 已配置工程级 `.gitignore`，仅保留 BD、IP 配置、约束、工程文件与脚本。
- 2026-11-27 清理旧 BD `PCI_e` 与无引用的旧 run 目录，工程由 508 MB 降至 492 MB。
- 2026-11-28 增加 AXI 递增图样写入器、VIO/ILA 与主机侧 `host/` 采集原型；完成主机写读比对，以及 FPGA 图样写入 DDR3 后由 PC 读回的验证。
- 其他工程升级流程：备份 → 逐级升级 IP → 重新生成 BD 输出与 wrapper → 核对端口及手工修改 → 校验引脚、电平与 Bank 电压 → 完整执行综合、实现与比特流生成。

# 二、数采链路准备

## 1 工程要求


| 项目     | Verasonics Vantage                      | 利影 Ultra-S                                  | 波达 PodaMed-US                |
| ---------- | ----------------------------------------- | ----------------------------------------------- | -------------------------------- |
| 通道数   | 128 / 256 系列                          | 128 / 256，可级联                             | 256 / 128 / 64                 |
| ADC      | 型号相关                                | 16 bit, 125 MSPS                              | 14–16 bit，最高 125 MSPS      |
| 本地存储 | 每通道深存储，帧采集最高约 10 万帧/s    | **256 MB / 通道**                             | **64 MB / 通道** ，缓存2万帧/s |
| 主机链路 | PCIe，持续**6.6 GB/s**                  | PCIe 3.0，持续**9 GB/s**                      | PCIe 4.0 x8，持续**12 GB/s**   |
| 波束合成 | **全软件** ，主机 CPU/GPU，无硬件波束器 | **开放波束形成** ，GPU 加速                   | **GPU 超快波束合成**           |
| 软件接口 | MATLAB，原始通道数据可访问              | MATLAB + C++ SDK，原始 ADC/RF 存取，落盘 .bin | MATLAB / C# API，可存 RF 数据  |
| 同步     | 触发与序列可编程                        | 5 路触发、主时钟级联、编码器输入              | 2 路触发                       |

探头 → 模拟前端（T/R 开关、LNA、VGA、抗混叠滤波）→ 多通道 ADC → FPGA：发射时序 + 接收解调/降采样 + 帧缓存（本地 DDR） → PCIe DMA（Gen3/Gen4，x8/x16）→ 主机固定内存（pinned） → GPU：波束合成 / 滤波 / 成像 → 实时显示 + 原始数据落盘

**探头给出 N 路随时间变化的模拟电压；ADC 把它变成 N 路数字信号序列；FPGA 把它切成“带帧头的数据块”；主机先把“时间轴”换算成“空间轴”（波束合成），再把“空间”换算成“像素”（扫描转换）**


| 代     | 常见叫法                               | 维度                   | 产出位置               | 内容                               |
| :------- | :--------------------------------------- | :----------------------- | :----------------------- | :----------------------------------- |
| 通道域 | channel data / pre-beamformed / raw RF | [通道 × 快时间]       | ADC (+FPGA)            | 每个阵元完整的幅度、相位、频率成分 |
| 波束域 | beamformed RF / IQ / 像素数据          | [波束或角度 × 深度]   | 主机 CPU/GPU (或 FPGA) | 已按几何延迟对齐并叠加             |
| 影像域 | envelope / B-mode frame                | [像素x × 像素z] uint8 | 后处理                 | 只剩可显示灰度                     |

* 探头 → 前端阵元上的电压是所有深度的回波在时间上叠加的结果，t = 2z/c，所以“时间轴就是深度轴”。前端只做：LNA/TGC 放大、抗混叠低通、收发隔离（T/R switch），TGC 是按时序抬增益，防止深部回波太小被量化噪声淹没；代价是绝对幅度被改写了 ，想反演组织反射率必须知道那条 TGC 曲线。
* 通道 ADC 输出就是“每个阵元一条有符号整数序列”。它包含：幅度（回声强弱）、相位（到达时刻的精细值，波束合成和多普勒要用）、频率成分（谐波、衰减）。不包含任何位置或角度标签，探头几何、阵元坐标是外挂在参数里的，不在数据里。
* FPGA：多通道同步、通道间对齐、把“一次发射-接收事件”的数据打成一块（acquisition/frame）、加帧头、DMA 上传。

帧头通常装这些：

- 帧序号 / 时间戳 / 触发标记
- 发射事件 ID → 对应这次发射的角度、焦点、波形、周期数
- 接收参数：TGC 曲线、数字增益、滤波系数、抽取因子、实际采样率、通道掩码、饱和/溢出标志

主机解调（乘 cos/sin 再低通 → 复基带 I/Q）→ 波束合成 → 包络 → 对数压缩 → 扫描转换。波束合成（DAS）就是：对每个成像点算出 N 个通道各自的ToF，取对应采样，加权求和，把同一散射点在不同阵元上的回波对齐后相加 。输出是 [波束或角度 × 深度]；平面波成像在复合之前角度维还留着，复合成像时再把这一维求和掉。这一步是全链的维度坍缩点 ：通道维（几十到几百）在这里被吃掉，换成空间维。之后的每一步都只减信息、不增信息。

多普勒是并行的另一条支路：同一位置连续多帧（ensemble）→ 壁滤波去组织 → 自相关（Kasai）→ 平均速度/方差/功率 → 彩色图或能量图；PW 则是单点长序列直接 FFT 出频谱。弹性、超分辨也都是在上面数据之上另开的分支。

### 1.1 调试任务


| 模式 | 数据来源                                         | 用途                                                        |
| ------ | -------------------------------------------------- | ------------------------------------------------------------- |
| mock | 主机用 H2C 把预生成图样写进 DDR，再按块 C2H 读回 | 当前 bitstream 即可运行，验证设备层、组帧、写盘、解析全链路 |
| real | 启动 FPGA，等中断，按块读                        | FPGA 侧完成后切换，仅改设备参数                             |

而在连续超声中，数据是不间断的流 ，必须在硬件层面用**乒乓缓冲**或更复杂的**多级缓冲结构**来保证衔接。具体工作方式是：FPGA将采集到的第N帧数据写入“缓冲A”的同时，DMA引擎正在把“缓冲B”中已经存好的第N-1帧数据通过PCIe搬往主机内存。写满一块就立刻交换角色，如此循环往复。
