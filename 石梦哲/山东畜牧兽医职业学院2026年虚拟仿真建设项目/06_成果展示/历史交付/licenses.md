# 来源与许可清单

| 项目文件 | 上游与许可 | 交付和变更记录 |
|---|---|---|
| `工程/web/vendor/three.module.js`、`three.core.js` 与 GLTFLoader 及两个依赖文件 | [Three.js](https://github.com/mrdoob/three.js)，0.183.2 MIT | 运行文件保留上游原文及 `LICENSE`。npm 完整性及提交见 `web_download.json`。 |
| `工程/web/assets/clinic-scale-v1.glb` | [3dassets.dev Veterinary scale platform](https://3dassets.dev/assets/clinic-and-veterinary-practice-vet-scale-platform-11c75d76)，CC0 1.0 | v1，上游 SHA-256 `8b6472bb141a3adc9764a756f0c674eef7fae3d1b28d85b54c35f4a418b98b3b`。项目新增秤台、显示屏、归零键与模拟动作。 |
| `工程/web/assets/clinic-pack.glb` | [3dassets.dev Clinic and Veterinary Practice](https://3dassets.dev/packs/clinic-and-veterinary-practice)，CC0 1.0 | 上游 SHA-256 `c44f3cabd7cf919b7dde22b3a607c5888c81d0a96dd8813a18f744da58ae0db1`。运行时提取诊疗台。原文件内无外部纹理图片。 |
| `工程/sources/*.obj`、`*.fbx`、`*.ma` | 以上 CC0 源或本项目自制 GLB | 几何转换，米乘 100。保留原始文件和 CC0 文本。 |
| `工程/web/assets/scale-local.glb`、候诊及犬科壳体、热区、中文教学步骤 | 本项目自制 | 程序生成 GLB，原始脚本随工程提供。无外采音频、动物图片、课程文档和学生数据。浏览器采用系统可用字体，未分发字体文件。 |
| 隔离候选目录中的 Babylon、PlayCanvas、Three.js 官方示例 | Apache-2.0 与 NOTICE、MIT、官方示例版权文本分别留存 | 候选验证用。原型不引入其他运行引擎或官方 FPS 场景。 |
| Vet Atlas、Dify、OBS、Pixel Streaming、Kenney、KernelCAD、NIH | 详见候选对比与留档原文 | 权利与素材各自核对。本轮原型没有集成这些组件或数据。 |

其中 3dassets.dev 明示的 CC0 条款涵盖项目样件所需的几何使用、修改和分发。正式设备的品牌标识、真实教材及教学媒体要另取来源授权。软件源工程和各资产文件保留各自版权及来源记录。
