# Train Product Model

这是一个用于训练与部署商品图像分类/识别模型的仓库（基于 PyTorch/ONNX 的示例工程）。

## 项目概览

- 训练代码：`train.py`
- 启动/演示应用：`app.py`
- 本地预测（PyTorch/ONNX）：`predict.py`, `product_onnx_predict.py`
- 导出模型与权重：`best_model.pth`, `product_resnet50.onnx`
- 数据目录：`data/`

## 仓库结构（简要）

```
./
  ├─ app.py                # 演示/服务脚本（Flask/Streamlit 等）
  ├─ train.py              # 训练入口
  ├─ predict.py            # 使用 PyTorch 权重进行预测
  ├─ product_onnx_predict.py# 使用 ONNX 模型进行预测
  ├─ best_model.pth        # 训练生成的模型权重（请勿直接提交）
  ├─ product_resnet50.onnx # 导出的 ONNX 模型（请勿直接提交）
  ├─ data/                 # 原始数据集（请勿提交到 Git）
  └─ requirements.txt      # Python 依赖
```

## 快速开始（本地）

推荐步骤：创建干净的虚拟环境，安装依赖，并运行训练或预测。

1. 创建并激活虚拟环境（Windows PowerShell）

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

2. 训练（示例）

python train.py

3. 使用已训练模型预测（假设本地有权重文件）

python predict.py --weights best_model.pth --image path/to/image.jpg

4. 使用 ONNX 模型预测

python product_onnx_predict.py --model product_resnet50.onnx --image path/to/image.jpg


## 贡献与许可

欢迎提交 Issue 或 PR。请在贡献前联系仓库维护者确认数据分享与模型发布策略。

（可选）License：请根据需要添加合适的开源许可文件 `LICENSE`。

## 联系方式

如需帮助，可以在仓库 Issue 中说明你的运行环境、遇到的问题和日志摘录。我会尽力协助。
