import torch
import torch.nn as nn
from torchvision import transforms
from torchvision import models
from PIL import Image
import matplotlib.pyplot as plt
import numpy as np
import os
import onnxruntime as ort
import onnx
import json

class ModelPredictor:
    def __init__(self, model_path):
        # 加载保存的模型和类别映射
        checkpoint = torch.load(model_path, map_location='cpu')
        
        # 重建模型结构
        self.model = models.resnet50(weights=None)
        self.model.fc = nn.Linear(self.model.fc.in_features, len(checkpoint['class_to_idx']))
        self.model.load_state_dict(checkpoint['model_state_dict'])
        self.model.eval()
        
        # 获取类别标签映射
        self.class_to_idx = checkpoint['class_to_idx']
        self.idx_to_class = {v: k for k, v in self.class_to_idx.items()}
        
        # 定义与训练时相同的预处理
        self.transform = transforms.Compose([
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], 
                                std=[0.229, 0.224, 0.225])
        ])

        # 定义输入张量的形状（示例：1张3通道224x224图像）
        self.example_input = torch.randn(1, 3, 224, 224)  # 必须和模型输入匹配



    def predict_image(self, image_path, topk=5):
        """预测单张图片并返回topk结果"""
        try:
            # 加载和预处理图像
            img = Image.open(image_path).convert('RGB')
            img_tensor = self.transform(img).unsqueeze(0)
            
            # 预测
            with torch.no_grad():
                outputs = self.model(img_tensor)
                probs = torch.softmax(outputs, dim=1)
                top_probs, top_idxs = probs.topk(topk, dim=1)
            
            # 转换为可读结果
            results = []
            for i in range(topk):
                class_idx = top_idxs[0][i].item()
                class_name = self.idx_to_class[class_idx]
                prob = top_probs[0][i].item()
                results.append((class_name, prob))
            
            return results, img
        
        except Exception as e:
            print(f"预测失败: {e}")
            return None, None
    
    def show_prediction(self, image_path, topk=5):
        """可视化预测结果"""
        results, img = self.predict_image(image_path, topk)
        if not results:
            return
        
        # 显示图像
        plt.figure(figsize=(10, 5))
        plt.subplot(1, 2, 1)
        plt.imshow(img)
        plt.axis('off')
        
        # 显示预测结果
        plt.subplot(1, 2, 2)
        classes = [x[0] for x in results]
        probs = [x[1] for x in results]
        colors = plt.cm.viridis(np.linspace(0, 1, len(classes)))
        
        bars = plt.barh(range(len(classes)), probs, color=colors)
        plt.yticks(range(len(classes)), classes)
        plt.xlabel('Probability')
        plt.title('Top Predictions')
        
        # 在每个条上添加概率值
        for i, bar in enumerate(bars):
            width = bar.get_width()
            plt.text(width + 0.01, i, f'{width:.2f}', va='center')
        
        plt.tight_layout()
        plt.show()


    def to_onnx(self, onnx_path):
        """将模型导出为ONNX格式"""
        try:

            # # 准备要保存的元数据
            # metadata = {
            #     'class_to_idx': json.dumps(self.class_to_idx),  # 单独序列化
            #     'idx_to_class': json.dumps(self.idx_to_class)
            # }

            # 导出模型
            torch.onnx.export(
                self.model,                     # PyTorch模型
                self.example_input,             # 示例输入张量
                onnx_path,                      # 输出ONNX文件路径
                input_names=["input"],          # 输入名称
                output_names=["output"],        # 输出名称
                dynamic_axes={
                    'input': {0: 'batch_size'}, # 动态批次维度
                    'output': {0: 'batch_size'}
                },
                opset_version=11,               # ONNX算子版本
                verbose=True,                    # 打印导出信息
                # metadata={'class_info': json.dumps(metadata)}  # 再次序列化确保是字符串 
            )

            # 验证元数据是否保存成功
            model = onnx.load(onnx_path)
            metadata = {
                'class_to_idx': json.dumps(self.class_to_idx),
                'idx_to_class': json.dumps(self.idx_to_class)
            }

            for key, value in metadata.items():
                model.metadata_props.append(onnx.StringStringEntryProto(key=key, value=value))
            onnx.save(model, onnx_path)

            # 保存元数据后，检查是否保存成功
            metadata_keys = [prop.key for prop in model.metadata_props]
            if 'class_to_idx' in metadata_keys and 'idx_to_class' in metadata_keys:
                print(f"模型已成功导出为ONNX格式: {onnx_path}")
                print("类别信息已嵌入模型元数据中")
            else:
                print("警告：类别信息未能成功保存到模型元数据中")

        except Exception as e:
            print(f"导出ONNX失败: {e}")





# 使用示例
if __name__ == "__main__":


    # 设置中文字体（Windows 系统）
    plt.rcParams['font.sans-serif'] = ['SimHei']  # 使用黑体
    plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题

    # 初始化预测器
    predictor = ModelPredictor('best_model.pth')

    # # 导出为ONNX
    # predictor.to_onnx("product_resnet50.onnx")  # 导出为product_resnet50.onnx文件

    # 预测单张图片
    test_image = './data/predict/8.png'
    
    # 获取预测结果
    predictions, _ = predictor.predict_image(test_image, topk=3)
    print("预测结果:")
    for class_name, prob in predictions:
        print(f"{class_name}: {prob*100:.2f}%")
    
    # 可视化预测
    predictor.show_prediction(test_image)