

# 物联网开发资源与接口

启动统一门户演示模式后，默认监听 `127.0.0.1:8790`。源码可以在应用开发工作台读取和下载。正式模式首次由管理员设置账号，随后建立课程与班级并分配学生。独立医院启动入口沿用原工程。

| 示例 | 课程操作 | 复现 |
|---|---|---|
| Python | 积分、15693 教学块、网关、喷灌和温湿度 | 在本目录执行 `python -B experiment_client.py agriculture --port 8790 --user student01`，按提示输入演示密码。用 `python -B experiment_client.py --help` 查看全部 29 个案例。涵盖教学 RFID、模拟串口、积分、网关、喷灌和 WSN。 |
| C# | RFID、网关、环境、门禁、停车、考勤及基础 XML 和 TCP | 使用 .NET 8 编译 `CSharp/IoTLab.csproj`，按[实训指导](CSharp/专项开发实训.md)运行。门户密码从标准输入读取。 |
| Java | 多协议模拟操作、环境采集和农业控制 | 使用 JDK 17 编译 `Java/GatewayLab.java`，按[实训指导](Java/专项开发实训.md)运行。门户密码从标准输入读取。 |
| Android | 原生 Java 基础控件练习与网关实训，含四路环境监控、五类农业执行器和喷灌回读 | [构建与连接说明](Android/README.md)。调试 APK 已构建，在 Android 9 模拟器通过六个控件主题和两项网关实训。手机真机待测。 |

客户端先 POST `/api/teaching/login` 并保留会话 cookie。随后 POST `/api/iot/run`，提交 `lab` 和有序的 `actions`。每次请求从初始场景复演操作，返回结果、完成步数以及 UTF-8 文本和对应十六进制。用 `e02-04` 练习模拟积分，用 `e03-03` 验证读写回读，用 `e06-18` 检查喷灌前后变化。教师在教学任务选择班级与学生，学生在实验达成后提交，教师可查询并反馈。设备设计器只运行平台注册的枚举动作。

Python 专项任务见[专项开发实训](Python专项开发实训.md)。Android 模板与标签读写见[原生网关实训](Android/README.md)。

JSON 帧为本项目教学接口。实际串口收发、ISO 或厂商帧兼容性、真实门禁及支付系统均超出当前接口。录像用于工程演示，正式教学资源须经过课程审校。

## Python 环境监控

在本目录执行 `python -B experiment_client.py environment-monitor --port 8790 --user student01`，按提示输入演示密码。示例经本机 WSN 教学网关逐通道读取温度、相对湿度、烟雾教学值和二氧化碳。演示初值依次为 23 °C、48%、14 ppm、610 ppm。读数由模拟传感器提供。
