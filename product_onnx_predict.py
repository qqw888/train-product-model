import onnxruntime as ort
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
import matplotlib.pyplot as plt
import onnx
import json
from torchvision import transforms

# 设置中文字体（Windows 系统）
plt.rcParams['font.sans-serif'] = ['SimHei']  # 使用黑体
plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题

# 1. 加载 ONNX 模型
sess = ort.InferenceSession("product_resnet50.onnx")

# 2. 从 ONNX 元数据中提取类别映射
onnx_model = onnx.load("product_resnet50.onnx")
metadata = {prop.key: prop.value for prop in onnx_model.metadata_props}

# 解析 class_to_idx 和 idx_to_class
class_to_idx = json.loads(metadata['class_to_idx'])
idx_to_class = json.loads(metadata['idx_to_class'])

# 3. 定义与 PyTorch 完全一致的预处理
def preprocess_image(image_input):
    """
    预处理图像，支持文件路径或 PIL Image 对象
    Args:
        image_input: 可以是文件路径字符串或 PIL Image 对象
    Returns:
        numpy.ndarray: 预处理后的图像数组 [1, 3, 224, 224]
    """
    # 使用与 PyTorch 相同的 transform
    transform = transforms.Compose([
        transforms.Resize(256),          # 先缩放到 256x256
        transforms.CenterCrop(224),      # 中心裁剪到 224x224
        transforms.ToTensor(),           # 转为张量并归一化到 [0, 1]
        transforms.Normalize(            # 标准化（ImageNet 参数）
            mean=[0.485, 0.456, 0.406], 
            std=[0.229, 0.224, 0.225]
        )
    ])
    
    # 判断输入是文件路径还是 PIL Image 对象
    if isinstance(image_input, str):
        img = Image.open(image_input).convert("RGB")
    else:
        img = image_input.convert("RGB")
    
    img_tensor = transform(img)  # 返回形状为 [3, 224, 224] 的张量
    img_array = img_tensor.numpy()  # 转为 numpy 数组
    img_array = np.expand_dims(img_array, axis=0)  # 添加批次维度 [1, 3, 224, 224]
    return img_array.astype(np.float32)  # 确保为 float32

def simulate_training_distribution(image_path):
    """
    将网络图片模拟成训练集的分布特性
    Args:
        image_path: 输入图像文件路径
    Returns:
        PIL.Image: 处理后的 PIL Image 对象
    """
    # 读取图片
    image = Image.open(image_path)
    
    # 1. 降低分辨率再放大（模拟训练集模糊）
    width, height = image.size
    image_small = image.resize((width//2, height//2), Image.BILINEAR)
    image = image_small.resize((width, height), Image.BILINEAR)
    
    # 2. 添加轻微高斯模糊
    image = image.filter(ImageFilter.GaussianBlur(radius=0.8))
    
    # 3. 调整对比度和亮度（模拟训练集光照）
    enhancer = ImageEnhance.Contrast(image)
    image = enhancer.enhance(0.9)  # 降低对比度
    
    enhancer = ImageEnhance.Brightness(image)
    image = enhancer.enhance(1.1)  # 微调亮度
    
    # 4. 添加轻微噪声
    img_array = np.array(image)
    noise = np.random.normal(0, 5, img_array.shape).astype(np.uint8)
    img_array = np.clip(img_array + noise, 0, 255)
    image = Image.fromarray(img_array)
    
    return image

# 4. 加载并预处理图片
input_image_url = "./data/predict/8.png"

# # 模拟训练集分布特性
# simulated_image = simulate_training_distribution(input_image_url)

# 预处理图片
# input_image = preprocess_image(simulated_image)
input_image = preprocess_image(input_image_url)

# 5. 运行推理
input_name = sess.get_inputs()[0].name
output_name = sess.get_outputs()[0].name
outputs = sess.run([output_name], {input_name: input_image})

# 6. 解析输出（获取类别名称）
predicted_idx = np.argmax(outputs[0])
predicted_class = idx_to_class[str(predicted_idx)]  # 用 idx_to_class 映射

# 7. 可视化图片和结果
plt.figure(figsize=(8, 6))
plt.imshow(Image.open(input_image_url))
plt.title(f"预测类别: {predicted_class}", fontsize=14)
plt.axis('off')
plt.show()