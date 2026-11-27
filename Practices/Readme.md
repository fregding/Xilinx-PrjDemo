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

## 一、项目概览

`PCIe_test` 是 PCIe XDMA 到板载 DDR3 的硬件通路工程。它负责让 PC 有办法经 PCIe 读写 FPGA 板上的 DDR3；

PCIe_test/
├─ PCIe_test.xpr            Vivado 工程入口
  ├─ sources_1/bd/PCIe/
  │    PCIe.bd              用图形化方式定义模块和连线
  │    ip/                  XDMA、MIG、时钟等 IP 的配置
  │    hdl/PCIe_wrapper.v   把 BD 包装成可连接到 FPGA 引脚的顶层
  └─ constrs_1/new/PCIe.xdc FPGA 封装引脚和时钟约束
├─ PCIe_test.srcs/
│  ├─ constrs_1/new/
│  │  └─ PCIe.xdc           板级时钟、复位、LED 等引脚约束
│  └─ sources_1/bd/PCIe/
│     ├─ PCIe.bd            主要设计：在 Vivado 中查看和修改
│     ├─ hdl/PCIe_wrapper.v BD 自动生成的顶层包装
│     ├─ ip/                XDMA、MIG、时钟等 IP 配置
│     └─ ipshared/          IP 共用的支持文件
├─ PCIe_test.runs/           综合和实现的运行结果
├─ PCIe_test.cache/          Vivado 缓存
├─ PCIe_test.ip_user_files/  IP 仿真、脚本等生成文件
├─ PCIe_test.sim/            仿真结果
└─ PCIe_test.hw/             硬件管理相关生成文件

其中，[PCIe.bd](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/PCIe.bd)：有哪些功能模块、模块之间怎么连接。[PCIe_wrapper.v](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/hdl/PCIe_wrapper.v) 是 Vivado 生成的外壳，列出 DDR3、PCIe、时钟、复位、LED 等顶层端口，通常不包含业务逻辑，不应手工改。

Block Design 里主要有：

* `xdma_0`：FPGA 端 PCIe Endpoint 和 DMA 。有 PCIe 收发器接口 `pcie_mgt`， AXI Memory Mapped 主接口 `M_AXI`。
* `axi_interconnect_0`：把 XDMA 的 AXI 请求转到 MIG，并处理 AXI 总线的数据宽度和时钟差异。
* `mig_7series_0`：DDR3 控制器。它把 AXI 读写转成 DDR3 芯片需要的行列地址、读写命令和 DQ/DQS 信号。
* `util_ds_buf_0`：缓冲 PCIe 参考时钟。
* `clk_wiz_0`：产生 MIG 所需时钟。
* `rst_mig_7series_0_100M`：给 DDR/AXI 侧产生同步复位。

XDMA 是 Master，主动发起 DDR 读写；MIG 的 AXI 口是 Slave，响应读写。主机侧由 Windows XDMA 驱动管理设备和 DMA 通道。工程的顶层输入包括 PCIe 参考时钟 `sys_clk`、DDR 参考时钟 `sys_ddr`、`sys_rst` 和 `sys_rst_n`；对应输出有 `user_lnk_up` 和 `led_ddr3`。这些端口由 wrapper 引出，再由 XDC 绑定到 FPGA 引脚。

上电后大致发生：

1. `sys_clk` 送给 XDMA，PCIe IP 用它启动链路训练。
2. PCIe 链路建立后，XDMA 的 `user_lnk_up` 变有效；这个信号在本设计中引到顶层。
3. `sys_ddr_clk_p/n` 送给时钟模块和 MIG。MIG 根据配置初始化 DDR3，并执行读写校准。
4. MIG 校准完成后，`init_calib_complete` 拉高；设计把它接到了 `led_ddr3`。所以 LED 亮表示 MIG 校准完成，不表示主机已经做过数据校验。
5. 主机操作系统枚举到 PCIe 设备，安装的 XDMA 驱动创建 H2C/C2H 通道设备。

MIG 配置见 [mig_b.prj](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/ip/PCIe_mig_7series_0_0/mig_b.prj)：DDR3 型号配置为 `MT41J256m16` 组件，数据宽度 64 bit，容量 2 GiB，DDR 时钟周期 1250 ps。MIG 的 AXI 用户数据宽度是 512 bit。AXI Interconnect 看到 XDMA 的 AXI 是 128 bit、MIG 一侧是 512 bit，并包含自动插入的数据宽度转换和时钟转换逻辑。

* H2C，Host to Card：PC 把一段数据交给 XDMA 驱动；XDMA 从主机缓冲区取数据，经 PCIe 送入 FPGA；XDMA 在 AXI Master 口发出写事务；Interconnect 转发给 MIG；MIG 把数据写入板载 DDR3。
* C2H，Card to Host：XDMA 从 AXI 地址发起读事务；Interconnect 把读请求送到 MIG；MIG 从板载 DDR3 取出数据；XDMA 再经 PCIe 把数据 DMA 到主机缓冲区。

这两个方向都需要驱动和主机缓冲区。`pciespeed.exe` 不会让 FPGA 任意访问电脑里的物理内存；驱动负责把应用缓冲区变成 DMA 可用的传输地址。`pciespeed.exe` 对应源码在厂商目录 `E:\LPUI\FPGA\AX7325B\Examples\demo\30_PCIE_test\PC\pciespeed`，源码主要做这些事：

1. 枚举 Windows 上的 XDMA 设备接口。
2. 打开 `h2c_0` 或 `c2h_0` 通道。
3. 分配一个对齐的 8 MiB 主机缓冲区。
4. 将设备文件偏移设为 `1 GiB - 8 MiB`，循环调用 `WriteFile` 或 `ReadFile`。
5. 每约半秒统计传输字节数，计算吞吐率。

因此它是一个 **循环传输测速程序** 。它没有给 H2C 缓冲区填入已知测试模式，也没有比较 C2H 返回的数据与 H2C 写入的数据。能显示传输吞吐，但不是 DDR 数据正确性测试。

**地址映射要特别弄清楚**：**工程的 Address Editor 信息显示 MIG 映射范围为 `2 GiB`，AXI 基地址为 `0x80000000`；这在 `PCIe.bd` 的 `addressing` 部分。测速程序的 `SetFilePointerEx` 设置的是 `0x3f800000`**。这两个值的意义：一个来自 Vivado 的 AXI 地址映射，另一个是 XDMA 设备文件偏移。驱动或 XDMA 的地址转换可能影响两者的对应关系。当前可以确认工程有“XDMA → Interconnect → MIG”连接，但仅凭测速界面显示正常， 还不能确认这次测速读写了 DDR 的哪个地址，也不能证明数据正确。后续做校验程序时，应先确认驱动如何解释设备偏移，再选映射范围内地址；不要直接把这两个值当成同一个地址使用。

**哪些目录该看，哪些先略过**

* `PCIe_test.srcs/sources_1/bd/PCIe/PCIe.bd`：先看，认识模块和连接。
* `PCIe_test.srcs/constrs_1/new/PCIe.xdc`：看板级引脚和时钟，确认板卡约束。
* `PCIe_test.srcs/sources_1/bd/PCIe/ip/PCIe_xdma_1_0/PCIe_xdma_1_0.xci`：看 XDMA 模式、链路速率/宽度、通道数。
* `PCIe_test.srcs/sources_1/bd/PCIe/ip/PCIe_mig_7series_0_0/mig_b.prj`：看 DDR 芯片、宽度、容量、时钟和引脚。
* `PCIe_test.runs/`：综合、实现和 bitstream 的运行产物，不是设计源码。
* `PCIe_test.cache/`、`PCIe_test.ip_user_files/`、`PCIe_test.sim/`、`PCIe_test.hw/`：工具缓存、仿真辅助文件或硬件管理产物，理解主数据通路时可以先跳过。
* `PCIe_test.srcs/sources_1/bd/PCIe/hdl` 和 `synth`：多数是从 BD 生成的封装/网表，查看信号名有用，通常不手改。
* 当前工程没有用户编写的 ADC 接收、采样 FIFO、超声触发和波束形成 RTL。

## 二、工程配置


| 要查什么                                    | 文件                                                                                                                                                              |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 模块和 AXI/时钟/复位连接、DDR 地址映射      | [PCIe.bd](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/PCIe.bd)                                                                     |
| 板级复位、状态 LED、参考时钟和用户 I/O 引脚 | [PCIe.xdc](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/constrs_1/new/PCIe.xdc)                                                                       |
| DDR 芯片、DDR3 每根信号的管脚和 MIG 时序    | [mig_b.prj](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/ip/PCIe_mig_7series_0_0/mig_b.prj)                                         |
| XDMA 模式、PCIe 速率/宽度、通道数和 BAR     | [PCIe_xdma_1_0.xci](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/ip/PCIe_xdma_1_0/PCIe_xdma_1_0.xci)                                |
| PCIe GT lane 与 hard block 位置             | [PCIe XDMA GT 约束](D:/code/SystemVerilog/Practices/PCIe_test/PCIe_test.srcs/sources_1/bd/PCIe/ip/PCIe_xdma_1_0/ip_0/source/PCIe_xdma_1_0_pcie2_ip-PCIE_X0Y0.xdc) |


| 项目              | 当前配置                                            | 在工程中的作用                                           |
| ------------------- | ----------------------------------------------------- | ---------------------------------------------------------- |
| FPGA 器件         | `xc7k325tffg900-2`                                  | Kintex-7，工程目标器件                                   |
| 工程顶层          | `PCIe_wrapper`                                      | 把 Block Design 的接口引出到 FPGA 引脚                   |
| PCIe 角色         | XDMA Endpoint，AXI Memory Mapped                    | FPGA 作为 PCIe 设备，XDMA 的 AXI Master 发起板上内存读写 |
| PCIe 最大链路     | Gen2，x8                                            | IP 能力上限；实际速率/宽度由主板、插槽和链路训练决定     |
| XDMA AXI 数据宽度 | 128 bit，AXI 时钟配置 250 MHz                       | XDMA 到 AXI Interconnect 的侧                            |
| XDMA 通道         | H2C 2 路、C2H 2 路                                  | H2C：主机到卡；C2H：卡到主机                             |
| XDMA BAR          | PF0 BAR0：128 KiB                                   | 用于枚举/控制相关空间；不等于 DDR 容量                   |
| DDR 芯片配置      | MT41J256m16，DDR3                                   | MIG 按此器件参数训练和访问板载 DDR                       |
| DDR 数据宽度/容量 | 64 bit，2 GiB                                       | MIG 控制的板载 DDR3 资源                                 |
| DDR 时序/参考时钟 | `tCK=1250 ps`（800 MHz DDR 时钟），输入时钟 200 MHz | MIG 的时钟和时序配置                                     |
| MIG AXI 接口      | 512 bit，地址宽度 31 bit                            | DDR 控制器的用户侧 AXI 接口                              |
| DDR AXI 地址映射  | 基地址`0x80000000`，范围`2 GiB`                     | XDMA 的 AXI 地址空间中分配给 MIG 的窗口                  |

数据宽度的转换由 AXI Interconnect 中 Vivado 自动插入的转换模块处理：XDMA 侧 128 bit，MIG 侧 512 bit。不能把 BAR 大小 `128 KiB` 理解为 DDR 大小；BAR 是 PCIe 设备资源，DDR 是 XDMA AXI Master 可访问的下游内存。

**主 XDC 中的板级引脚**


| 信号? ? ? ? ? ? ? ? ? ? ?? | FPGA 封装引脚       | I/O 标准/频率            | 用途                                                              |
| ---------------------------- | --------------------- | -------------------------- | ------------------------------------------------------------------- |
| `sys_rst_n`                | B18                 | LVCMOS33，上拉           | XDMA/PCIe 侧复位输入                                              |
| `sys_rst`                  | AG27                | LVCMOS33                 | 时钟模块复位输入                                                  |
| `sys_clk_clk_p`            | U8                  | 100 MHz 差分参考时钟正端 | XDMA/PCIe 参考时钟                                                |
| `sys_clk_clk_n`            | 未在主 XDC 明确指定 | 对应差分负端             | wrapper 有该端口；需要在 Vivado I/O Planning/实现报告确认最终位置 |
| `sys_ddr_clk_p`            | AE10                | DIFF_SSTL15，200 MHz     | MIG 系统差分时钟正端                                              |
| `sys_ddr_clk_n`            | AF10                | DIFF_SSTL15，200 MHz     | MIG 系统差分时钟负端                                              |
| `user_lnk_up`              | A22                 | LVCMOS33                 | PCIe 链路状态输出                                                 |
| `msi_enable`               | C19                 | LVCMOS33                 | XDMA MSI 状态输出                                                 |
| `led_ddr3`                 | B19                 | LVCMOS33                 | MIG`init_calib_complete`输出，指示 DDR 校准完成                   |
| `fan`                      | AE26                | LVCMOS33                 | 风扇控制输出                                                      |

主 XDC 对 `sys_clk_clk_p` 创建了 10 ns 时钟约束，对 `sys_ddr_clk_p` 创建了 5 ns 时钟约束。PCIe 的 `sys_clk_clk_n` 在主 XDC 中没有显式 PACKAGE_PIN；不要仅凭 P 端约束推断 N 端已经正确约束，应该在 Vivado 的 I/O/实现报告中确认。


| DDR3 信号? ? ? ? ? ? ? ? ? ? ? ? | FPGA 引脚映射                                                                                                                                 |
| ---------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `addr[0..14]`                    | 0:AA12, 1:AB12, 2:AA8, 3:AB8, 4:AB9, 5:AC9, 6:AB13, 7:Y10, 8:AA11, 9:AA10, 10:AA13, 11:AD8, 12:AB10, 13:AC10, 14:AJ9                          |
| `ba[0..2]`                       | 0:AE8, 1:AC12, 2:AC11                                                                                                                         |
| `dq[0..15]`                      | 0:AD18, 1:AB18, 2:AD17, 3:AB19, 4:AD16, 5:AC19, 6:AE18, 7:AB17, 8:AG19, 9:AK19, 10:AD19, 11:AJ19, 12:AF18, 13:AH19, 14:AE19, 15:AG18          |
| `dq[16..31]`                     | 16:AK15, 17:AJ17, 18:AH15, 19:AF15, 20:AG14, 21:AH17, 22:AG15, 23:AK16, 24:AE15, 25:Y16, 26:AC14, 27:AA15, 28:AA17, 29:AD14, 30:AA16, 31:AB15 |
| `dq[32..47]`                     | 32:AK6, 33:AJ8, 34:AJ6, 35:AF8, 36:AK4, 37:AK8, 38:AK5, 39:AG7, 40:AE4, 41:AF1, 42:AE5, 43:AE1, 44:AF6, 45:AE3, 46:AF5, 47:AF2                |
| `dq[48..63]`                     | 48:AH4, 49:AJ2, 50:AH5, 51:AJ4, 52:AH2, 53:AK1, 54:AH6, 55:AJ1, 56:AC2, 57:AC5, 58:AD3, 59:AC7, 60:AE6, 61:AD6, 62:AC1, 63:AC4                |
| `dqs_p[0..7]`                    | 0:Y19, 1:AJ18, 2:AH16, 3:AC16, 4:AH7, 5:AG4, 6:AG2, 7:AD2                                                                                     |
| `dqs_n[0..7]`                    | 0:Y18, 1:AK18, 2:AJ16, 3:AC15, 4:AJ7, 5:AG3, 6:AH1, 7:AD1                                                                                     |
| `dm[0..7]`                       | 0:AA18, 1:AF17, 2:AE16, 3:Y15, 4:AF7, 5:AF3, 6:AJ3, 7:AD4                                                                                     |
| `ck_p / ck_n`                    | AG10 / AH10                                                                                                                                   |
| `cke[0] / cs_n[0]`               | AD12 / AF11                                                                                                                                   |
| `ras_n / cas_n / we_n`           | AE9 / AE11 / AD9                                                                                                                              |
| `odt[0] / reset_n`               | AD11 / Y11                                                                                                                                    |

**PCIe GT 引脚/资源**：PCIe 高速差分线不是主 XDC 里一条条用 `PACKAGE_PIN` 分配的普通 SelectIO。XDMA PCIe IP 的约束文件选择 GT 收发器通道位置；具体板卡差分对与 FPGA 管脚的连接由芯片 GT 位置和板卡布线共同决定。


| PCIe 资源        | 工程约束                                                                |
| ------------------ | ------------------------------------------------------------------------- |
| PCIe hard block  | `PCIE_X0Y0`                                                             |
| Lane 0 到 Lane 7 | `GTXE2_CHANNEL_X0Y7`到`GTXE2_CHANNEL_X0Y0`，按 lane 递减排列            |
| PCIe 参考时钟    | 顶层`sys_clk_clk_p/n`，主 XDC 只显式约束 P 端 U8                        |
| PCIe 收发数据    | 顶层`pci_exp_rxp/rxn[7:0]`、`pci_exp_txp/txn[7:0]`，由 PCIe GT 资源连接 |

XDMA 的 IP 约束把 lane 0 到 7 固定在 GTXE2 X0Y7 到 X0Y0；主 XDC 则使用了 U8 作为 PCIe 时钟正端，但没有在文件中显式给负端分配 PACKAGE_PIN。当前工程和测速已经跑通是很好的依据，不过若要改引脚或迁移工程，应再用 AX7325B 对应板卡原理图和 Vivado 实现后的 I/O/GT 报告核对，不能仅靠这份工程配置推断所有板级连接都已完整覆盖。

## **工程改动**

* 用 Vivado 2024.2 打开并升级 Block Design/IP，重新生成输出和 wrapper；切到新的 `synth_2` / `impl_2` 流程。
* 升级后 BD 没有 `fan` 端口，重新在 wrapper 补回 `fan=0`，并约束到 `AE26`。最初用 `LVCMOS25` 与同 Bank 的 `sys_rst=LVCMOS33` 冲突，最终改为 `LVCMOS33`，实现通过。`fan` 是加在自动生成的 wrapper 里的，未来重新生成 wrapper 可能会覆盖；其他工程最好把手工顶层逻辑放在独立的用户 wrapper 中。
* 新 bitstream 上板后 PCIe/DDR 读写测速正常。Vivado 显示的  warning 主要是子 IP 综合告警汇总；主综合 29 条、实现 38 条，没有错误或严重告警。
* 提交时加了工程级 `.gitignore`，排除日志、缓存和运行输出，保留 BD、IP 配置、约束和工程文件。

**以后升级其他工程可参考**

先备份工程；在目标 Vivado 版本中逐级升级 IP、重新生成 BD 输出和 wrapper；对照升级前后检查顶层端口及手工修改是否丢失；核对管脚、电平标准和 Bank 电压；最后完整跑综合、实现和 bitstream，并区分主设计告警与 IP 子运行告警。
