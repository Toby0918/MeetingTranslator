# MeetingTranslator 1.2.0

Windows 10/11 x64 英语会议翻译与面试助手。从[最新发布页](https://github.com/Toby0918/MeetingTranslator/releases/latest)下载 **MeetingTranslator.exe**，双击运行。单文件已包含 Python、Whisper small.en 和本地英中翻译模型。启动时会临时解包，建议预留 2 GB 磁盘空间。程序未签名，可用同页 SHA256SUMS.txt 核对下载。

| 页面 | 用途 |
| --- | --- |
| 会议翻译 | 选择电脑会议声音或麦克风，查看双语字幕、置顶和导出记录 |
| 低延迟字幕 | 本地滚动显示初步识别和完整句子 |
| 面试助手 | 下拉选择自动识别或具体岗位，查看英文短答、中文要点和 API 耗时，F8 切换顶部提词 |

启动不会收音。选择与会议软件相同的播放设备，再点击开始。切换页面前先停止收音。请遵守会议和面试规则，征得必要同意后再使用。

## 建立自己的面试资料

1. 打开「面试助手 → 我的资料」，填写目标岗位，导入文字型 PDF、DOCX、TXT 或 Markdown 简历，也可直接粘贴。
2. 点击「引导问答」，逐项补充项目成果、协作、困难和未来方向。可以跳过。核对文字并删除姓名、联系方式和敏感信息。
3. 点击「保存并更新」。这会建立本机可编辑的个人资料库，按问题选取相关经历，不微调模型。可继续通过「添加题目」积累自定义问答。
4. 要生成英文建议和中文要点，请先在会议翻译页配置自己的 OpenAI 密钥，再勾选「本次启用 OpenAI 补答」。公开版默认关闭补答，重启后需重新启用。也可在面试助手的设置中切换。

## 翻译和隐私

检测到OPENAI_API_KEY 时优先选择 OpenAI，否则默认本地翻译。也可选择 DeepSeek 并配置 DEEPSEEK_API_KEY。「设置 API 密钥」只在本次运行有效，OpenAI 密钥在会议翻译和面试助手之间共享。请勿提交真实密钥。

识别在本机进行。云端翻译发送当前英文片段和有限前文，按所选服务计费。面试智能补答使用 OpenAI，发送问题、相关经历摘要及至多四轮同话题问答。可关闭补答，仅查本地题库。发布包不含个人题库或密钥。详见[使用说明](docs/使用说明.md)。

## 源码运行与打包

使用 Windows x64、Python 3.12。将 [v1.0.0 压缩包](https://github.com/Toby0918/MeetingTranslator/releases/tag/v1.0.0) 中的 MeetingTranslator/models 复制到仓库根目录，保留 whisper-small.en 和 translation/translate-en_zh-1_9。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe run_tests.py
.\.venv\Scripts\python.exe app/studio.py
.\.venv\Scripts\python.exe scripts/build_windows.py --models models
.\.venv\Scripts\python.exe scripts/check_release.py dist/MeetingTranslator.exe
Start-Process dist/MeetingTranslator.exe -ArgumentList '--self-test report.json' -Wait
```

产物为 dist/MeetingTranslator.exe 和 dist/SHA256SUMS.txt。自检创建三个页面并运行离线翻译，不启动收音。可追加 --audio sample.wav 测试已有音频。无需 GPU，未捆绑 CUDA 运行库。

公开版仅使用通用 Whisper 和 Argos 模型。v1.1 的[历史训练配方](training/README.md)未用于此版本。第三方许可随 EXE 解包，来源见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
