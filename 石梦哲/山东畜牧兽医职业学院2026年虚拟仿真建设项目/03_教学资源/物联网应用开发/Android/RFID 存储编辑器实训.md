# RFID 标签存储编辑器实训

本课使用门户中的五类教学模拟标签。参考采购第 28–29 页读写器要求和第 32 页 Android 标签存储结构要求。采购文件列出频段、协议和标签类别，具体标签芯片、物理存储布局及厂商协议需交付资料确认。

## 学习目标与课堂准备

从实际回执识别数据区、地址、访问条件和锁定状态，比较写入前后读数并用十六进制和 ASCII 解释所读字节。按 Android 主指南连接统一教学门户。使用学生账号进入「RFID 标签实训 → RFID 存储编辑器」，选择协议后点「读取标签结构」。地址以十六进制显示，模型容量取门户结构回执。课堂变更只在当前模拟操作中有效，点击「重置当前模拟标签」重新开始。

| 协议 | 实验操作与验收点 |
|---|---|
| 125 kHz | 读取模拟块 0，比较 ASCII WELCOME 与十六进制 57 45 4C 43 4F 4D 45。提交课堂文本并观察门户只读拒绝，再次读取原值。 |
| ISO/IEC 14443 | 选择块 1，记录未授权读取拒绝。点击「教学授权」后读初值，用十六进制输入 48 45 58，比较写前写后和 ASCII HEX。 |
| ISO/IEC 15693 | 读取教学结构和属性，将 AFI 设置为十进制 12、DSFID 设置为十进制 91，核对 0x0C 和 0x5B。选择块 2，写入 BLOCK 并回读。锁定本轮块后尝试写其他文本，记录门户拒绝及仍保留的 BLOCK。可另验 AFI、DSFID 锁定。 |
| ISO/IEC 18000-6C | 观察教学识别码和模拟用户区，选择块 3，先读再写入 UHF 并回读。Reserved、EPC、TID、User 是标准逻辑区，课堂模拟用户区及块容量由本项目定义。 |
| 2.4 GHz | 读取模拟标签和广播间隔，设置 1235 ms 并对比写前与写后读数。重置后再读取初始值。当前门户记录厂商特定数据区及空口帧为待建。 |

输入十六进制时允许空格，字节必须成对并构成可解码的 UTF-8。分别提交奇数位十六进制、超过当前块容量的字节及越界广播间隔，观察输入错误提示。通过门户产生的只读、未授权和块锁拒绝可在实验记录查询。每项写入保留两次回读，真实设备另验。

## 源码、调试及评价

在 `RfidEditor.java` 定位选择、读取、确认变更和错误校验，在 `RfidLesson.java` 对照实验编号，在 `PortalClient.java` 核对模拟门户调用。服务端模型保存在 `01_软件系统/统一教学门户/simulation.py`。按 Android 主指南构建、安装及配置端口。

| 评价 | 分值 |
|---|---:|
| 五类协议状态、操作位与输出观察 | 25 |
| 地址、十六进制、ASCII 与写入前后证据 | 30 |
| 授权、锁写拒绝、广播复位与日志 | 30 |
| 硬件资料和模拟边界说明 | 15 |

## 厂商规格参考

- EM Microelectronic EM4200 提供工厂编程的只读识别 ROM。课堂用作只读概念对照，实际标签型号待供应方确认。[EM4200](https://www.emmicroelectronic.com/product/lf-animal-access-ics/em4200)
- NXP MIFARE Classic EV1 1K 按扇区和块组织，MIFARE Ultralight EV1 按页组织。两者同为 Type A 例，采购项目未选定其中任一芯片。[Classic EV1 1K](https://www.nxp.com/docs/en/data-sheet/MF1S50YYX_V1.pdf) · [Ultralight EV1](https://www.nxp.com/docs/en/data-sheet/MF0ULX1.pdf)
- NXP ICODE SLIX2 共有 80 个四字节存储块，最后一块保留，用户区有 79 块。此处仅作 ISO/IEC 15693 厂商例。[ICODE SLIX2](https://www.nxp.com/products/SL2S2602)
- GS1 Gen2 定义 Reserved、EPC、TID、User 逻辑区。实际容量和权限按具体芯片资料确认。[GS1 EPC Gen2](https://ref.gs1.org/standards/gen2/)
- GAO 127005 为 2.45 GHz 周期广播厂商例，使用厂商协议。实际采购要求的 ISO/IEC 18000-4 模式、广播负载及配置仍待核实。[GAO 127005](https://gaorfid.com/product/2-45-ghz-active-rfid-beaconing-tag-transponder/)

